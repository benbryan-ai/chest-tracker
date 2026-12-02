import cv2
import numpy as np

from chest_tracker.gui.overlay import MapOverlay
from chest_tracker.stats import heatmap, ingame
from test_ui import app, window  # noqa: F401


def fake_screen(shift=(0, 0), height=1200):
    """The bundled island and map tab laid out like the 1920 x 1200 map screen, then moved and resized."""
    locator = ingame.MapLocator()
    canvas = np.full((1200, 1920), 30, np.uint8)
    left, top = ingame.CROP_ORIGIN
    reference = locator.reference
    canvas[top + shift[1]:top + shift[1] + reference.shape[0], left + shift[0]:left + shift[0] + reference.shape[1]] = reference
    canvas[:70, :270] = locator.tab
    if height != 1200:
        canvas = cv2.resize(canvas, (round(1920 * height / 1200), height), interpolation=cv2.INTER_AREA)
    return locator, canvas


def test_the_map_screen_is_recognised_and_other_screens_are_not():
    locator, screen = fake_screen()
    assert locator.map_open(screen)
    assert not locator.map_open(np.full((1200, 1920), 30, np.uint8))
    assert locator.locate(np.full((1200, 1920), 30, np.uint8)) is None


def test_island_is_found_where_it_sits():
    locator, screen = fake_screen()
    matrix, factor = locator.locate(screen)
    assert factor == 1.0
    assert abs(matrix[0][0] - 1) < 0.01 and abs(matrix[0][2]) < 2 and abs(matrix[1][2]) < 2


def test_panned_and_larger_screens_still_line_up():
    locator, screen = fake_screen(shift=(40, -25))
    matrix, factor = locator.locate(screen)
    assert abs(matrix[0][2] - 40) < 2 and abs(matrix[1][2] + 25) < 2
    locator, big = fake_screen(height=1600)
    matrix, factor = locator.locate(big)
    assert abs(factor - 1600 / 1200) < 0.001
    got = ingame.to_screen((0, 0), matrix, factor)
    base = ingame.world_to_reference((0, 0))
    assert abs(got[0] - base[0] * factor) < 3 and abs(got[1] - base[1] * factor) < 3


def test_reference_positions_fall_on_the_island():
    # the middle of the island is about where the replay's (0, 0) sits, and the position is inside the screen
    x, y = ingame.world_to_reference((0, 0))
    assert 300 < x < 1100 and 100 < y < 1000
    assert ingame.world_to_reference((80_000, 0))[0] > x  # east is to the right


def test_overlay_draws_and_window_builds_dots(window):
    layer = MapOverlay()
    layer.resize(400, 300)
    layer.set_dots([(10.0, 10.0, "#D4AF37"), (200.0, 150.0, "#00FF00")], 5.0)
    layer.set_notice("hello")
    assert not layer.grab().isNull()
    window.matches.history = [{"start": "2026-11-15T02:32:11", "chest_spots": [[10_000, 20_000], None], "chest_kinds": ["Chest", "Chest"], "chest_broken": [0, 0]}]
    dots = window.map_dots()
    assert len(dots) == 1 and dots[0][:2] == (10_000, 20_000)
    window.settings.set(map_colour="type")
    assert window.map_dots()[0][2] == heatmap.kind_colour("Chest")


def test_overlay_off_by_default_and_stays_hidden(window):
    assert window.settings["map_overlay"] is False and window.settings["map_overlay_key"] == "F7"
    window._sync_map()
    assert not window.map_layer.isVisible()
    window._map_on = True
    window._on_map_found((None, window.screen()))
    assert not window.map_layer.isVisible()


def test_a_found_map_shows_the_dots(window, monkeypatch):
    monkeypatch.setattr(MapOverlay, "set_click_through", lambda self, enabled: None)
    window.matches.history = [{"start": "2026-11-15T02:32:11", "chest_spots": [[0, 0]]}]
    window.settings.set(map_overlay=True)
    window._map_on = True
    window._on_map_found(((np.array([[1.0, 0, 0], [0, 1.0, 0]]), 1.0), window.screen()))
    assert window.map_layer.isVisible() and len(window.map_layer.dots) == 1
    window._map_on = False
    window.set_map_overlay(False)
    assert not window.map_layer.isVisible()
