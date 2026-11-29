# VaultMove user guide

VaultMove backs up chosen folders to an external drive and keeps older versions of your files. If you want, it can
also free up space on your PC by removing originals that are safely on the drive.

*En français : [Guide d’utilisation](guide-utilisateur.md).*

- [1. Install and set up](#1-install-and-set-up)
- [2. Everyday use](#2-everyday-use)
- [3. Free up space](#3-free-up-space)
- [4. Cloud folders (OneDrive, Dropbox…)](#4-cloud-folders-onedrive-dropbox)
- [5. Restoring files](#5-restoring-files)
- [6. Updates](#6-updates)
- [7. Settings worth knowing](#7-settings-worth-knowing)

## 1. Install and set up

1. Download VaultMove from the [latest release](https://github.com/12isk/VaultMove/releases/latest):
   - **`VaultMove-Setup-x.y.z.exe`**: the installer (recommended);
   - **`VaultMove-Portable-x.y.z.exe`**: a single exe that keeps its settings next to itself, for a USB stick for
     example.
2. Windows may show *Windows protected your PC*, because VaultMove isn't code-signed yet. Click **More info**, then
   **Run anyway**. To check the file first, compare its SHA-256 with `SHA256SUMS.txt` on the release page
   (`Get-FileHash .\VaultMove-Setup-x.y.z.exe` in PowerShell).
3. The setup assistant has three steps:
   - **Choose your backup drive.** Use an external USB disk or SSD. VaultMove recognises the drive by its identity,
     not its letter, so it still finds it if Windows gives it another letter. A drive on the same physical disk as
     your files is refused unless you allow it (a disk failure would lose both copies).
   - **Choose what to back up.** Add folders such as Documents and Pictures. You can change this later.
   - **Free up space?** Leave it off for now if you're not sure. You can turn it on later (see section 3).
4. Click **Start Backup**. The first backup copies everything, so it takes a while. Later ones only copy changes.

## 2. Everyday use

- VaultMove lives in the **tray** (next to the clock). Closing the window keeps it running; use **Quit VaultMove**
  in the tray menu to stop it.
- It backs up **every hour** by default, and when you **plug in the backup drive**. Use **Back Up Now** (Ctrl+B) any
  time.
- If the drive hasn't been connected for 7 days, the tray reminds you.
- Backups pause when the laptop is on battery below 30 %, and run at low priority so the PC stays responsive.
- **Back Up Now** can also copy files that are open in other programs. It asks for administrator permission to do
  that (a Windows snapshot). Scheduled backups never ask; they skip open files and try again later.
- To see what the next backup would do without changing anything, click **Preview…** (Ctrl+P).

On the drive, your backup is a normal folder (`VaultMove\data\...`, with older versions in `VaultMove\_versions\`).
You can open it with File Explorer even without VaultMove.

**Older versions** are kept like this: every version from the last 24 hours, one per day for a month, then one per
week. The latest copy of each file is always kept. You can limit how long versions are kept in Settings.

## 3. Free up space

Free up space removes originals from your PC once they're safely on the backup drive. After that, **the backup drive
holds the only copy**, so take it seriously and keep the drive in a safe place.

To turn it on, on the **Back Up** page, switch on **Free up space**, choose the number of days, confirm, and look at
the **preview**: it lists every file that would be removed. Nothing is removed before you've seen it.

A file is only removed when all of these are true:

- it hasn't changed for the number of days you chose;
- it was backed up in an **earlier** run (so the very first backup never frees anything);
- its copy on the drive is read back and matches, and the file on your PC is read again and matches, right before
  removal;
- it isn't a link, a system or read-only file, in an excluded or protected folder, or in a cloud folder (see below).

During the **first week**, freed files go to the **Recycle Bin**, so you can undo easily. You can change that in
Settings → **Freed files**.

## 4. Cloud folders (OneDrive, Dropbox…)

Folders synced with OneDrive, Dropbox, Google Drive, iCloud or another provider are **backed up like any other
folder**. By default VaultMove **never frees space in them**: deleting a file there also deletes it in the cloud and
on your other devices.

If you really want it, Settings → **Cloud folders (OneDrive…)** → **Back up and free space (also deletes from the
cloud)**. VaultMove asks you to confirm first. Even then, files that are online-only (not downloaded to this PC) are
never touched. The folder list on the Back Up page shows which setting applies to each cloud folder.

## 5. Restoring files

Open **Browse & Restore** (Ctrl+2).

- Pick a folder at the top right, then a date on the **timeline** on the right (or use the Up and Down arrows). The
  list shows the folder as it was at that time.
- Each file has a status: **On this PC**, only on the backup drive (for example after Free up space), or an older
  version.
- Select files or folders, then:
  - **Restore** (Ctrl+R) puts them back where they were;
  - **Restore To…** (Ctrl+Shift+R) lets you choose another folder;
  - or drag them to File Explorer (always a copy, never a move).
- Restoring never overwrites anything: if a file with that name exists, the restored one is saved as
  `name.restored.ext`. Every restored file is checked against the backup.
- **Search all versions** (Ctrl+F) finds a file by name in every backup.
- **Where Is It?** (Ctrl+I) shows a file's history: when it was copied, changed, freed or restored.

## 6. Updates

- **Settings → Check for Updates…** looks for a new version on GitHub. If there is one, you see what's new, then
  **Download and Install** downloads it, checks it against its published SHA-256 checksum, and upgrades VaultMove in
  place. Your settings and backups are kept. It won't install while a backup is running.
- **Check for updates automatically** (Settings, off by default, version 1.2.0 and later): VaultMove looks once a day.
  When there's a new version, you get a tray notification and a banner at the top of the window with an **Update**
  button, which opens the same dialog. Nothing is downloaded until you click **Download and Install**.
- These are the only times VaultMove uses the internet. It only contacts `api.github.com/repos/12isk/VaultMove` and
  this project's release downloads, and sends no personal data.

## 7. Settings worth knowing

Open Settings with the gear icon or Ctrl+, (Ctrl+comma).

| Setting | What it does |
|---|---|
| Back up | How often: every 15 minutes to once a day (default: every hour). |
| Back up when the backup drive is connected | Starts a backup when you plug the drive in. |
| Start VaultMove with Windows | Starts it in the tray when you sign in. |
| Pause on battery below | Skips backups on a low battery (default 30 %). |
| Open files | Lets Back Up Now copy open files (asks for administrator permission). |
| Keep older versions | Forever (thinned over time), or 1 year down to 1 month. |
| Freed files | Recycle Bin during the first week (default), always, or delete permanently. |
| Cloud folders (OneDrive…) | Back up only (default), or also free space. See section 4. |
| Language | Same as Windows, English or French (after a restart). |
| Never back up | Patterns to skip, one per line, such as `*.iso` or `Projects/build/**`. |
| Check for updates automatically | Daily update check, off by default. See section 6. |

Other buttons: **Delete Old Versions…** (frees room on the drive; the latest copy of every file is kept),
**Rebuild Index…** (if the backup index is damaged) and **Open Log Folder**.

Keyboard shortcuts: press **Ctrl+/** in the window for the full list.

More detail: [README](../README.md) · [Safety rules](../SAFETY.md) · [Changelog](../CHANGELOG.md)
