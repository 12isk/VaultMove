# Cleanup page (scan and Clean) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** A Cleanup tab that finds re-creatable junk in AppData every week and removes it safely on click, or
automatically per item when the user opts in.

**Architecture:** `core/cleanup.py` holds a fixed catalogue. Each item yields *units* (a file or folder removed
whole). Scan sizes the units; clean works them out again, checks they are unused, and removes them.
`BackupService` runs both on the thread pool under the same busy flag as backups.

**Tech Stack:** Python 3.11 standard library, ctypes, PySide6 Widgets, pytest.

**Spec:** `docs/superpowers/specs/2026-12-27-cleanup-page-design.md`. Ask Claude (stage 3) is not in this plan.

## Global Constraints

* `core/` has no Qt and no third-party imports.
* Only catalogue locations can be cleaned; every item's Auto starts off.
* 7 days for Temp and crash dumps; weekly scan; notify from 1 GB (10^9 bytes).
* Tests never touch the real AppData.
* Every UI string goes through `tr()`/`N_()` and has a French entry.

## Decisions the spec left open

* A folder unit is renamed to `.vaultmove-cleaning-<hex>` beside itself before deletion. Windows refuses the rename
  while anything inside is open, so a folder in use is never half-deleted. Leftovers are removed next time.
* "In use" combines program paths, loaded modules and command lines (npx tools run as `node.exe <script in cache>`).
* uv and npm units written in the last hour are kept, in case an install is running.
* uv's index folders go before its archives. If an index folder is kept, the archives are kept too, so uv is never
  left pointing at missing archives.
* Read-only files are deleted without clearing the attribute, because hard links share it with project files.
* Temp age uses the newest creation or modification time, so freshly extracted old files count as new.

## Review Focus

1. An npx tool running through `node.exe`: its folder is kept.
2. A cache folder that is a junction to somewhere else: the item is skipped and the target untouched.
3. Files hard-linked into a project: not counted, and the project copy stays intact, read-only flag included.
4. A file opened inside a folder between scan and clean: the whole folder is kept.
5. A tick while a cleanup runs: no backup starts, and the backup runs afterwards.

---

### Task 1: Windows helpers

**Files:** modify `vaultmove/core/winapi.py`; test `tests/test_cleanup.py`

**Produces:** `running_programs() -> list[str] | None` (lower-case, backslashes; paths, modules, command lines; None if
they can't be listed), `is_open(path) -> bool`, `delete_file(path) -> None`

- [ ] Tests: this Python's path is listed; a child's script path is listed; an open file reports open; a read-only
  hard link is deleted and the other link stays read-only.
- [ ] Run and see them fail, implement, run and see them pass.

### Task 2: Scan and clean engine

**Files:** create `vaultmove/core/cleanup.py`; test `tests/test_cleanup.py`

**Produces:** `ITEM_IDS`, `scan(...) -> ScanResult`, `clean(ids, log_path, ...) -> CleanResult`, `scan_due(cfg, now)`

- [ ] Tests for each safety rule and catalogue item, plus Review Focus 1 to 4.
- [ ] Run and see them fail, implement, run and see them pass.

### Task 3: Settings, service, weekly schedule

**Files:** modify `core/config.py`, `app/service.py`, `app/controller.py`, `app/tray.py`, `tests/conftest.py`; test
`tests/test_cleanup_app.py`

**Produces:** `Config.cleanup_auto: list`, `Config.cleanup_last_scan_at`, `service.start_cleanup_scan(weekly)`,
`service.start_clean(ids, auto)`, signals `cleanupScanned(object)` and `cleanupDone(object)`, `ctrl.maybe_cleanup()`

- [ ] Tests: old settings load with Auto empty; weekly scan runs without the drive; nothing is deleted when Auto is
  empty; only opted-in items are; unknown ids are ignored; Review Focus 5.

### Task 4: Cleanup tab

**Files:** create `app/cleanup_tab.py`; modify `app/mainwindow.py`; test `tests/test_cleanup_app.py`

- [ ] Tests: Ctrl+3 page opens and scans; answering No deletes nothing; Yes cleans only ticked items; Auto saves.
- [ ] Check screenshots in light, dark, French, and at the minimum window size.

### Task 5: Words and documents

**Files:** `tools/make_ts.py`, `.ts`, `SAFETY.md` (invariant 10), `ARCHITECTURE.md`, `README.md`, `MANUAL_TESTS.md`,
both user guides, `CHANGELOG.md` (1.3.0), `__version__`, `CLAUDE.md`, vault notes

- [ ] Full test suite passes, including translations.
