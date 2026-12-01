"""Chests per match: the running count, the saved history and the average/median/best."""

import csv
import statistics
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from chest_tracker.counting import replays
from chest_tracker.data.settings import _write_json, read_json

MAX_HISTORY = 5000
STALE_AFTER = timedelta(hours=2)  # a match left open this long when the app starts is finished


@dataclass
class MatchStats:
    matches: int
    average: float
    median: float
    best: int


def _clean(m: dict) -> dict:
    """A saved match, keeping only the fields we know. The replay fields are optional."""
    record = {"start": str(m["start"]), "end": str(m["end"]), "chests": int(m["chests"])}
    if m.get("source") in ("replay", "import"):
        record.update(source=m["source"], opened=max(0, int(m["opened"])), broken=max(0, int(m["broken"])))
        if isinstance(m.get("replay_start"), str):
            record["replay_start"] = m["replay_start"]
        if isinstance(m.get("vehicle_loot_unexplained"), int) and m["vehicle_loot_unexplained"] > 0:
            record["vehicle_loot_unexplained"] = m["vehicle_loot_unexplained"]
        if m.get("batch"):
            record["batch"] = str(m["batch"])
        kinds = replays.clean_kinds(m.get("kinds"))
        if kinds:
            record["kinds"] = kinds
        treasures = [dict(t, name=t["name"], kind=t.get("kind"), golden=t.get("golden") is True, at=t.get("at"),
                          prize_id=t.get("prize_id"))
                     for t in m.get("treasures", []) if isinstance(t, dict) and isinstance(t.get("name"), str)]
        if treasures:
            record["treasures"] = treasures[:50]
        times = replays.clean_times(m.get("chest_times"))
        if times:
            record["chest_times"] = times
        spots = replays.clean_spots(m.get("chest_spots"))
        if spots:
            record["chest_spots"] = spots
        chest_kinds = replays.clean_chest_kinds(m.get("chest_kinds"))
        if chest_kinds:
            record["chest_kinds"] = chest_kinds
            record["chest_broken"] = replays.clean_chest_broken(m.get("chest_broken"), len(chest_kinds))
    return record


class MatchLog:
    """The match in progress, plus every finished match that had at least one chest.

    A match with no chests is never saved, so it can't pull the average down.
    """

    def __init__(self, path: Path, now: datetime | None = None):
        self.path = path
        self._opening_times: list[datetime] = []
        self.history: list[dict] = []
        self.session_matches = 0  # finished since the app started
        saved = read_json(path) or {}
        now = now or datetime.now()
        try:
            history = saved.get("history", [])
            self.history = [_clean(m) for m in history if int(m["chests"]) >= 1][-MAX_HISTORY:]
            current = max(0, int(saved.get("current", 0)))
            started = datetime.fromisoformat(str(saved["started"])) if saved.get("started") else None
        except (KeyError, TypeError, ValueError, AttributeError):
            self.history, current, started = [], 0, None
        times = saved.get("opening_times")
        if isinstance(times, list) and len(times) == current:
            try:
                self._opening_times = [datetime.fromisoformat(stamp) for stamp in times]
            except (TypeError, ValueError):
                pass
        if not self._opening_times and current:
            # Older builds only saved the first opening time and the total for the current match.
            self._opening_times = [started or now] * current
        if self.current and (started is None or now - started > STALE_AFTER):
            self.finish(now)  # an old, forgotten match: close it rather than add to it

    @property
    def current(self) -> int:
        return len(self._opening_times)

    @property
    def started(self) -> datetime | None:
        return self._opening_times[0] if self._opening_times else None

    def add(self, amount: int, now: datetime | None = None) -> None:
        """Change this match's count (never below zero)."""
        if amount > 0:
            self._opening_times.extend([now or datetime.now()] * amount)
        elif amount < 0:
            del self._opening_times[max(0, self.current + amount):]
        self.save()

    def finish(self, now: datetime | None = None) -> dict | None:
        """Close the current match. Returns the saved record, or None if it had no chests."""
        record = None
        if self.current >= 1:
            end = now or datetime.now()
            record = {
                "start": (self.started or end).isoformat(timespec="seconds"),
                "end": end.isoformat(timespec="seconds"),
                "chests": self.current,
            }
            self.history = (self.history + [record])[-MAX_HISTORY:]
        self._opening_times.clear()
        if record:
            self.session_matches += 1
        self.save()
        return record

    def replayed_starts(self) -> frozenset[str]:
        return frozenset(m.get("replay_start", m["start"]) for m in self.history if m.get("source") == "replay")

    def apply_replay(self, record: dict | None, replay: replays.ReplayCount) -> tuple[dict, int] | None:
        """Save a finished replay once, and return the updated match and the change to the total."""
        if replay.start_key in self.replayed_starts():
            return None

        updated = replay.as_match()
        for index in range(len(self.history) - 1, -1, -1):
            saved = self.history[index]
            if record is not None:
                if (saved["start"], saved["end"]) != (record["start"], record["end"]):
                    continue
            else:
                try:
                    start, end = (datetime.fromisoformat(saved[key]) for key in ("start", "end"))
                except (ValueError, TypeError):
                    continue
                if not (replay.start <= start <= replay.end and abs(replay.end - end) <= replays.SLACK):
                    continue
            if saved.get("source") == "replay":
                return None
            # Keep the record's original identity, including the timestamp used by Discord match reports.
            updated.update(start=saved["start"], end=saved["end"])
            reconciled = self._take_replay_openings(replay) if record is None else 0
            if replay.chests:
                self.history[index] = updated
            else:
                del self.history[index]
            self.save()
            return updated, replay.chests - saved["chests"] - reconciled

        if record is not None:
            return None  # the history changed while this replay was being read
        # The next match can already be underway when a replay finishes scanning.
        # Reconcile only live openings that belong to the completed recording.
        reconciled = self._take_replay_openings(replay)
        if replay.chests:
            self.history = sorted([*self.history, updated], key=lambda m: m["start"])[-MAX_HISTORY:]
            self.session_matches += 1
        if replay.chests or reconciled:
            self.save()
        return updated, replay.chests - reconciled

    def _take_replay_openings(self, replay: replays.ReplayCount) -> int:
        before = self.current
        self._opening_times = [stamp for stamp in self._opening_times if not replay.start <= stamp <= replay.end]
        return before - self.current

    def find(self, start: str) -> dict | None:
        """A saved match by its start time."""
        return next((m for m in reversed(self.history) if m["start"] == start), None)

    def last_chests(self) -> int | None:
        """The chest count of the most recent finished match."""
        return self.history[-1]["chests"] if self.history else None

    def add_imported(self, batch: str, records: list[dict]) -> int:
        """Add matches brought in from another tracker. Matches already here (same start) are skipped."""
        known = {m["start"] for m in self.history}
        new = []
        for r in records:
            if r["start"] in known or r["chests"] < 1:
                continue
            known.add(r["start"])
            new.append({"start": r["start"], "end": r["end"], "chests": r["chests"], "source": "import",
                        "opened": r["opened"], "broken": r["broken"], "batch": batch, "kinds": r.get("kinds", {})})
        self.history = sorted(self.history + new, key=lambda m: m["start"])[-MAX_HISTORY:]
        self.save()
        return len(new)

    def apply_backfill(self, batch: str, new: list[dict], replaced: list[dict]) -> dict:
        """Add replay-counted matches and swap out the screen-counted ones they cover.

        Returns what is needed to take it back: {"restore": [the records that were replaced]}.
        """
        old_records = [m for item in replaced for m in item["old"]]
        keep = [m for m in self.history if not any(m is o or m == o for o in old_records)]
        added = [dict(r, batch=batch) for r in new] + [dict(item["new"], batch=batch) for item in replaced]
        self.history = sorted(keep + added, key=lambda m: m["start"])[-MAX_HISTORY:]
        self.save()
        return {"restore": old_records}

    def restore(self, records: list[dict]) -> None:
        """Put back matches that a backfill replaced."""
        known = {(m["start"], m["end"]) for m in self.history}
        back = []
        for m in records:
            try:
                clean = _clean(m)
            except (KeyError, TypeError, ValueError):
                continue
            if (clean["start"], clean["end"]) not in known:
                back.append(clean)
        self.history = sorted(self.history + back, key=lambda m: m["start"])[-MAX_HISTORY:]
        self.save()

    def remove_batch(self, batch: str) -> int:
        """Take back an import: removes the matches it added."""
        before = len(self.history)
        self.history = [m for m in self.history if m.get("batch") != batch]
        self.save()
        return before - len(self.history)

    def stats(self) -> MatchStats | None:
        counts = [m["chests"] for m in self.history]
        if not counts:
            return None
        return MatchStats(len(counts), statistics.fmean(counts), statistics.median(counts), max(counts))

    def save(self) -> None:
        _write_json(self.path, {
            "current": self.current,
            "started": self.started.isoformat(timespec="seconds") if self.started else None,
            "opening_times": [stamp.isoformat(timespec="milliseconds") for stamp in self._opening_times],
            "history": self.history,
        })

    def export_csv(self, destination: Path) -> int:
        """Write the history as a spreadsheet file. Returns how many matches were written."""
        with open(destination, "w", newline="", encoding="utf-8-sig") as out:
            writer = csv.writer(out)
            writer.writerow(["match", "start", "end", "chests", "opened", "broken", "counted from"])
            for number, m in enumerate(self.history, 1):
                writer.writerow([
                    number, m["start"], m["end"], m["chests"], m.get("opened", ""), m.get("broken", ""),
                    m.get("source", "screen") if m.get("source") in ("replay", "import") else "screen",
                ])
        return len(self.history)
