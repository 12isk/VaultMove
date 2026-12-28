# VaultMove user guide

VaultMove backs up the folders you pick to an external drive and keeps the older versions of your files. If you
want, it can also free up space on your PC by removing originals that are already safe on the drive.

*En français : [Guide d’utilisation](guide-utilisateur.md).*

- [1. Install and set up](#1-install-and-set-up)
- [2. Everyday use](#2-everyday-use)
- [3. Free up space](#3-free-up-space)
- [4. Cloud folders (OneDrive, Dropbox…)](#4-cloud-folders-onedrive-dropbox)
- [5. Restoring files](#5-restoring-files)
- [6. Updates](#6-updates)
- [7. Settings worth knowing](#7-settings-worth-knowing)
- [8. Cleanup](#8-cleanup)

## 1. Install and set up

1. Download VaultMove from the [latest release](https://github.com/12isk/VaultMove/releases/latest). There are two
   versions. `VaultMove-Setup-x.y.z.exe` is the installer, and the one most people want.
   `VaultMove-Portable-x.y.z.exe` is a single exe that keeps its settings in a folder next to it, so you can run it
   from a USB stick.
2. Windows may say *Windows protected your PC*, because VaultMove isn't code-signed yet. Click **More info**, then
   **Run anyway**. If you'd like to check the file first, compare its SHA-256 with `SHA256SUMS.txt` on the release
   page (in PowerShell: `Get-FileHash .\VaultMove-Setup-x.y.z.exe`).
3. The setup assistant has three steps.
   - First you choose the backup drive. Use an external USB disk or SSD. VaultMove recognises the drive itself
     rather than its letter, so it still finds it when Windows gives it a different letter. It won't accept a
     drive on the same physical disk as your files unless you allow it, because one disk failure would then take
     out both copies.
   - Next you choose what to back up, for example Documents and Pictures. You can change the list later.
   - The last step asks whether to free up space. If you're not sure, leave it off; you can turn it on later
     (section 3).
4. Click **Start Backup**. The first backup copies everything, so it takes a while. After that, VaultMove only copies
   what changed.

## 2. Everyday use

VaultMove sits in the tray next to the clock. Closing the window doesn't stop it; to stop it, right-click the tray
icon and choose **Quit VaultMove**.

By default it backs up every hour and whenever you plug in the backup drive. You can also click **Back Up Now**
(Ctrl+B) at any time. If the drive hasn't been connected for 7 days, a tray notification reminds you.

On a laptop, backups pause while the battery is below 30 %. They also run at low priority, so the PC stays
responsive while they work.

**Back Up Now** can copy files that are open in other programs. To do that it takes a Windows snapshot, which needs
administrator permission, so Windows asks you first. Scheduled backups never ask: they skip open files and try them
again next time.

To see what the next backup would do without changing anything, click **Preview…** (Ctrl+P).

On the drive, the backup is an ordinary folder: current files are in `VaultMove\data\...` and older versions in
`VaultMove\_versions\`. File Explorer can open it, with or without VaultMove installed.

VaultMove keeps every version from the last 24 hours, then one per day for a month, then one per week. It always
keeps the latest copy of each file. If you'd rather not keep versions forever, set a limit in Settings.

## 3. Free up space

Free up space removes originals from your PC once they're safe on the backup drive. From then on the drive holds the
only copy of those files, so keep it somewhere safe and don't reformat it.

To turn it on, go to the Back Up page, switch on **Free up space**, pick the number of days and confirm. VaultMove
then shows a preview listing every file it would remove, and it removes nothing until you've seen that list.

A file is removed only when all of these are true:

- it hasn't changed for the number of days you picked;
- it was backed up in an earlier run, which means the very first backup never frees anything;
- right before removal, VaultMove reads the copy on the drive and the file on your PC again, and both match;
- it isn't a link, a system or read-only file, or in an excluded, protected or cloud folder (see section 4).

For the first week, freed files go to the Recycle Bin, so a mistake is easy to undo. You can change this in
Settings → **Freed files**.

## 4. Cloud folders (OneDrive, Dropbox…)

VaultMove backs up folders synced with OneDrive, Dropbox, Google Drive, iCloud or any other provider, the same as
any other folder. By default it doesn't free space in them, because deleting a file there also deletes it in the
cloud and on your other devices.

If you want it to anyway, go to Settings → **Cloud folders (OneDrive…)** and pick **Back up and free space (also
deletes from the cloud)**. VaultMove asks you to confirm first. Even with this on, it never touches files that are
only online and not downloaded to this PC. The folder list on the Back Up page shows which setting each cloud
folder uses.

## 5. Restoring files

Open **Browse & Restore** (Ctrl+2). Pick a folder at the top right, then a date on the timeline on the right (the
Up and Down arrow keys work too). The list then shows the folder as it was at that time.

Each file has a status. "On this PC" means it's still on your computer. Other files are only on the backup drive
(for example after Free up space) or are older versions.

Select files or folders, then click **Restore** (Ctrl+R) to put them back where they were, or **Restore To…**
(Ctrl+Shift+R) to choose another folder. You can also drag them into File Explorer, which always copies them and
never moves them out of the backup.

A restore never overwrites anything. If a file with the same name already exists, VaultMove saves the restored one
as `name.restored.ext`. It checks every restored file against the backup.

To find a file by name across every backup, use **Search all versions** (Ctrl+F). To see a file's history (when it
was copied, changed, freed or restored), select it and click **Where Is It?** (Ctrl+I).

## 6. Updates

In Settings, **Check for Updates…** looks on GitHub for a newer version. If there is one, it shows what's new.
**Download and Install** then downloads it, checks it against the checksum published with the release, and
upgrades VaultMove in place. You keep your settings and backups. It won't install while a backup is running.

From version 1.2.0, Settings also has **Check for updates automatically**, which is off until you turn it on. With
it on, VaultMove checks once a day. When a new version is out, you get a tray notification and a banner at the top
of the window. Its **Update** button opens the same dialog, and nothing downloads until you click **Download and
Install**.

Those are the only times VaultMove goes online. It only talks to `api.github.com/repos/12isk/VaultMove` and to this
project's release downloads, and it doesn't send any personal data.

## 7. Settings worth knowing

Open Settings with the gear icon or Ctrl+, (Ctrl+comma).

| Setting | What it does |
|---|---|
| Appearance | Light or dark, what the window is made of (Solid, Soft, Frosted or Glass), how strong the blur is, and the accent color. Changes show at once; Cancel undoes them. |
| Back up | How often to back up, from every 15 minutes to once a day. The default is every hour. |
| Back up when the backup drive is connected | Starts a backup as soon as you plug the drive in. |
| Start VaultMove with Windows | Starts VaultMove in the tray when you sign in. |
| Pause on battery below | Skips backups when the battery is low (30 % by default). |
| Open files | Lets Back Up Now copy open files. Windows asks for administrator permission each time. |
| Keep older versions | Forever (with fewer versions kept as they age), or a limit from 1 year down to 1 month. |
| Freed files | Recycle Bin during the first week (the default), always the Recycle Bin, or delete permanently. |
| Cloud folders (OneDrive…) | Back up only (the default), or also free space. See section 4. |
| Language | Same as Windows, English or French. A change applies after a restart. |
| Never back up | Patterns to skip, one per line, such as `*.iso` or `Projects/build/**`. |
| Check for updates automatically | A daily check for a new version, off by default. See section 6. |

Settings also has three buttons. **Delete Old Versions…** frees room on the drive, and still keeps the latest copy
of every file. **Rebuild Index…** is for when the backup's index is damaged. **Open Log Folder** opens the logs.

For the keyboard shortcuts, press Ctrl+/ in the main window.

## 8. Cleanup

The **Cleanup** page (Ctrl+3) finds files that apps leave behind and can make again: uv, npm and pip caches, old Notion
installers, crash reports, and temporary files over 7 days old. It doesn't need the backup drive.

Tick what you want to remove and click **Clean**. These files are deleted permanently, not moved to the Recycle Bin.
Anything recent or in use is kept. The space you get back can be a little different from the size shown.

VaultMove scans once a week, and a scan only looks. You get a notification if 1 GB or more can be cleaned. To have an
item cleaned after each weekly scan, turn on its **Auto** switch.

**More you can delete** lists app caches, installer leftovers and packages of projects you haven't used for a while, best
first. Tick what you want and click **Delete**. This is permanent. Your code stays, but you have to install a project's
packages again before you can run it. Close an app before deleting its cache.

**Your call** lists big files you haven't opened in months, files that look like copies, and old AI models. Your own files
go to the Recycle Bin, so you can get them back; empty it to free the space. Caches, packages and AI models are deleted
permanently. Anything in a folder you back up or sync can't be ticked.

**Apps you rarely use** has an **Uninstall** button that opens the app's own uninstaller.

While VaultMove deletes, the button shows the percentage and about how long it still takes. **Stop** finishes the current
folder first.

**Count app starts** is off by default. When it's on, VaultMove notes which programs are running once a minute, so it
knows what you really use. The counts stay on your PC, and switching it off deletes them.

More detail: [README](../README.md) · [Safety rules](../SAFETY.md) · [Changelog](../CHANGELOG.md)
