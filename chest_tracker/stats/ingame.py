"""Finding Fortnite's full map on screen, and where each chest position falls on it.

The in-game map can be panned and zoomed, so the dots cannot sit at fixed screen positions. Instead the tracker
looks at a screenshot, checks that the map screen is open (its "MAP / QUESTS" tab), and matches the island against
a bundled picture of it to work out where the island currently is. Chest positions are then drawn through that match.
Everything here works on pictures only, so it can be tested without Fortnite.
"""

from __future__ import annotations

import cv2
import numpy as np

from chest_tracker.stats import heatmap
from chest_tracker.system.paths import resource_folder

WORK_HEIGHT = 1200  # screenshots are shrunk or enlarged to this height before anything is compared
CROP_ORIGIN = (280, 90)  # where assets/map_reference.png sits in the 1920 x 1200 picture it was cut from
MIN_MATCHES = 80  # fewer agreeing features than this and the match is not trusted (a zoomed-in view, mostly)
TAB_THRESHOLD = 0.8
MIN_SCALE, MAX_SCALE = 0.5, 4.0

# The reference picture is the 1920 x 1200 map screen at the size the tracker's own island picture is shown at:
# picture pixels -> reference pixels is x * PICTURE_SCALE + PICTURE_SHIFT (measured against real screenshots).
PICTURE_WIDTH = 1470
PICTURE_SCALE = 0.905284
PICTURE_SHIFT = (32.295, 122.708)

# Parts of the map screen that are not map (the title bar, the side panels, the buttons): left out of the matching.
_HUD_BOXES = ((0, 0, 1920, 75), (1520, 0, 1920, 1200), (40, 170, 470, 560), (0, 1100, 1920, 1200))


def world_to_reference(point: tuple[int, int]) -> tuple[float, float]:
    """A replay position (centimetres) as a pixel of the 1920 x 1200 reference screenshot."""
    scale, dx, dy = heatmap.REFERENCE_PLACEMENT
    fx, fy = heatmap.place(point, scale, dx, dy)
    return (PICTURE_SHIFT[0] + fx * PICTURE_WIDTH * PICTURE_SCALE,
            PICTURE_SHIFT[1] + fy * PICTURE_WIDTH * PICTURE_SCALE)


def to_screen(point: tuple[int, int], matrix: np.ndarray, factor: float = 1.0) -> tuple[float, float]:
    """Where a replay position lands on screen. matrix maps reference pixels onto the screenshot (as found by
    MapLocator.locate); factor is the screen's height divided by WORK_HEIGHT."""
    rx, ry = world_to_reference(point)
    x = matrix[0][0] * rx + matrix[0][1] * ry + matrix[0][2]
    y = matrix[1][0] * rx + matrix[1][1] * ry + matrix[1][2]
    return x * factor, y * factor


def _to_work_size(image: np.ndarray) -> tuple[np.ndarray, float]:
    """A grey picture at WORK_HEIGHT, and the factor that turns its pixels back into the original's."""
    grey = image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGRA2GRAY if image.shape[2] == 4 else cv2.COLOR_BGR2GRAY)
    factor = grey.shape[0] / WORK_HEIGHT
    if abs(factor - 1.0) > 0.001:
        grey = cv2.resize(grey, (round(grey.shape[1] / factor), WORK_HEIGHT), interpolation=cv2.INTER_AREA)
    return grey, factor


def _mask(shape: tuple[int, int]) -> np.ndarray:
    mask = np.full(shape, 255, np.uint8)
    height, width = shape
    for left, top, right, bottom in _HUD_BOXES:
        mask[top:bottom, left:min(right, width)] = 0
    return mask


class MapLocator:
    """Looks at screenshots and says whether the map is open and where the island is on it."""

    def __init__(self, reference: np.ndarray | None = None, tab: np.ndarray | None = None):
        folder = resource_folder() / "assets"
        self.reference = reference if reference is not None else cv2.imread(str(folder / "map_reference.png"), cv2.IMREAD_GRAYSCALE)
        self.tab = tab if tab is not None else cv2.imread(str(folder / "map_tab.png"), cv2.IMREAD_GRAYSCALE)
        self._sift = None
        self._features = None

    @property
    def ready(self) -> bool:
        return self.reference is not None and self.tab is not None and hasattr(cv2, "SIFT_create")

    def map_open(self, image: np.ndarray) -> bool:
        """True when the picture shows Fortnite's map screen: the "MAP / QUESTS" tab is in the top left corner."""
        if self.tab is None:
            return False
        grey, _ = _to_work_size(image)
        corner = grey[:140, :540]
        if corner.shape[0] < self.tab.shape[0] or corner.shape[1] < self.tab.shape[1]:
            return False
        return float(cv2.matchTemplate(corner, self.tab, cv2.TM_CCOEFF_NORMED).max()) >= TAB_THRESHOLD

    def _reference_features(self):
        if self._features is None:
            self._sift = cv2.SIFT_create(3000)
            full = np.zeros((WORK_HEIGHT, 1920), np.uint8)
            left, top = CROP_ORIGIN
            full[top:top + self.reference.shape[0], left:left + self.reference.shape[1]] = self.reference
            keypoints, descriptors = self._sift.detectAndCompute(full, _mask(full.shape))
            self._features = (keypoints, descriptors)
        return self._features

    def locate(self, image: np.ndarray) -> tuple[np.ndarray, float] | None:
        """(matrix, factor) for to_screen, or None when the map is not open or the island can't be found
        (the map is zoomed in too far, or something is covering it)."""
        if not self.ready or not self.map_open(image):
            return None
        grey, factor = _to_work_size(image)
        ref_points, ref_descriptors = self._reference_features()
        if ref_descriptors is None:
            return None
        points, descriptors = self._sift.detectAndCompute(grey, _mask(grey.shape))
        if descriptors is None or len(points) < 4:
            return None
        pairs = cv2.BFMatcher().knnMatch(ref_descriptors, descriptors, k=2)
        good = [pair[0] for pair in pairs if len(pair) == 2 and pair[0].distance < 0.75 * pair[1].distance]
        if len(good) < MIN_MATCHES:
            return None
        source = np.float32([ref_points[m.queryIdx].pt for m in good])
        target = np.float32([points[m.trainIdx].pt for m in good])
        matrix, inliers = cv2.estimateAffinePartial2D(source, target, method=cv2.RANSAC, ransacReprojThreshold=5)
        if matrix is None or int(inliers.sum()) < MIN_MATCHES:
            return None
        scale = float(np.hypot(matrix[0][0], matrix[1][0]))
        if not MIN_SCALE <= scale <= MAX_SCALE:
            return None
        return matrix, factor
