"""Read the recorder's opened and broken chests from a finished Fortnite replay."""

import json
import logging
import os
import re
import struct
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from chest_tracker.system.paths import resource_folder

log = logging.getLogger("chest-tracker")

SCANNER_NAME = "chest-scan.exe" if os.name == "nt" else "chest-scan"
SLACK = timedelta(seconds=90)  # clocks and the first-chest time are only roughly aligned
POLL_INTERVAL_MS = 1500
GIVE_UP_AFTER = timedelta(minutes=4)  # keep the live estimate if Fortnite never finishes the file
SCAN_TIMEOUT = 120
RETRY_DELAY = 4.0
MAX_ATTEMPTS = 3


@dataclass
class ReplayCount:
    file: str
    chests: int
    opened: int
    broken: int
    start: datetime  # local time, no timezone
    end: datetime
    note: str = ""
    kinds: dict = field(default_factory=dict)  # "Chest": 12, "Buried chest": 2 ...
    treasures: list = field(default_factory=list)  # {"name", "kind", "golden", "at"}
    chest_times: list = field(default_factory=list)  # when each chest was searched, Unix seconds (UTC)
    chest_spots: list = field(default_factory=list)  # where you stood at each search, [x, y] in centimetres (or None)
    vehicle_loot_unexplained: int = 0
    chest_kinds: list = field(default_factory=list)  # the type of each search, same order as chest_times
    chest_broken: list = field(default_factory=list)  # 1 where that chest was broken instead of opened

    @property
    def start_key(self) -> str:
        return self.start.isoformat(timespec="seconds")

    def as_match(self) -> dict:
        return {
            "start": self.start_key, "end": self.end.isoformat(timespec="seconds"),
            "chests": self.chests, "opened": self.opened, "broken": self.broken, "source": "replay",
            "replay_start": self.start_key, "vehicle_loot_unexplained": self.vehicle_loot_unexplained,
            "kinds": self.kinds, "treasures": self.treasures, "chest_times": self.chest_times,
            **({"chest_spots": self.chest_spots} if self.chest_spots else {}),
            **({"chest_kinds": self.chest_kinds, "chest_broken": self.chest_broken} if self.chest_kinds else {}),
        }


def default_replay_folder() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    root = Path(base) if base else Path.home() / "AppData" / "Local"
    return root / "FortniteGame" / "Saved" / "Demos"


def find_scanner() -> Path | None:
    """The chest-scan program that ships with the app (or sits next to it), if there is one."""
    override = os.environ.get("CHEST_TRACKER_SCANNER")
    folders = [resource_folder()]
    if getattr(sys, "frozen", False):
        folders.append(Path(sys.executable).resolve().parent)
    candidates = ([Path(override)] if override else []) + [f / SCANNER_NAME for f in folders]
    return next((c for c in candidates if c.is_file()), None)


def _local(moment: datetime) -> datetime:
    """A moment as plain local time, the way the match log stores it."""
    if moment.tzinfo is None:
        return moment
    return moment.astimezone().replace(tzinfo=None)


def _utc_to_local(text: str) -> datetime:
    """A .NET round-trip time such as 2026-11-14T21:32:16.1234567Z, as plain local time."""
    text = re.sub(r"(\.\d{6})\d+", r"\1", text.strip().replace("Z", "+00:00"))
    moment = datetime.fromisoformat(text)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return _local(moment)


def clean_kinds(raw) -> dict:
    """A {name: count} table of chest types, keeping only sensible entries."""
    if not isinstance(raw, dict):
        return {}
    kinds = {}
    for name, number in raw.items():
        try:
            if str(name) and int(number) > 0:
                kinds[str(name)[:60]] = int(number)
        except (TypeError, ValueError):
            continue
    return kinds


MAX_TIMES = 600


def clean_times(raw) -> list:
    if not isinstance(raw, list):
        return []
    return [t for t in raw[:MAX_TIMES] if isinstance(t, int) and not isinstance(t, bool) and 0 < t < 4_000_000_000]


MAX_COORD = 2_000_000  # a few times the size of the island; anything bigger is a misread


def clean_spots(raw) -> list:
    """Where each chest was searched, as [x, y] whole numbers or None. Same order as the chest times."""
    if not isinstance(raw, list):
        return []
    spots = []
    for spot in raw[:MAX_TIMES]:
        ok = (isinstance(spot, (list, tuple)) and len(spot) == 2
              and all(isinstance(v, int) and not isinstance(v, bool) and abs(v) <= MAX_COORD for v in spot))
        spots.append([spot[0], spot[1]] if ok else None)
    return spots if any(spots) else []


def clean_chest_kinds(raw) -> list:
    """The type name of each searched chest, or [] when the list isn't usable."""
    if not isinstance(raw, list):
        return []
    kinds = [k.strip()[:40] if isinstance(k, str) and k.strip() else "Chest" for k in raw[:MAX_TIMES]]
    return kinds


def clean_chest_broken(raw, count: int) -> list:
    """1 for each chest that was broken, 0 for opened, as long as `count` entries."""
    values = [1 if v in (1, True) else 0 for v in raw[:count]] if isinstance(raw, list) else []
    return values + [0] * (count - len(values))


def clean_treasures(raw) -> list:
    """Treasure finds as {"name", "kind", "golden", "at"}; anything malformed is dropped."""
    found = []
    for t in raw[:50] if isinstance(raw, list) else []:
        if not isinstance(t, dict) or not isinstance(t.get("Name"), str) or not t["Name"].strip():
            continue
        at = t.get("At")
        kind = t.get("Kind")
        found.append({
            "name": t["Name"].strip()[:120], "kind": kind if isinstance(kind, str) and len(kind) <= 20 else None,
            "prize_id": t["PrizeId"][:80] if isinstance(t.get("PrizeId"), str) else None,
            "golden": t.get("Golden") is True,
            "at": at if isinstance(at, int) and not isinstance(at, bool) and 0 < at < 4_000_000_000 else None,
        })
    return found


def parse_scan(entry: dict) -> ReplayCount | None:
    """One finished replay from chest-scan's JSON, or None if it isn't a readable finished match."""
    if not isinstance(entry, dict) or entry.get("Status") != "ok":
        return None
    try:
        start = _utc_to_local(str(entry["StartUtc"]))
        seconds = int(entry.get("DurationSeconds") or 0)
        end = start + timedelta(seconds=seconds)
        if isinstance(entry.get("EndUtc"), str):
            recording_end = _utc_to_local(entry["EndUtc"])
            if recording_end >= start:
                end = recording_end
        chests = int(entry["Chests"])
        broken = int(entry.get("Broken", 0))
        opened = int(entry.get("Opened", chests - broken))
        unexplained = max(0, int(entry.get("VehicleLootUnexplained") or 0))
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    if min(chests, opened, broken) < 0 or opened + broken != chests or seconds <= 0:
        return None
    note = str(entry.get("WhyNot") or "") if entry.get("CountsAsMatch") is False else ""
    return ReplayCount(str(entry.get("File", "")), chests, opened, broken, start, end, note,
                       clean_kinds(entry.get("Kinds")), clean_treasures(entry.get("Treasures")),
                       clean_times(entry.get("ChestTimes")), clean_spots(entry.get("ChestSpots")), unexplained,
                       *_per_chest(entry))


def _per_chest(entry: dict) -> tuple[list, list]:
    kinds = clean_chest_kinds(entry.get("ChestKinds"))
    return kinds, clean_chest_broken(entry.get("ChestBroken"), len(kinds)) if kinds else []


def run_scan(scanner: Path, files: list[Path], timeout: float = SCAN_TIMEOUT) -> list[ReplayCount]:
    """Ask chest-scan to read these replays. Returns the ones that were readable and finished."""
    if not files:
        return []
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        done = subprocess.run(
            [str(scanner), "--json", "--timeout", str(int(timeout)), *map(str, files)],
            capture_output=True, timeout=timeout + 30, creationflags=flags,
        )
        entries = json.loads(done.stdout.decode("utf-8-sig"))
    except (OSError, subprocess.SubprocessError, ValueError, UnicodeDecodeError) as error:
        log.warning("The replay scanner failed: %s", error)
        return []
    if not isinstance(entries, list):
        return []
    return [r for r in (parse_scan(e) for e in entries) if r is not None]


def replay_file_state(path: Path) -> str:
    """Read only the replay summary, the same fields the scanner checks before decoding."""
    try:
        with path.open("rb") as stream:
            magic, version = struct.unpack("<II", stream.read(8))
            if magic != 0x1CA2E27F:
                return "unreadable"
            if version >= 7:
                version_count, = struct.unpack("<i", stream.read(4))
                if not 0 <= version_count <= 64:
                    return "unreadable"
                stream.seek(version_count * 20, os.SEEK_CUR)
            stream.seek(12, os.SEEK_CUR)  # length, net version, changelist
            name_length, = struct.unpack("<i", stream.read(4))
            stream.seek(-2 * name_length if name_length < 0 else name_length, os.SEEK_CUR)
            live, = struct.unpack("<I", stream.read(4))
            if live:
                return "recording"
            stream.seek(12, os.SEEK_CUR)  # timestamp and compression flag
            encrypted, = struct.unpack("<I", stream.read(4))
            if not encrypted:
                return "ready"
            key_length, = struct.unpack("<i", stream.read(4))
            if 0 < key_length <= 256:
                key = stream.read(key_length)
                if len(key) == key_length and any(key):
                    return "ready"
    except (OSError, struct.error):
        pass  # Fortnite may still be updating the header or rotating the file.
    return "writing"


@dataclass(frozen=True)
class ReplayFile:
    path: Path
    identity: tuple[int, int, int]  # inode, modification time in nanoseconds, size


class ReplayFolder:
    """Find newly finished recordings and avoid starting the scanner twice for the same file."""

    def __init__(self, path: Path, since: datetime):
        self.path = path
        self.since = since.timestamp()
        self.has_files = False
        self.recording = False
        self.writing = False
        self.unreadable = False
        self._finished: set[tuple[int, int, int]] = set()
        self._retries: dict[tuple[int, int, int], tuple[int, float]] = {}
        self._last_success_ns = 0

    def next_file(self, clock: float | None = None) -> ReplayFile | None:
        now = time.monotonic() if clock is None else clock
        self.has_files = self.recording = self.writing = self.unreadable = False
        ready = []
        for path in self.path.glob("*.replay"):
            try:
                stat = path.stat()
            except OSError:
                continue
            self.has_files = True
            if stat.st_mtime < self.since:
                continue
            identity = (stat.st_ino, stat.st_mtime_ns, stat.st_size)
            if identity in self._finished:
                continue
            retries, retry_at = self._retries.get(identity, (0, 0.0))
            if retries >= MAX_ATTEMPTS:
                self.unreadable |= stat.st_mtime_ns >= self._last_success_ns
            elif retry_at <= now:
                state = replay_file_state(path)
                if state == "ready":
                    ready.append(ReplayFile(path, identity))
                self.recording |= state == "recording"
                self.writing |= state == "writing"
                self.unreadable |= state == "unreadable" and stat.st_mtime_ns >= self._last_success_ns
        return min(ready, key=lambda file: file.identity[1], default=None)

    def finish(self, file: ReplayFile, succeeded: bool, clock: float | None = None) -> None:
        if succeeded:
            self._finished.add(file.identity)
            self._retries.pop(file.identity, None)
            self._last_success_ns = max(self._last_success_ns, file.identity[1])
            return
        now = time.monotonic() if clock is None else clock
        attempts, _ = self._retries.get(file.identity, (0, 0.0))
        self._retries[file.identity] = (attempts + 1, now + RETRY_DELAY)


@dataclass
class Miss:
    """Why no replay count came back: "folder" (not found), "none" (nothing saved for the match), "unreadable"."""

    reason: str


MISS_TEXT = {
    "folder": "Fortnite's replay folder wasn't found. Check the folder in Settings.",
    "none": "No replay was saved for that match. Is Record Replays turned on in Fortnite's settings?",
    "unreadable": "A replay was found but couldn't be read. A Fortnite update may have changed the replay format.",
}
