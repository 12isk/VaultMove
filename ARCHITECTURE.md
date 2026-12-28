# VaultMove architecture

```
run_vaultmove.py            entry point (PyInstaller script)
vaultmove/
  core/                     pure Python, standard library only, no Qt
    engine.py               one backup run: scan → copy/version → locked files → offload → thin
    scanner.py              what is backed up (no link following, protected paths, excludes); listings from scanner/
    copier.py               SHA-256, verified .vmtmp writes, atomic place()
    offload.py              the deletion checks (SAFETY.md invariant 1)
    recovery.py             write-ahead journal roll-forward / roll-back after a crash
    retention.py            version thinning + manual pruning
    restore.py              verified restore, never overwrites (".restored" suffix)
    rebuild.py              rebuild the index from the plain files in the vault
    index.py                SQLite index on the vault + append-only JSONL log
    catalog.py              read side: browse as of a date, search, file history
    vault.py                marker/UUID, layout, locate by volume GUID, lock, same-disk checks
    cleanup.py              weekly scan and Clean: re-creatable files in AppData (SAFETY.md invariant 10)
    config.py               settings dataclasses, JSON, portable mode
    winapi.py, fsutil.py    ctypes Win32 calls, \\?\ long paths, attributes
    crashpoints.py          fault-injection hooks for the crash tests
  cli.py                    command-line harness (M2)
  app/                      PySide6 Widgets UI
    main.py                 args, single instance, logging, --selftest
    controller.py           owns settings, tray, scheduler, drive watcher, engine service
    service.py              thin layer UI ↔ engine (signals, cancellation, restore jobs)
    workers.py              QThreadPool tasks
    tray.py, devicewatch.py, singleinstance.py, startup.py
    mainwindow.py, backup_tab.py, restore_tab.py, cleanup_tab.py, timeline.py, wizard.py, dialogs.py
    theme.py, widgets.py, icon.py, i18n.py (+ i18n/vaultmove_fr.ts)
  helper/                   elevated VSS helper (server.py) and its unelevated client (client.py)
packaging/                  PyInstaller spec, Inno Setup script, icon renderer, size report, signing
tests/                      pytest (core, crash, faults, perf, VSS protocol, CLI, UI smoke)
tools/                      translation extraction / .ts generation
```

## Vault layout (plain files, readable without VaultMove)

```
<drive>\VaultMove\
  .vaultmove-vault.json          {"uuid": ..., "format": 1}
  index.sqlite                   index (a copy is cached in %APPDATA%\VaultMove\cache after each run)
  sources.json                   source id -> original folder
  log\2026-11.jsonl              append-only event log
  data\<source-id>\<path>        latest copy of each file (mtime preserved)
  _versions\<run time>\<source-id>\<path>   older copies
```

A source id is `<folder name>-<8 hex of the path hash>`, e.g. `Documents-1a2b3c4d`.

## Index

* `copies`: one row per stored blob. `is_current=1` marks the latest copy of a path (unique index); it is never
  pruned. Columns `valid_from`/`valid_to`/`gone_at` give each copy a time interval, which is what the timeline
  queries ("folder as of time T"). `offloaded_at` = removed from the PC by VaultMove; `gone_at` = deleted by the
  user; `keep_local` = restored to its original place, so it is not freed again straight away; `bad_at` = failed
  re-verification, so it is copied again.
* `events`: append-only (triggers abort UPDATE/DELETE), mirrored to `log/*.jsonl`.
* `pending`: write-ahead journal for multi-step operations (`store` for versioning a changed file, `offload` for
  deleting an original). Recovery runs at the start of each run.
* `runs`: one row per run; finished runs are the points of the timeline.

SQLite runs with `journal_mode=TRUNCATE`, `synchronous=FULL`. New-file inserts are batched (every 200 files or 2 s);
if a crash loses a batch, the next run finds the untracked vault file and keeps it as a recovered version rather
than overwriting it. Changed files are journalled individually before anything moves.

## Threading model

* One process owns the tray, scheduler, drive watcher and engine. The main window is created on first open and only
  hidden on close. The Browse & Restore tab is built on first use.
* Every engine call (backup, preview, restore, browse query, search, history) runs on `QThreadPool`. Results and
  progress come back through queued Qt signals. Each worker opens its own SQLite connection.
* Progress is throttled to 10 updates per second. Cancellation is a `threading.Event` checked per file and per 1 MB
  chunk.
* The backup worker thread runs with `THREAD_MODE_BACKGROUND_BEGIN` (low CPU + I/O priority) when "low priority" is
  on.
* A vault-wide lock (`msvcrt.locking` on `.vaultmove.lock`, released by the OS if the process dies) prevents two
  processes or threads from running on the same vault. A named mutex + authenticated pipe keeps one UI instance per
  settings folder (no QtNetwork).

## Triggers

* Schedule: a 60 s timer checks `last_run_at + interval` (wall-clock comparison, so sleep and clock changes are
  handled). Battery below the threshold skips runs and stops a running one.
* Drive plug-in: a hidden native top-level window receives `WM_DEVICECHANGE`/`WM_POWERBROADCAST`; a 5 s
  `GetLogicalDrives()` poll is the fallback. A run starts only when the vault itself (GUID + UUID) appears.
* Resume from sleep triggers a check 20 s later.

## Cleanup

`core/cleanup.py` is separate from offload, which never touches AppData. `ITEMS` is the whole list of places. An item
yields units, each a file or folder removed whole or kept. `scan()` and `clean()` use the same `_check()`, and
`clean()` never trusts an earlier scan.

* A folder is renamed to `.vaultmove-cleaning-<hex>` before deletion. Windows refuses while anything inside is open,
  so a folder in use is never half-deleted. Leftovers of an interrupted clean are removed next time.
* `winapi.running_programs()` includes command lines, because npx tools run as `node.exe <script in the cache>`.
* uv hard-links cache files into projects. A file counts towards the size only if all its links are in the units, and
  read-only files are deleted without clearing the flag, which the project's copy shares.
* uv's index folders go first. If one is kept, the archives it points to are kept as well.
* The controller's tick starts a scan when a week has passed, with or without the backup drive. It shares the
  service's busy flag with backups (`service.job` says which), so they never overlap.
* Removals are logged in `cleanup.jsonl` in the settings folder.

## Suggestions (what else could be deleted)

* `scanner/` (Rust, no dependencies; also used by backups, see below) lists the system drive in parallel and prints totals per folder as JSON lines. It
  never opens a file, so last-opened dates stay as they are. On 94,000 folders it took 3 s, against 12 to 19 s for
  single-threaded Python and 9.5 s with 8 threads, with the same sizes.
* `core/usage.py` reads how often things are used, without admin rights: UserAssist and FeatureUsage (apps), jump lists
  (files and folders), and VaultMove's own opt-in count. Prefetch, SRUM and Amcache need admin rights, so they aren't
  used. Programs' file dates are useless, because scanners open every program.
* `core/reclaim.py` scores each candidate: `100 x replaceable x idle x rare`, ordered by size x score. `_rule()` decides
  what a folder is from its name and place; `find()` and `clean()` both use it (SAFETY.md invariant 11).
* Progress counts files, not bytes: 1 GB of `node_modules` takes far longer than one 8 GB file. `cleanup.Progress` turns
  files looked at and deleted into a fraction; the controller adds the time left. `LoadingButton` shows it in the button.
* Without the scanner (not built, or it fails) the page lists big AppData folders instead.
* `python tools/find_deletable.py` prints the same list.

Building needs Rust: `cargo build --release --manifest-path scanner/Cargo.toml`. CI builds it before the tests, and the
PyInstaller spec puts `vaultmove-scan.exe` next to the app's other files.

## Reading folders for a backup

* `vaultmove-scan --list` (`scanner/src/list.rs`) reads up to 8 folders at once and prints each folder's complete listing:
  names, sizes, dates, attributes and link tags. `core/scanner.py` goes through those listings in the same order as
  before and makes every decision (exclusions, protected places, links, cloud files), so the rules exist once.
* A folder without a listing is read with `os.scandir`: one that couldn't be read completely, or everything if the
  scanner is missing, blocked, stopped or damaged. So the scanner can't make files look deleted, and read errors are
  reported as before. `--skip` and `--skip-name` only save work.
* Measured on one PC: 53,000 files after exclusions took 0.43 s, against 0.90 s with Python alone. Under a few thousand
  files there is no gain. Copying is not affected.

## Open files (VSS)

`helper/client.py` creates a named pipe with a fresh 256-bit key and starts `VaultMove.exe --vss-helper` through UAC
(`ShellExecuteW runas`). The elevated helper connects back (it cannot accept unelevated clients itself; this way
the unelevated app owns the pipe). Both sides authenticate with HMAC (`multiprocessing.connection` authkey). Only
JSON and raw bytes go over the pipe, never pickle. The helper creates a shadow copy with
`Win32_ShadowCopy.Create` via PowerShell. It serves read-only access to files under the backup folders given on its
command line, refuses any path whose components are reparse points inside the snapshot, deletes the snapshots, and
exits on quit, disconnect or 10 idle minutes. Bytes read from the snapshot go through the same verified `.vmtmp`
path as any copy.

## Look and feel

Follows the apple-design skill: controls float above the content, content sits on plain cards, one accent colour.

* `app/theme.py`: a `Look` is a mode, a material and an accent (`Config.theme_mode`, `theme_material`, `theme_accent`;
  unknown values fall back to the defaults). `build_tokens()` turns it into the values of one QSS template.
  `accent_tokens()` darkens or lightens any accent until its label and its text reach 4.5:1.
* `app/material.py` paints what windows are made of. Mica and Acrylic were tried first: Windows drew flat grey while
  reporting success, also for a plain window without Qt.
  * Frosted and Glass show the windows behind, live. The window is see-through and paints only a tint, strong enough
    for text over pure black and pure white (`_CLEAR`, `theme.GLASS_TEXT`). `app/blur.py` does the blur with
    Windows.UI.Composition, called through ctypes. The blur always covers what Qt draws in the same window, so it has
    a bare window of its own, kept directly behind the real one (`Blur.follow`): moved, resized, hidden and closed
    with it, and hidden on other virtual desktops.
  * The blur slider (`Config.theme_blur`, 50 = usual) multiplies the material's own radius. A change of only the
    blur skips the restyling: `ThemeManager.set_look` calls `material.blur_changed()`.
  * Soft shows the desktop picture, blurred and tinted. So do Frosted and Glass where the blur can't be made. The
    picture is known, so `_tint()` makes the tint just strong enough for text.
  In light mode `_bright()` first lightens each spot in its own colour, so a dark picture doesn't end up grey. The
  packaged app needs `qjpeg.dll` for this; `--selftest` checks it.
  Solid is used when Windows' transparency is off or high contrast is on.
* `app/glassbar.py`: the floating bar. It draws the strip of the page beneath it, blurs that, and paints it inside the
  capsules, so scrolled content shows through. `PageScroll.set_inset` keeps the first card clear of the bar.
* `app/appearance.py`: Settings → Appearance. It shows choices at once; Cancel restores the previous look.
* `app/symbols.py` paints the line icons. `app/widgets.py` has `Toast`, `EmptyState`, `ActionBar` and `kbd()` chips.

The real Windows title bar is kept, for Snap layouts and accessibility. Segoe UI Variable stands in for SF Pro, which
may not be shipped here.

## Updates (`core/update.py`, `app/updates.py`)

The only code that uses the network. It runs when the user clicks **Check for Updates**, or, if they turned on
**Check for updates automatically** (`Config.auto_update_check`, off by default), from the controller's 60 s tick
when `update.auto_check_due()` says a day has passed since `last_update_check_at` (recorded before the request, so
a failing network isn't retried every minute). Either way it sends a single
`GET https://api.github.com/repos/<UPDATE_REPO>/releases/latest` with a generic User-Agent. The automatic check
only reads that JSON: if the version is newer it shows a tray notification (once per version) and the main
window's `UpdateBanner`, whose **Update** button opens the normal dialog. Downloads start only from that dialog's
**Download and Install** button.

1. Only assets whose URL starts with `https://github.com/<UPDATE_REPO>/releases/download/` are considered.
2. The asset for this install type (`VaultMove-Setup-*.exe` or `VaultMove-Portable-*.exe`) is streamed to
   `.part` while hashing. It is refused unless it matches `SHA256SUMS.txt` from the same release.
3. Installed copies: the Setup runs with `/VERYSILENT /CLOSEAPPLICATIONS` (same AppId, so it's an in-place upgrade),
   and its `[Run] Check: WizardSilent` entry restarts VaultMove. Portable copies: the new exe is saved next to the old
   one and started with `--after-update <pid> <old exe>`. It waits for the old process to exit (it holds the
   single-instance mutex), then deletes only a `VaultMove-Portable-*.exe` in its own folder.
4. On start, a frozen VaultMove with start-with-Windows on rewrites the Run entry to its own path.

Limit: the checksum comes from the same GitHub release, so it protects against corrupted or swapped downloads but not
against someone who controls the GitHub account. Code signing (see README) would close that gap.

## Extending later (out of scope for v1)

Encryption or cloud targets would sit between `copier.write_verified_tmp` (bytes in) and the vault directory
(bytes out): a storage backend interface exposing `write_verified`, `place`, `move_to_version`, `read`. The safety
logic in `offload.py` only needs "re-hash the stored copy now", which a backend can provide, so it would not change.
