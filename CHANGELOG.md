# Changelog

## 1.3.1

* **Frosted and Glass are real now.** They blur whatever is behind VaultMove, live: other windows, video, the desktop.
  Where Windows can't do that, they show the blurred desktop picture instead.
* **Blur slider** in Settings → **Appearance**, for Frosted and Glass: from perfectly clear to very blurred.
* **Soft works now.** In 1.3.0 the installed app could not read JPEG desktop pictures, so every window material looked
  like the same plain grey.
* **More color in light mode.** Dark desktop pictures were almost hidden behind a grey tint. Their colors now show
  through, and text is as readable as before.

## 1.3.0

* **New look.** The page switcher, search and settings float at the top while pages scroll beneath them. Buttons are
  rounder, and each page has one main button.
* **Themes:** Settings → **Appearance**. Light, dark or the same as Windows; a window made of **Solid**, **Soft**,
  **Frosted** or **Glass**; and an accent color: eight presets, the Windows color, or your own. Changes show at once,
  and Cancel undoes them. Text stays readable on any desktop picture, and Solid is used when transparency is off in
  Windows.
* **Backups find changes faster.** The Rust scanner now reads the folders, several at once: about half the time on
  50,000 files or more. Small folders take as long as before.
* **New Cleanup page.** It finds files that apps leave behind and can make again: uv, npm and pip caches, old Notion
  installers, crash reports, and temporary files over 7 days old. Tick what you want and click **Clean**. These are
  deleted permanently, so VaultMove asks first.
* **Weekly scan.** It only looks. If 1 GB or more can be cleaned you get a notification. Each item also has an
  **Auto** switch, off by default, that cleans it after the weekly scan.
* **Kept safe:** only a fixed list of places can be cleaned. Anything in use, your backed-up folders, the backup drive
  and cloud folders are left alone, and every removal is written to `cleanup.jsonl` next to your settings.
* **More you can delete:** a fast search of the whole drive finds app caches, installer leftovers and packages of
  projects you no longer work on, ranked by size, last use and how often you use them. Nothing is ticked for you.
* **Your call:** big files you haven't opened in months, likely copies, old AI models. Your own files go to the Recycle
  Bin.
* **Apps you rarely use**, each with a button that opens its own uninstaller.
* While it cleans, the page shows the percentage, about how long it still takes, and what happened to each item.
* **Count app starts** (off by default) makes the ranking more accurate over time. The counts stay on your PC.
* The search box gets narrower in small windows, so page names are never cut off.

## 1.2.2

* **Settings has a sidebar.** Pages for General, Schedule and power, Backup, Free up space, Updates and
  Maintenance, each with short labels and a note under the ones that need it. Changes still apply only when you
  click Save, and the warnings for cloud folders, a same-disk backup drive and language changes are unchanged.
* **Collapsible:** the button at the top of the sidebar shrinks it to icons; it also does this by itself in a narrow
  window. Ctrl+1 to Ctrl+6 jump between pages.

## 1.2.1

* **Quieter look.** Blue now marks only the main button, backup progress, your selection and "Now" on the
  timeline; folder icons and disk bars are grey.
* **Status at a glance:** next to the backup status, a small mark shows a check when backed up, a ring that fills
  during a backup, and a warning on errors, instead of the large app icon.
* **Browse & Restore:** each file's status is a small coloured dot with plain text, and dates use one format
  everywhere ("19 Oct 13:12", with the year only when it isn't this year).
* **Smaller touches:** lighter page title, a bin icon for Free up space, both drive cards line up, and the update
  banner is a plain card.
* **Website:** new layout, shorter text in English and French, and screenshots of the new look.

## 1.2.0

* **New version notice (opt-in).** New setting *Check for updates automatically* in Settings, **off by default**.
  When it's on, VaultMove asks GitHub for the latest release at most once a day. If there's a newer version you get
  a tray notification and a banner in the window with an **Update** button, which opens Check for Updates. Nothing
  is downloaded or installed until you click *Download and Install*. With the setting off, VaultMove still only goes
  online when you click Check for Updates.
* **Website and user guide:** a download page (`website/`) and a short user guide (`docs/user-guide.md`).

## 1.1.2

* **Display scaling:** after the screen turned off and back on, the window could come back drawn too small (at
  100 % instead of your Windows scaling). VaultMove now re-attaches its windows to the real screen and redraws
  them at the right scale whenever a display is added, removed or changes scale.
* **Window sizes:** windows open at a size that fits the screen (the main window used to be taller than a
  1080p screen at 150 %) and are kept inside it. The smallest main window is now 720 × 480.
* **Resizing:** on wide windows the Back Up page stays centred instead of stretching edge to edge; the folder list
  is as tall as its folders; the "days" box no longer cuts off its text; Settings scrolls when the screen is short.
* **Rounder corners:** cards 14 px, panels 18 px, buttons and fields 9 px.

## 1.1.1

* **Free space in OneDrive folders (opt-in).** New setting *Cloud folders (OneDrive…)* in Settings:
  * *Back up only, never free space* (default, same as before);
  * *Back up and free space (also deletes from the cloud)*, which asks for confirmation first: a freed file is
    also deleted from OneDrive online and from your other devices, so the backup drive holds the only copy.
  Online-only files (not on this PC) are never freed, and every other safety check still applies.
  The folder list shows which setting is in effect for each cloud folder.

## 1.1.0

* **Check for Updates** (Settings): downloads the new version from this project's GitHub Releases, verifies its
  SHA-256 checksum, and upgrades in place (installed or portable). Settings and backups are kept. VaultMove only
  goes online when you click the button.
* **This PC** card on the Back Up page: used and free space of the drive(s) holding your backed-up folders.
* **New look**, following the macOS design skill:
  * a 52 px top bar with search always visible (Ctrl+F) and a settings gear;
  * Apple's type scale and colours, 8 px cards, hairline edges, monoline icons;
  * keyboard hints next to the actions and a shortcut cheat sheet (Ctrl+/);
  * toasts for confirmations and proper empty states;
  * a floating action bar that appears when files are selected;
  * new shortcuts: Ctrl+R, Ctrl+Shift+R, Ctrl+I, Ctrl+N, Ctrl+P, Ctrl+.;
  * drag folders in from Explorer, drag files out (copy only, so a drag can never move a file out of the backup);
  * a page-slide transition.
  The standard Windows title bar is kept.
* **Safety:** files in a OneDrive folder could be freed (sent to the Recycle Bin), which also removes them from
  OneDrive. Cause: Windows disguises OneDrive placeholders from apps that don't opt in, so the folder looked
  ordinary. VaultMove now opts in and never frees space in any cloud-synced folder (still backs it up).
* Setup wizard: Start Backup works without clicking Preview first (it shows the preview, then starts).

## 1.0.0 (unreleased)

First version.

* Versioned backup of chosen folders to an external drive, identified by volume GUID + vault UUID.
* Incremental scan (size + mtime, hash on mismatch); 200k unchanged files in ~5 s on an SSD.
* Older copies kept in `_versions/`, thinned to all of the last 24 h, daily for a month, weekly after.
* Optional "free up space" (offload): off by default, needs confirmation and a preview, verifies both the original
  and the copy before deleting, Recycle Bin during the first week.
* Crash-safe: verified `.vmtmp` writes, write-ahead journal, recovery on next run; append-only event log.
* Browse & Restore with a timeline, search across all versions, "Where Is It?" history, verified restore that never
  overwrites.
* Tray app: scheduled runs, run on drive plug-in, pause on low battery, low-priority I/O, start with Windows.
* Open-file backup through an elevated VSS helper (manual Back Up Now only).
* English and French. Light and dark themes following Windows.
* CLI harness (`python -m vaultmove.cli`).
* GitHub Actions: tests, 200k-file performance test, screenshots, PyInstaller onedir + onefile, Inno Setup
  installer, size report, optional code signing.
