import json
import os
import stat
import struct
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from chest_tracker.counting import replays
from chest_tracker.counting.replays import parse_scan

T0 = datetime(2026, 11, 14, 21, 0, 0)


def entry(**changes):
    base = {"File": "a.replay", "Status": "ok", "StartUtc": "2026-11-14T21:00:00.0000000+00:00",
            "DurationSeconds": 900, "Chests": 12, "Opened": 9, "Broken": 3}
    base.update(changes)
    return base


def summary_header(*, live=False, key=b"\x01" * 16):
    name = "Fortnite".encode("utf-16-le") + b"\x00\x00"
    return (struct.pack("<IIi", 0x1CA2E27F, 7, 1) + bytes(20)  # custom version identifier and version
            + struct.pack("<IIIi", 900_000, 0, 0, -len(name) // 2) + name
            + struct.pack("<IqIIi", int(live), 0, 0, 1, len(key)) + key)


def test_a_finished_replay_is_read():
    c = parse_scan(entry())
    assert (c.chests, c.opened, c.broken) == (12, 9, 3)
    assert c.end - c.start == timedelta(seconds=900)


def test_unfinished_or_broken_scans_are_ignored():
    for bad in (entry(Status="live"), entry(Status="incomplete"), entry(Status="error"),
                entry(StartUtc=None), entry(Chests="x"), entry(DurationSeconds=0), "nope", None):
        assert parse_scan(bad) is None


def test_an_unusual_map_is_noted_but_still_counted():
    c = parse_scan(entry(CountsAsMatch=False, WhyNot="not on the season map"))
    assert c.chests == 12 and "season map" in c.note


def test_recording_end_is_used_instead_of_adding_the_lobby_time_twice():
    count = parse_scan(entry(EndUtc="2026-11-14T21:14:40.125Z"))
    assert count.end - count.start == timedelta(minutes=14, seconds=40, milliseconds=125)


def test_the_folder_waits_for_the_key_then_scans_the_file_once(tmp_path):
    watch = replays.ReplayFolder(tmp_path, datetime.now() - timedelta(seconds=5))
    path = tmp_path / "live.replay"
    path.write_bytes(summary_header(live=True, key=bytes(16)))
    assert watch.next_file() is None and watch.recording
    path.write_bytes(summary_header(key=bytes(16)))
    assert watch.next_file() is None and watch.writing
    path.write_bytes(summary_header())
    finished = watch.next_file()
    assert finished.path == path
    watch.finish(finished, succeeded=True)
    assert watch.next_file() is None


def test_existing_replays_wait_for_explicit_history_import(tmp_path):
    path = tmp_path / "older.replay"
    path.write_bytes(summary_header())
    old = (T0 - timedelta(minutes=1)).timestamp()
    os.utime(path, (old, old))
    watch = replays.ReplayFolder(tmp_path, T0)
    assert watch.next_file() is None and watch.has_files


def test_an_incomplete_write_retries_only_a_few_times(tmp_path):
    path = tmp_path / "locked.replay"
    path.write_bytes(summary_header())
    watch = replays.ReplayFolder(tmp_path, datetime.now() - timedelta(seconds=5))
    for attempt in range(replays.MAX_ATTEMPTS):
        now = attempt * replays.RETRY_DELAY
        candidate = watch.next_file(clock=now)
        assert candidate.path == path
        watch.finish(candidate, succeeded=False, clock=now)
        assert watch.next_file(clock=now + 1) is None
    assert watch.unreadable
    path.write_bytes(summary_header() + b"more replay data")
    assert watch.next_file(clock=now + 2).path == path


def test_a_scanner_that_prints_json_is_read(tmp_path):
    if os.name == "nt":
        return
    script = tmp_path / "fake-scan"
    script.write_text("#!/bin/sh\necho '%s'\n" % json.dumps([entry(), entry(Status="live")]))
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    found = replays.run_scan(script, [tmp_path / "a.replay"])
    assert [c.chests for c in found] == [12]


def test_a_scanner_that_fails_gives_nothing(tmp_path):
    assert replays.run_scan(tmp_path / "does-not-exist", [tmp_path / "a.replay"]) == []
    if os.name != "nt":
        script = tmp_path / "bad-scan"
        script.write_text("#!/bin/sh\necho 'not json'\n")
        script.chmod(script.stat().st_mode | stat.S_IEXEC)
        assert replays.run_scan(script, [tmp_path / "a.replay"]) == []


def test_the_scanner_is_found_by_override(tmp_path, monkeypatch):
    exe = tmp_path / replays.SCANNER_NAME
    exe.write_bytes(b"x")
    monkeypatch.setenv("CHEST_TRACKER_SCANNER", str(exe))
    assert replays.find_scanner() == exe
    monkeypatch.setenv("CHEST_TRACKER_SCANNER", str(tmp_path / "nope"))
    assert replays.find_scanner() is None or replays.find_scanner() != exe


def test_an_unrecognized_header_never_starts_a_full_scan(tmp_path):
    (tmp_path / "broken.replay").write_bytes(b"not-replay-data")
    watch = replays.ReplayFolder(tmp_path, datetime.now() - timedelta(seconds=5))
    assert watch.next_file() is None and watch.unreadable
