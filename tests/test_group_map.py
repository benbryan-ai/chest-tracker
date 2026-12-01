from datetime import datetime

from chest_tracker.counting import replays
from chest_tracker.data.matches import MatchLog
from chest_tracker.group import protocol
from chest_tracker.group.bot import ingest
from chest_tracker.group.store import Store
from test_ui import app, window  # noqa: F401


class FakeAuthor:
    name = "Ben"


class FakeMessage:
    def __init__(self, content, webhook=True, when=1_794_000_000):
        self.content = content
        self.webhook_id = 1 if webhook else None
        self.author = FakeAuthor()
        self.id = 5
        self.created_at = datetime.fromtimestamp(when)


def test_spots_lines_round_trip():
    spots = [[100_000, -50_000], None, [-2_500, 1_250]] + [[i * 500, -i * 500] for i in range(130)]
    lines = protocol.format_spots(1_794_000_000, spots)
    assert len(lines) == 2 and all(len(line) < 1900 for line in lines)
    got = []
    for line in lines:
        start, offset, points = protocol.parse_spots(line)
        assert start == 1_794_000_000 and offset == len(got)
        got += points
    assert got[0] == (100_000, -50_000) and got[1] == (-2_500, 1_500) or got[1] == (-2_500, 1_000)
    assert len(got) == 132  # the missing position is skipped


def test_spots_lines_reject_garbage():
    assert protocol.parse_spots("hello") is None
    assert protocol.parse_spots("\U0001F4CD <t:1794000000:f> · #0 · 99999,5") is None
    assert protocol.parse_spots("\U0001F4CD <t:1794000000:f> · #590 · " + " ".join(["1,1"] * 20)) is None
    assert protocol.parse_spots("\U0001F4CD <t:1794000000:f> · #0 · 1,1 <@everyone>") is None
    assert protocol.format_spots(1_794_000_000, [None]) == []


def test_bot_stores_group_spots(tmp_path):
    store = Store(tmp_path / "chests.db")
    line = protocol.format_spots(1_794_000_000, [[1000, 2000], [3000, 4000]])[0]
    assert ingest(store, FakeMessage(line))
    assert not ingest(store, FakeMessage(line, webhook=False))  # only webhook posts count
    rows = store.spot_points()
    assert [(r[0], r[2], r[3]) for r in rows] == [("Ben", 1000, 2000), ("Ben", 3000, 4000)]
    # a newer first chunk for the same match replaces the old positions
    ingest(store, FakeMessage(protocol.format_spots(1_794_000_000, [[500, 500]])[0]))
    assert [(r[2], r[3]) for r in store.spot_points()] == [(500, 500)]
    assert store.spot_points(since=1_794_000_001) == []
    future = protocol.format_spots(1_900_000_000, [[500, 500]])[0]
    assert not ingest(store, FakeMessage(future))


def test_per_chest_details_are_kept(tmp_path):
    entry = {"Status": "ok", "File": "a.replay", "StartUtc": "2026-11-14T21:40:00Z", "DurationSeconds": 600, "Chests": 3,
             "Opened": 2, "Broken": 1, "ChestTimes": [1794700000, 1794700010, 1794700020],
             "ChestKinds": ["Chest", "Rare chest", "Chest"], "ChestBroken": [0, 1, 0]}
    found = replays.parse_scan(entry)
    assert found.chest_kinds == ["Chest", "Rare chest", "Chest"] and found.chest_broken == [0, 1, 0]
    record = found.as_match()
    log = MatchLog(tmp_path / "matches.json")
    log.history.append(record)
    log.save()
    saved = MatchLog(tmp_path / "matches.json").history[0]
    assert saved["chest_kinds"] == ["Chest", "Rare chest", "Chest"] and saved["chest_broken"] == [0, 1, 0]
    # an entry without the new fields still parses
    plain = dict(entry)
    del plain["ChestKinds"], plain["ChestBroken"]
    assert replays.parse_scan(plain).chest_kinds == []
    assert replays.clean_chest_broken([1], 3) == [1, 0, 0]
