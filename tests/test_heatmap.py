from datetime import datetime

from chest_tracker.stats import heatmap
from test_ui import app, window  # noqa: F401


def test_spots_periods():
    history = [
        {"start": "2026-10-01T10:00:00", "chest_spots": [[1, 2], None, [3, 4]]},
        {"start": "2026-11-18T10:00:00", "chest_spots": [[5, 6]]},
        {"start": "2026-11-19T10:00:00"},
    ]
    now = datetime(2026, 11, 19, 12)
    assert len(heatmap.spots(history, "all", now)) == 3
    assert heatmap.spots(history, "last", now) == [(5, 6)]


def test_orient_and_frame():
    assert heatmap.orient((10, 20), 0, False) == (10, 20)
    assert heatmap.orient((10, 20), 1, False) == (-20, 10)
    assert heatmap.orient((10, 20), 0, True) == (-10, 20)
    assert heatmap.orient((10, 20), 4, False) == (10, 20)
    left, top, size = heatmap.frame([(0, 0), (400000, 100000)])
    assert size >= 480000 and size % 50000 == 0
    assert left <= 0 and left + size >= 400000
    assert heatmap.frame([])[2] == heatmap.MIN_SPAN
    assert heatmap.km(50000) == "0.5 km"


def test_map_page_renders(window):
    window.matches.history.append({"start": "2026-11-18T10:00:00", "end": "2026-11-18T10:20:00",
                                   "chests": 2, "chest_spots": [[100000, 50000], [120000, 70000]]})
    page = window.map_page
    page.refresh()
    assert "2 chests" in page.count.text()
    page.rotate()
    assert window.settings["map_rotation"] == 1
    page.grab()


def test_placement_helpers():
    scale, dx, dy = heatmap.fit_to_picture([(0, 0), (200000, 100000)], 0.7)
    u, v = heatmap.place((100000, 50000), scale, dx, dy)
    assert abs(u - 0.5) < 1e-9 and abs(v - 0.35) < 1e-9  # the dots' centre sits in the middle of the picture
    new_scale, ndx, ndy = heatmap.zoom_about(scale, dx, dy, (0.3, 0.2), 2.0)
    assert new_scale == scale * 2
    before = heatmap.place((50000, 20000), scale, dx, dy)
    after = heatmap.place((50000, 20000), new_scale, ndx, ndy)
    assert (after[0] - 0.3) == (before[0] - 0.3) * 2 or abs((after[0] - 0.3) - (before[0] - 0.3) * 2) < 1e-9
    assert heatmap.zoom_about(heatmap.MAX_SCALE, 0, 0, (0, 0), 5)[0] == heatmap.MAX_SCALE


def test_map_picture_is_copied_and_remembered(window, tmp_path):
    from pathlib import Path

    from PySide6.QtGui import QImage

    image = QImage(300, 200, QImage.Format.Format_RGB32)
    image.fill(0x336699)
    source = tmp_path / "somewhere" / "island.png"
    source.parent.mkdir()
    assert image.save(str(source))
    window.matches.history.append({"start": "2026-11-18T10:00:00", "end": "2026-11-18T10:20:00",
                                   "chests": 2, "chest_spots": [[0, 0], [100000, 50000]]})
    page = window.map_page
    page.refresh()
    assert page.set_picture_file(source)
    saved = Path(window.settings["map_image"])
    assert saved.is_file() and saved.parent == window.settings.path.parent
    assert page.view.picture is not None
    assert page.reset.isEnabled()
    page.view.set_placement(0.3, 0.4, 0.2)
    page.view.placed.emit(0.3, 0.4, 0.2)
    assert window.settings["map_scale"] == 0.3
    page.grab()


def test_reference_picture_gets_the_known_placement():
    assert heatmap.fit_to_picture([(1, 2)], 992 / 1470) == heatmap.REFERENCE_PLACEMENT
    assert heatmap.fit_to_picture([(1, 2)], 0.5) != heatmap.REFERENCE_PLACEMENT
    # the ring of searches at the north-east of the island lands in the picture's top right
    u, v = heatmap.place((90000, -60000), *heatmap.REFERENCE_PLACEMENT)
    assert 0.65 < u < 0.75 and 0.08 < v < 0.12


def test_finer_steps_and_width():
    assert 1.01 < heatmap.wheel_factor(120) < 1.03
    assert heatmap.wheel_factor(120, fine=True) < heatmap.wheel_factor(120)
    assert heatmap.wheel_factor(-120) < 1
    assert abs(heatmap.wheel_factor(120) * heatmap.wheel_factor(-120) - 1) < 1e-12
    assert abs(heatmap.width_km(heatmap.scale_for_width(1.7)) - 1.7) < 1e-9
    assert heatmap.scale_for_width(0) == heatmap.DEFAULT_SCALE


def test_map_page_fine_controls(window, tmp_path):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QKeyEvent
    from PySide6.QtCore import QEvent

    image = QImage(300, 200, QImage.Format.Format_RGB32)
    image.fill(0x336699)
    source = tmp_path / "island.png"
    assert image.save(str(source))
    page = window.map_page
    page.refresh()
    assert not page.larger.isEnabled()
    assert page.set_picture_file(source)
    assert page.larger.isEnabled()
    view = page.view
    before = view.scale
    page.larger.click()
    assert abs(view.scale / before - heatmap.BUTTON_STEP) < 1e-9
    assert window.settings["map_scale"] == view.scale
    page.width_box.setValue(2.0)
    assert abs(view.scale - 0.5) < 1e-6
    dx = view.dx
    view.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Right, Qt.KeyboardModifier.NoModifier))
    assert view.dx > dx
    assert window.settings["map_dx"] == view.dx
    # a saved default comes back with Reset position
    page.save_default.click()
    saved = list(window.settings["map_default"])
    view.set_placement(0.9, 0.1, 0.1)
    page.reset_placement()
    assert [round(n, 6) for n in (view.scale, view.dx, view.dy)] == [round(n, 6) for n in saved]
    page.grab()


def test_single_match_and_areas():
    history = [
        {"start": "2026-11-17T09:05:00", "chest_spots": [[1, 2]]},
        {"start": "2026-11-18T22:30:00", "chest_spots": [[5, 6], None, [7, 8]]},
        {"start": "2026-11-19T10:00:00"},
    ]
    options = heatmap.choices(history)
    assert [s for s, _ in options] == ["2026-11-18T22:30:00", "2026-11-17T09:05:00"]
    assert "Nov 18, 10:30 PM - 2 chests" == options[0][1]
    assert heatmap.spots(history, "match", datetime(2026, 11, 20), "", "2026-11-17T09:05:00") == [(1, 2)]
    assert heatmap.spots(history, "match", datetime(2026, 11, 20), "", "nope") == []


def test_top_areas_name_the_nearest_town():
    x, y = heatmap._pixel_to_world(655, 705)  # Loguetown
    near = [(int(x) + 1000, int(y) - 2000)] * 3
    far_x, far_y = heatmap._pixel_to_world(1300, 950)  # open sea, far from every town
    areas = heatmap.top_areas(near + [(int(far_x), int(far_y))])
    assert areas[0] == ("Near Loguetown", 3)
    assert areas[1] == ("Elsewhere", 1)
    assert heatmap.top_areas([]) == []


def test_map_page_single_match_picker(window):
    window.matches.history[:] = [{"start": "2026-11-18T22:30:00", "end": "2026-11-18T22:50:00",
                                  "chests": 1, "chest_spots": [[100000, 50000]]}]
    page = window.map_page
    page.period.setCurrentIndex(page.period.findData("match"))
    page.refresh()
    assert page.match_box.count() == 1 and not page.match_box.isHidden()
    assert "1 chests" in page.count.text()
    assert page.areas.text().startswith("Most searched:")
    page.period.setCurrentIndex(page.period.findData("all"))
    page.refresh()
    assert page.match_box.isHidden()


def test_details_and_legend():
    history = [
        {"start": "2026-11-18T10:00:00", "chest_spots": [[1, 2], [3, 4], None, [5, 6]],
         "chest_kinds": ["Chest", "Rare chest", "Chest", "Buried chest"], "chest_broken": [0, 1, 0, 0]},
        {"start": "2026-11-19T10:00:00", "chest_spots": [[7, 8]]},  # an older record with no types
    ]
    items = heatmap.details(history, "all", datetime(2026, 11, 20))
    assert items == [(1, 2, "Chest", False), (3, 4, "Rare chest", True), (5, 6, "Buried chest", False),
                     (7, 8, None, None)]
    assert heatmap.spots(history, "all", datetime(2026, 11, 20)) == [(1, 2), (3, 4), (5, 6), (7, 8)]
    names = [n for n, _ in heatmap.legend("type", [i[2] for i in items])]
    assert names == ["Chest", "Rare chest", "Buried chest", "Not recorded"]
    assert heatmap.legend("broken", []) == [("Opened", heatmap.OPENED_COLOUR), ("Broken", heatmap.BROKEN_COLOUR)]
    assert heatmap.legend("heat", ["Chest"]) == []
    assert heatmap.kind_colour("Mystery chest") == heatmap.OTHER_KIND_COLOUR


def test_group_spots_by_period():
    rows = [("Ana", 1_794_000_000, 1, 2), ("ana", 1_794_000_000, 3, 4), ("Ben", 1_000_000_000, 5, 6)]
    points, players = heatmap.group_spots(rows, "all", datetime(2026, 11, 20))
    assert len(points) == 3 and players == 2
    points, players = heatmap.group_spots(rows, "week", datetime.fromtimestamp(1_794_000_000 + 86400))
    assert points == [(1, 2), (3, 4)] and players == 1


def test_map_page_colours_group_and_sharing(window):
    window.matches.history[:] = [{
        "start": "2026-11-18T22:30:00", "end": "2026-11-18T22:50:00", "chests": 2,
        "chest_spots": [[100000, 50000], [120000, 70000]], "chest_kinds": ["Chest", "Rare chest"],
        "chest_broken": [0, 1]}]
    page = window.map_page
    page.colour.setCurrentIndex(page.colour.findData("type"))
    page.set_colour()
    assert window.settings["map_colour"] == "type"
    assert page.view.mode == "type" and [n for n, _ in page.view.key] == ["Chest", "Rare chest"]
    page.grab()
    page.colour.setCurrentIndex(page.colour.findData("broken"))
    page.set_colour()
    assert page.view.tags == [("Chest", False), ("Rare chest", True)]
    page.grab()
    # the group source shows what the bot saved
    page.set_group([("Ana", 1_794_000_000, 10000, 20000), ("Ben", 1_794_000_100, 30000, 40000)])
    page.source.setCurrentIndex(page.source.findData("group"))
    page.refresh()
    assert page.count.text() == "2 chests from 2 players" and not page.colour.isEnabled()
    page.grab()
    page.source.setCurrentIndex(page.source.findData("mine"))
    page.refresh()
    assert page.colour.isEnabled()
    # sharing sends lines only when on, with a webhook and name
    sent = []
    window.stats_poster.add_text = sent.append
    window.settings.set(webhook_url="https://discord.com/api/webhooks/1/abc", player_name="Ben", share_map=False)
    window._share_spots(window.matches.history[0])
    assert sent == []
    window.settings.set(share_map=True)
    window._share_spots(window.matches.history[0])
    assert len(sent) == 1 and sent[0].startswith("\U0001F4CD")
    sent.clear()
    assert window.share_map_history() in (0, 1)
