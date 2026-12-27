"""Usage counts: Windows' records and VaultMove's own opt-in counter."""

import os
import struct
import sys

import pytest

from vaultmove.core import usage, winapi

FT = 116444736000000000   # 1970 as a Windows file time


def dest_list(rows, version=6):
    b = struct.pack("<II", version, len(rows)) + bytes(24)
    for path, uses, last in rows:
        e = bytearray(130)
        struct.pack_into("<Q", e, 100, int(last * 1e7) + FT)
        struct.pack_into("<I", e, 116, uses)
        struct.pack_into("<H", e, 128, len(path))
        b += bytes(e) + path.encode("utf-16le") + bytes(4)
    return b


def ole(stream):
    """A minimal compound file with one large stream called DestList."""
    stream = stream.ljust(4096, b"\0")
    n = -(-len(stream) // 512)
    fat = [0xFFFFFFFD, 0xFFFFFFFE] + [i + 3 for i in range(n - 1)] + [0xFFFFFFFE]
    head = bytearray(512)
    head[:8] = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
    struct.pack_into("<HH", head, 30, 9, 6)
    struct.pack_into("<II", head, 44, 1, 1)
    struct.pack_into("<I", head, 60, 0xFFFFFFFE)
    struct.pack_into("<109I", head, 76, 0, *[0xFFFFFFFF] * 108)

    def entry(name, kind, start, size):
        e = bytearray(128)
        raw = name.encode("utf-16le")
        e[:len(raw)] = raw
        struct.pack_into("<HB", e, 64, len(raw) + 2, kind)
        struct.pack_into("<IQ", e, 116, start, size)
        return bytes(e)

    folder = entry("Root Entry", 5, 0xFFFFFFFE, 0) + entry("DestList", 2, 2, len(stream)) + bytes(256)
    return bytes(head) + struct.pack("<128I", *fat, *[0xFFFFFFFF] * (128 - len(fat))) + folder + stream.ljust(n * 512, b"\0")


def test_jump_lists_are_added_up_and_bad_files_skipped(tmp_path):
    a = dest_list([(r"C:\Vid\A.mp4", 5, 1000.0), ("knownfolder:{x}", 9, 2000.0)])
    (tmp_path / "1").write_bytes(ole(a))
    (tmp_path / "2").write_bytes(ole(dest_list([(r"c:\vid\a.MP4", 2, 3000.0)])))
    (tmp_path / "old").write_bytes(ole(dest_list([(r"C:\x", 2, 3000.0)], version=1)))
    (tmp_path / "junk").write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\xff" * 700)
    (tmp_path / "cut").write_bytes(ole(a)[:1200])
    (tmp_path / "empty").write_bytes(b"")
    assert usage.file_opens(str(tmp_path)) == {r"c:\vid\a.mp4": (7, 3000.0)}
    assert usage.file_opens(str(tmp_path / "missing")) == {}


def test_reading_this_pcs_records_never_fails():
    for name, n, last in usage.app_uses():
        assert name == name.lower() and n >= 0 and (last is None or last > 0)
    usage.file_opens()


def test_process_starts_includes_this_program():
    mine = [t for p, t in winapi.process_starts() if os.path.basename(p).lower().startswith("python")]
    assert mine and all(1e9 < t < 1e10 for t in mine)


def test_one_start_is_counted_once_however_many_processes(tmp_path):
    t = usage.Tracker(str(tmp_path / "usage.json"))
    exe = r"C:\Apps\Browser.exe"
    t.look(100, [(exe, 50)])
    t.look(160, [(exe, 50), (exe, 130), (exe, 140)])
    assert t.uses() == [(exe.lower(), 1, 160)]
    t.look(220, [])
    t.look(280, [(exe, 250)])
    assert t.uses() == [(exe.lower(), 2, 280)]


def test_restarting_vaultmove_does_not_count_again_but_missed_starts_do(tmp_path):
    p = str(tmp_path / "usage.json")
    usage.Tracker(p).look(100, [("c:\\a.exe", 50), ("c:\\b.exe", 60)])
    t = usage.Tracker(p)
    t.look(1000, [("c:\\a.exe", 50), ("c:\\b.exe", 900)])
    assert {x[0]: x[1] for x in t.uses()} == {"c:\\a.exe": 1, "c:\\b.exe": 2}


def test_windows_programs_are_ignored_and_forget_removes_the_file(tmp_path, monkeypatch):
    monkeypatch.setenv("SystemRoot", r"C:\Windows")
    p = tmp_path / "usage.json"
    t = usage.Tracker(str(p))
    t.look(100, [(r"C:\Windows\explorer.exe", 1), (r"C:\x.exe", 1)])
    assert [x[0] for x in t.uses()] == [r"c:\x.exe"] and p.exists()
    t.forget()
    assert t.uses() == [] and not p.exists()


@pytest.mark.parametrize("text", ["", "{", "[]", '{"apps": 3}', '{"apps": {"a": []}, "since": 1, "last_look": 1}'])
def test_a_damaged_usage_file_starts_over(tmp_path, text):
    p = tmp_path / "usage.json"
    p.write_text(text)
    t = usage.Tracker(str(p))
    t.look(100, [("c:\\a.exe", 50)])
    assert t.uses() == [("c:\\a.exe", 1, 100)]
