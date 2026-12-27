# Cleanup page: design

Status: draft, waiting for approval. Nothing here is built yet.

## Why

The PC keeps filling up with files that apps leave behind. VaultMove frees space only by moving personal files to the
backup drive, and it deliberately never touches AppData, where most of this bloat is. The goal is a regular cleanup
that needs little attention and can never delete something that matters.

## What you'd see

A third tab, next to Back Up and Browse & Restore:

```
 Back Up   Browse & Restore   Cleanup

 14.5 GB can be cleaned            Last scan: today 15:40   [Scan Now]

 [x] npm cache                6.7 GB   Re-downloaded when needed    Auto [ ]
 [x] Old Notion installers    2.9 GB   Newest one is kept           Auto [ ]
 [x] uv cache                 5.3 GB   In use: 2 folders kept       Auto [ ]
 [ ] Temp files over 7 days   1.1 GB   Left behind by apps          Auto [ ]
                                                     [Clean 14.9 GB]

 Other big folders
 AppData\Roaming\Adobe        8.0 GB   [Show in Explorer]
 AppData\Roaming\Notion       3.0 GB   [Show in Explorer]
                                                     [Ask Claude...]
```

(Sizes are examples.)

* **Scan** runs once a week and on click. It only reads. If at least 1 GB can be cleaned, a tray notification opens
  this page.
* **Clean** asks once, listing the items and saying that it is permanent, then shows how much space really came back.
* **Auto** is off for every item. Turning it on cleans that item after each weekly scan.
* **Ask Claude** shows exactly what will be sent before the first use. Answers appear beside each folder: what it is,
  whether it is usually safe to remove, and how. There is no delete button on those rows.

## Goals

* Weekly cleanup of known, re-creatable files, with honest sizes.
* Works without the backup drive, because nothing personal is involved.
* Claude explains unknown folders on request.

## Non-goals

* Deleting personal files, duplicates or installed apps. Personal files stay with Free up space, which requires a
  verified backup.
* Registry cleaning, admin-only locations, or a Rust rewrite.
* Letting Claude delete anything or start by itself.

## Rules it must never break

These become invariant 10 in `SAFETY.md`, each with tests.

1. Only locations in a built-in list can be cleaned. The list ships with the app; settings, scans and Claude's
   answers cannot add to it.
2. Each entry must resolve inside its expected parent folder and look right (for example, uv's `CACHEDIR.TAG`), or it
   is skipped.
3. Links and junctions are never followed.
4. Anything a running program was started from, or has open, is kept. If running programs can't be listed, folders
   that can contain programs are skipped.
5. The list of files is worked out again at the moment of cleaning, not taken from an old scan.
6. Nothing inside a backup source, the vault or a cloud-synced folder is ever cleaned.
7. Every cleaned item is written to a log with its path, size, time, and whether it was manual or automatic.
8. Free up space keeps its AppData protection. Cleanup is separate code and does not weaken `is_protected`.

## First list

| Item | What is removed | Kept |
|---|---|---|
| uv cache | Archives, builds, wheels | Folders in use, saved environments |
| npm cache | `_cacache`, unused `_npx` folders | `_npx` folders in use |
| pip cache | All of it | |
| Old Notion installers | Older versions in `notion-updater\pending` | Newest version, `update-info.json` |
| Crash dumps | `CrashDumps\*.dmp` | Dumps from the last 7 days |
| Temp files | Top-level items in Temp where everything inside is over 7 days old | Anything newer or open |

## Honest sizes

uv shares files with Python projects through hard links. On 2026-12-27 its cache was listed at 33.4 GB, but clearing
it, together with the old npx folders, freed 5.3 GB. The scan therefore counts a file only when all of its links are
inside the folders being cleaned. The final figure shown is the change in free disk space.

## Ask Claude

* Uses the Claude Code already installed on the PC. If it is missing or signed out, the button says so.
* Sends folder names, sizes, dates and the most common file extensions for up to 40 folders. Never file contents. The
  user folder is written as `%USERPROFILE%`, so the Windows username is not sent.
* Runs `claude -p` with all tools and MCP servers disabled, no saved session, a fixed answer format, and a 60 second
  limit. The input goes through stdin. Folder names are treated as data, and answers are displayed as plain text.
* This is a new network use, so `README.md`, `SAFETY.md` and the "no other network code" wording must change. It is
  off until the first-use notice is accepted, and runs only on click.

## Approaches considered

| Approach | Trade-off |
|---|---|
| **A. Built-in list plus Ask Claude (recommended)** | Predictable and testable. New kinds of bloat need an app update. |
| B. Claude chooses what to delete | Handles anything, but one wrong answer loses files, and it needs a connection. |
| C. Windows Storage Sense only | Already on for this PC, but it doesn't clear developer caches or old installers. |

**Rust:** not part of this. In a local test, the current copy-and-verify code ran at about 335 MB/s, while the first
large backup averaged 20 MB/s. The drive, cable and low-priority mode need testing first.

## How it fits the code

* `core/cleanup.py`: the list, scan and clean. Standard library only, no Qt.
* `core/winapi.py`: list running programs and detect open files.
* `core/advisor.py`: builds the request and runs Claude Code.
* `core/config.py`: automatic items (empty by default), last scan time, Claude notice accepted. Old settings files must
  still load.
* `app/cleanup_tab.py`, plus the tab in `mainwindow.py`, the weekly check in `controller.py`, and the work in
  `service.py`. Cleanup and backup never run at the same time.
* The log is `cleanup.jsonl` in the settings folder, because the backup drive may be unplugged.
* English and French strings, user guides, screenshots, changelog, and the vault notes.

## Testing

Tests use temporary folders, never the real caches. They cover each rule above, including junctions, hard links, a
running program inside a cache, a changed folder between scan and clean, malformed or hostile Claude answers, and
Claude Code being absent. UI tests cover defaults, confirmation, and automatic cleaning staying off.

## Order of work

1. Scan and clean engine with its safety tests.
2. Cleanup tab, weekly scan and automatic items.
3. Ask Claude.

Steps 1 and 2 are useful without step 3, so they could ship first.

## My calls to check

* Weekly scan, 1 GB notification threshold, and 7 days for Temp files and crash dumps.
* Everything starts with Auto off.
* No delete button on folders Claude comments on.
* The Recycle Bin is left out, because freed originals may be in it.
