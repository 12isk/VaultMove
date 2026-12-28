# Manual tests

Automated tests cover the engine, crash recovery, the UI (offscreen) and the frozen exe's self-test. The items
below need real hardware, a real desktop session or administrator rights, and were **not** run automatically.
Run them on a fresh Windows 11 VM (or PC) with a USB drive.

## What is verified and what is not

| Area | Status |
|---|---|
| Core engine, invariants, crash injection, faults, e2e, CLI | Automated; passing locally (Windows 11, Python 3.11) and in CI |
| 200k-file incremental scan | Automated; 5.1 s locally on an SSD (limit 60 s) |
| UI windows, tabs, backup from UI, restore from UI, timeline, search, French | Automated offscreen + screenshots |
| Frozen onedir and onefile exes start, show windows, load French, run a backup | Automated (`--selftest`), run locally and in CI |
| Inno Setup installer build | **CI only** (not built locally) |
| Installer install / uninstall | **Manual** (below) |
| Real USB plug/unplug (`WM_DEVICECHANGE`) | **Manual** (the polling fallback is automated) |
| Tray icon, menu, balloon notifications on a real desktop | **Manual** |
| Real VSS snapshot through UAC | **Manual** (protocol and path policy are automated with a fake snapshot) |
| Recycle Bin with a real file | CI only (`VAULTMOVE_REAL_RECYCLE=1`) |
| Symlink not followed | Skipped without Developer Mode; junctions always tested |
| Start with Windows after a real sign-in | **Manual** (registry value itself is automated) |
| Sleep / resume, battery threshold on a laptop | **Manual** (logic automated with a fake power status) |
| High DPI 150 %/200 %, text scaling, screen reader names | **Manual** |
| Code signing | Not done (no certificate yet) |

## Checklist

Prepare: a test folder `C:\VMTest` with a few files, including one file older than 30 days. Make one with
PowerShell: `(Get-Item C:\VMTest\old.txt).LastWriteTime = (Get-Date).AddDays(-90)`. Note its SHA-256:
`Get-FileHash C:\VMTest\old.txt`.

1. **Install**: run `VaultMove-Setup-x.y.z.exe`. SmartScreen: "More info" → "Run anyway". No admin prompt (per-user
   install). Keep "Start VaultMove when I sign in" ticked. VaultMove opens the setup wizard.
2. **Wizard**: step 1 lists your USB drive first and shows free space. Pick it. A folder on `C:` shows the
   same-disk warning and requires the extra tick. Step 2: untick the defaults, add `C:\VMTest`. Step 3: turn on
   "Free up space", 30 days. **Start Backup stays disabled** until you click Preview and tick the confirmation. The
   preview lists `old.txt` under "Freed after this backup is verified" and nothing under "Will be freed".
3. **First backup**: starts automatically. The tray icon shows progress. `E:\VaultMove\data\<id>\` contains your
   files. `old.txt` is still on the PC (it is only freed on a later run).
4. **Tray**: close the window. A notification says VaultMove is still running. Right-click the tray icon: Back Up
   Now, Open VaultMove, Browse Backups, Pause/Resume, Quit all work. Left-click opens the window.
5. **Offload**: click Back Up Now again. `old.txt` disappears from `C:\VMTest` and is in the Recycle Bin (first
   week). In Browse & Restore it shows "Backup drive only". "Where Is It?" says it was removed after verification
   and names its vault path.
6. **Versioning**: edit a file in `C:\VMTest`, Back Up Now. `_versions\<time>\...` holds the old copy. In Browse &
   Restore, move the timeline to the previous backup: the old content is listed.
7. **Unplug / replug**: safely remove the USB drive. The status says "Backup drive not connected" and nothing is
   written to C:. Change a file, plug the drive back in: within ~10 s a backup starts by itself. Also try a
   different drive letter (Disk Management → change letter): it is still recognised.
8. **Restore an offloaded file**: select `old.txt`, Restore. It returns to `C:\VMTest\old.txt`. `Get-FileHash`
   matches the value noted at the start. It is not freed again on the next run.
9. **No overwrite**: restore a file that still exists locally with different content. You get
   `name.restored.ext` next to it; the local file is unchanged.
10. **Open file (VSS)**: open a file so it is locked, e.g. an Outlook `.pst` or a SQLite DB held open. A scheduled
    run reports it as skipped. Back Up Now: a UAC prompt appears; accept it, and the file is copied from a snapshot.
    Decline it, and the file is skipped with a clear message. Afterwards, `vssadmin list shadows` (admin) shows no
    leftover VaultMove snapshot.
11. **Start with Windows**: sign out and in. VaultMove starts in the tray with no window.
12. **Single instance**: start VaultMove again from the Start menu. The existing window comes forward; no second
    tray icon.
13. **Portable**: copy `VaultMove-Portable-x.y.z.exe` to a USB stick and run it. Settings appear in
    `VaultMove-Data\` next to the exe, not in `%APPDATA%`.
14. **Display**: set Windows scaling to 150 % and 200 % and switch light/dark mode while VaultMove is open: text is
    crisp and the theme follows. Tab through the Back Up page and the wizard with the keyboard only. Narrator reads
    the button and list names.
    With VaultMove open, let the screen turn off (or close and reopen the lid, or press Win+P → *PC screen only* /
    *Duplicate*), then wake it: the window is drawn at the same scale as before, inside the screen. Resize the
    window from its smallest size to maximised: nothing is cut off; on a wide window the Back Up cards stay centred.
15. **Laptop**: unplug the charger below the battery threshold (Settings). Scheduled backups pause; plugging back in
    resumes them. Sleep and wake: a backup check happens within a minute.
16. **Uninstall**: Settings → Apps → VaultMove → Uninstall. Choose whether to keep settings. The backup drive is
    untouched, and the Run entry is gone (`reg query HKCU\Software\Microsoft\Windows\CurrentVersion\Run`).
17. **Language**: Settings → Language → Français, restart. All texts are French, including standard buttons.
18. **In-app update (installed)**: with 1.1.0 installed and a newer release published, go to Settings → Check for
    Updates. It shows the new version and notes. Click Download and Install: VaultMove closes, upgrades silently and
    reopens. Settings → version shows the new number; backups and folders are unchanged. Start a backup first:
    installing is refused while it runs.
19. **In-app update (portable)**: same from `VaultMove-Portable-1.1.0.exe` on a USB stick. The new exe appears
    next to it, starts, and the old exe is removed. `VaultMove-Data` is kept.
19b. **Automatic update check (1.2.0+)**: Settings → tick *Check for updates automatically* → Save, with an older
    version installed and a newer release published. A tray notification appears; clicking it (or the window
    banner's *Update* button) opens Check for Updates. Nothing is downloaded until Download and Install. Untick
    it: no more requests (check with Resource Monitor → Network, or the log line "automatic update check").
20. **This PC card**: the Back Up page shows the drive(s) of your folders with free space; fill a drive above 90 %
    and the text turns orange ("almost full").
21. **Cleanup (1.3.0+)**: open Cleanup (Ctrl+3). The first visit scans, and sizes look plausible. Start a tool with
    `npx` or `uvx`, wait an hour, scan and clean npm/uv: the tool keeps working and its folder is reported as kept.
    `%APPDATA%\VaultMove\cleanup.jsonl` lists what was removed. Clicking the weekly notification opens this page.
22. **Suggestions (1.3.0+)**: on the Cleanup page, tick one cache of a closed app and one `node_modules` of an old
    project, then Delete. Both are gone, the project's code is untouched, and `npm install` brings the packages back.
    Leave an app open and try to delete its cache: it is kept. Switch on Count app starts, start an app twice, wait a
    minute each time: `usage.json` shows 2 starts. Switch it off: the file is gone.
23. **Your call (1.3.0+)**: tick a large file of your own and Delete: it is in the Recycle Bin and can be restored. Delete
    something big: the button and the top of the page show the same rising percentage, and Stop finishes the current
    folder. Uninstall on an app asks first, then opens that app's uninstaller.
24. **Appearance (1.3.0+)**: Settings → Appearance. Try each material in light and dark, move the window over the desktop
    and scroll: no flicker, text readable, the title bar matches. Cancel brings the old look back, Save keeps it after a
    restart. Turn transparency off in Windows: Solid is shown. Repeat at 100 % and 200 % scaling, on a second screen, and
    in Windows high contrast. Frosted and Glass (1.3.1+): drag and resize over other windows, snap, maximise, minimise,
    switch virtual desktop, open Settings, quit: the blur stays exactly behind the window and never remains alone.
