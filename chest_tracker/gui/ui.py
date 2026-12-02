"""The Chest Tracker window."""

import ctypes
import logging
import shutil
import sqlite3
import threading
import time
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import (
    QAction, QColor, QFont, QDesktopServices, QGuiApplication, QIcon, QImage, QKeyEvent, QMouseEvent, QPainter, QPen, QPixmap, QRadialGradient,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox, QPushButton, QScrollArea,
    QSizePolicy, QSlider, QSpinBox, QStackedWidget, QSystemTrayIcon, QVBoxLayout, QWidget,
)

from chest_tracker.group.bot import BotRunner
from chest_tracker.counting.boxfilter import load_bundled
from chest_tracker.counting.chime import DEFAULT_VOLUME, MAX_VOLUME, MIN_VOLUME, Chime, clamp_volume
from chest_tracker.counting.detection import CANCELLED, PENDING, PromptMatcher
from chest_tracker.stats.fortnite_stats import FortniteStatsError, fetch_stats
from chest_tracker.counting.gamepad import is_pad_name, pad_label, shared_gamepad
from chest_tracker.data.matches import MatchLog
from chest_tracker.gui.overlay import MAX_OPACITY, MAX_SCALE, MIN_OPACITY, MIN_SCALE, ChestOverlay, MapOverlay, clamp
from chest_tracker.group.protocol import MAX_NAME_LENGTH, format_treasure, name_problem, normalize_party, party_problem, is_webhook_url
from chest_tracker.counting.recap import RecapDetector
from chest_tracker.counting import backfill
from chest_tracker.data import importer
from chest_tracker.counting import replays
from chest_tracker.data import backup
from chest_tracker.data import content
from chest_tracker.data import notices
from chest_tracker.stats import report
from chest_tracker.system import startup
from chest_tracker.data import treasures
from chest_tracker.stats import boards
from chest_tracker.stats import goals
from chest_tracker.stats import heatmap
from chest_tracker.stats import ingame
from chest_tracker.stats import sharecard
from chest_tracker.gui import sharecard_render
from chest_tracker.group import protocol
from chest_tracker.data import timefmt
from chest_tracker.system import updater
from chest_tracker.data.adjustments import Adjustments
from chest_tracker.data.marks import TreasureMarks
from chest_tracker.system.version import VERSION
from chest_tracker.data.settings import Settings, Stats
from chest_tracker.group.store import Store
from chest_tracker.counting.watcher import (
    VK_F8, VK_F9, VK_F10, KeyEdge, MatchPoster, Sender, StatsPoster, post_image, WatchEngine, capture_focused_screen, check_webhook, fortnite_focused,
    foreground_window_bounds, interact_check, selection_too_big, key_code
)
from chest_tracker.gui.widgets import (
    ASH, BONE, DUSK, EMBER, GOLD, GOLD_DEEP, GOLD_LIGHT, LINE, MINT, NIGHT, RAISED,
    ChestStage, GoalBar, LeaderRow, MatchMeter, StepBadge,
)

log = logging.getLogger("chest-tracker")

STYLE = f"""
* {{ font-family: "Segoe UI Variable Text", "Segoe UI"; font-size: 14px; color: {BONE}; }}
QMainWindow, QDialog, #page, QScrollArea, #scrollBody {{ background: {NIGHT}; }}
QScrollArea {{ border: none; }}
#topbar {{ background: {NIGHT}; border-bottom: 1px solid {LINE}; }}
#updateBanner {{ background: {DUSK}; border-bottom: 1px solid {GOLD_DEEP}; }}
#brand {{ font-family: "Bahnschrift SemiBold Condensed"; font-size: 23px; }}
#tab {{ background: transparent; border: none; border-bottom: 3px solid transparent; border-radius: 0;
        padding: 16px 8px 13px 8px; color: {ASH}; font-size: 15px; font-weight: 500; }}
#tab:hover {{ color: {BONE}; }}
#tab:checked {{ color: {GOLD}; border-bottom-color: {GOLD}; }}
#tab:focus {{ color: {BONE}; background: {DUSK}; }}
#heading {{ font-family: "Bahnschrift SemiBold Condensed"; font-size: 36px; }}
#subheading {{ font-family: "Bahnschrift SemiBold Condensed"; font-size: 21px; color: {BONE}; }}
#muted {{ color: {ASH}; }}
#small {{ color: {ASH}; font-size: 12px; }}
#statCard, #activityCard {{ background: {DUSK}; border: 1px solid {LINE}; border-radius: 12px; }}
#liveCard {{ background: #19283A; border: 1px solid #36546B; border-radius: 12px; }}
#replayPanel {{ background: #122D31; border: 1px solid #26494D; border-radius: 14px; }}
#replayDetail {{ color: #B8D1D4; font-size: 13px; }}
#replayTitle {{ font-size: 17px; font-weight: 700; }}
#brokenTile {{ background: #33291D; border: 1px solid #665033; border-radius: 9px; }}
#cardTitle {{ color: {ASH}; font-size: 12px; font-weight: 700; letter-spacing: 1px; }}
#bigNumber {{ font-family: "Bahnschrift SemiBold Condensed"; font-size: 30px; color: {GOLD}; }}
#sessionCount {{ font-family: "Bahnschrift SemiBold Condensed"; font-size: 34px; color: {BONE}; }}
#liveCount {{ font-family: "Bahnschrift SemiBold Condensed"; font-size: 34px; color: #B7E1FA; }}
#breakCount {{ font-family: "Bahnschrift SemiBold Condensed"; font-size: 31px; color: {GOLD_LIGHT}; }}
#matchDetailCount {{ font-family: "Bahnschrift SemiBold Condensed"; font-size: 28px; color: {BONE}; }}
#activityList {{ background: transparent; border: none; outline: none; }}
#activityList::item {{ padding: 8px 0; border-bottom: 1px solid {LINE}; }}
#activityList::item:selected {{ background: transparent; }}
#pill {{ border: 1px solid {LINE}; border-radius: 14px; min-height: 18px; padding: 4px 12px; font-size: 13px; }}
QLineEdit {{ background: {NIGHT}; border: 1px solid {LINE}; border-radius: 5px; padding: 9px 11px;
             selection-background-color: {GOLD}; selection-color: {NIGHT}; }}
QLineEdit:hover {{ border-color: {ASH}; }}
QLineEdit:focus {{ border: 1px solid {GOLD}; }}
QComboBox {{ background: {NIGHT}; border: 1px solid {LINE}; border-radius: 5px; padding: 8px 10px; min-height: 20px; }}
QComboBox:hover {{ border-color: {ASH}; }}
QSpinBox, QDoubleSpinBox {{ background: {NIGHT}; border: 1px solid {LINE}; border-radius: 5px; padding: 8px 10px; min-width: 70px;
           selection-background-color: {GOLD}; selection-color: {NIGHT}; }}
QSpinBox:hover, QDoubleSpinBox:hover {{ border-color: {ASH}; }}
QSpinBox:focus, QDoubleSpinBox:focus {{ border: 1px solid {GOLD}; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 0; border: none; }}
QComboBox:focus {{ border: 1px solid {GOLD}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox QAbstractItemView {{ background: {DUSK}; border: 1px solid {LINE}; selection-background-color: #2E2916; }}
QPushButton {{ background: {DUSK}; border: 1px solid {LINE}; border-radius: 5px; padding: 9px 15px; font-weight: 500; }}
QPushButton:hover {{ background: {RAISED}; border-color: {ASH}; }}
QPushButton:pressed {{ background: {NIGHT}; }}
QPushButton:focus {{ border: 1px solid {GOLD}; }}
QPushButton:disabled {{ color: #6C6B67; background: {NIGHT}; border-color: {DUSK}; }}
#primary {{ background: {GOLD}; color: {NIGHT}; border: 1px solid {GOLD}; font-weight: 600; }}
#primary:hover {{ background: {GOLD_LIGHT}; border-color: {GOLD_LIGHT}; }}
#primary:pressed {{ background: {GOLD_DEEP}; border-color: {GOLD_DEEP}; color: {BONE}; }}
#primary:focus {{ border: 2px solid {BONE}; }}
#primary:disabled {{ background: #2A2A2D; color: {ASH}; border-color: #2A2A2D; }}
#capture {{ text-align: left; padding: 12px 15px; font-family: "Bahnschrift SemiBold Condensed"; font-size: 19px; }}
#capture[listening="true"] {{ border: 1px solid {GOLD}; color: {GOLD}; background: {NIGHT}; }}
#step {{ background: transparent; }}
#stepHeader {{ background: transparent; border: none; border-radius: 5px; text-align: left; padding: 8px 10px;
               font-family: "Bahnschrift SemiBold Condensed"; font-size: 21px; }}
#stepHeader:hover {{ background: {DUSK}; }}
#stepHeader:focus {{ background: {DUSK}; color: {GOLD}; }}
#disclosure {{ background: transparent; border: none; text-align: left; padding: 6px 0; color: {ASH}; }}
#disclosure:hover {{ color: {BONE}; }}
#disclosure:focus {{ color: {GOLD}; }}
#promptThumb {{ background: {NIGHT}; border: 1px solid {LINE}; border-radius: 5px; padding: 8px; }}
QListWidget {{ background: transparent; border: none; outline: none; }}
QListWidget::item {{ padding: 6px 0; border: none; }}
QListWidget::item:selected {{ background: transparent; }}
QCheckBox {{ spacing: 9px; }}
QCheckBox::indicator {{ width: 17px; height: 17px; border: 1px solid {ASH}; border-radius: 4px; background: {NIGHT}; }}
QCheckBox::indicator:checked {{ background: {GOLD}; border-color: {GOLD}; }}
QCheckBox:focus {{ color: {GOLD}; }}
QSlider::groove:horizontal {{ height: 4px; border-radius: 2px; background: {LINE}; }}
QSlider::sub-page:horizontal {{ border-radius: 2px; background: {GOLD}; }}
QSlider::handle:horizontal {{ width: 14px; height: 14px; margin: -6px 0; border-radius: 7px; background: {BONE}; border: 1px solid {GOLD_DEEP}; }}
QSlider::handle:horizontal:hover {{ background: {GOLD_LIGHT}; }}
QSlider:focus::handle:horizontal {{ border-color: {GOLD}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {LINE}; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QMenu {{ background: {DUSK}; border: 1px solid {LINE}; padding: 4px; }}
QMenu::item {{ padding: 7px 24px; border-radius: 4px; }}
QMenu::item:selected {{ background: {RAISED}; }}
QToolTip {{ background: {DUSK}; color: {BONE}; border: 1px solid {LINE}; padding: 4px; }}
"""

STATES = {
    "off": (ASH, "Paused"),
    "setup": (GOLD, "Setup isn't finished"),
    "waiting": (ASH, "Waiting for Fortnite"),
    "watching": (MINT, "Watching for chests"),
    "replay": (MINT, "Replay tracking"),
    "black": (EMBER, "Can't see the game"),
}

KEY_LABELS = {
    "BACKSPACE": "Backspace",
    "WHEELUP": "Scroll wheel up", "WHEELDOWN": "Scroll wheel down", "MOUSE1": "Left mouse",
    "MOUSE2": "Right mouse", "MOUSE3": "Middle mouse", "MOUSE4": "Mouse back", "MOUSE5": "Mouse forward",
}

MOUSE_NAMES = {
    Qt.MouseButton.LeftButton: "MOUSE1", Qt.MouseButton.RightButton: "MOUSE2",
    Qt.MouseButton.MiddleButton: "MOUSE3", Qt.MouseButton.BackButton: "MOUSE4",
    Qt.MouseButton.ForwardButton: "MOUSE5",
}


def key_label(name: str) -> str:
    if is_pad_name(name):
        return pad_label(name)
    return KEY_LABELS.get(name.upper(), name.upper())


def qt_key_name(key: int) -> str | None:
    """The settings name for a pressed Qt key, or None if it can't be used."""
    if Qt.Key.Key_A <= key <= Qt.Key.Key_Z or Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
        return chr(key)
    if Qt.Key.Key_F1 <= key <= Qt.Key.Key_F12:
        number = key - Qt.Key.Key_F1 + 1
        return None if number == 8 else f"F{number}"  # F8 is used to capture the prompt
    return {
        Qt.Key.Key_Backspace: "BACKSPACE",
        Qt.Key.Key_Space: "SPACE", Qt.Key.Key_Shift: "SHIFT", Qt.Key.Key_Control: "CTRL",
        Qt.Key.Key_Alt: "ALT", Qt.Key.Key_Tab: "TAB",
    }.get(key)


def label(text: str, name: str = "", wrap: bool = False) -> QLabel:
    widget = QLabel(text)
    if name:
        widget.setObjectName(name)
    widget.setWordWrap(wrap)
    return widget


def dark_title_bar(window: QWidget) -> None:
    """Colors the Windows title bar to match the app. Older Windows just ignores this."""
    handle = int(window.winId())
    dwm = ctypes.windll.dwmapi
    enabled = ctypes.c_int(1)
    dwm.DwmSetWindowAttribute(handle, 20, ctypes.byref(enabled), ctypes.sizeof(enabled))
    color = QColor(NIGHT)
    caption = ctypes.c_int(color.red() | color.green() << 8 | color.blue() << 16)
    dwm.DwmSetWindowAttribute(handle, 35, ctypes.byref(caption), ctypes.sizeof(caption))


def scroll_page(margins: tuple[int, int, int, int] = (40, 30, 40, 34)) -> tuple[QScrollArea, QVBoxLayout]:
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    body = QWidget()
    body.setObjectName("scrollBody")
    scroll.setWidget(body)
    layout = QVBoxLayout(body)
    layout.setContentsMargins(*margins)
    layout.setSpacing(14)
    return scroll, layout


class Pill(QLabel):
    def __init__(self):
        super().__init__()
        self.setObjectName("pill")
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

    def show_state(self, color: str, text: str) -> None:
        self.setText(f'<span style="color:{color}">●</span>&nbsp; {text}')
        self.setAccessibleName(text)


class KeyCapture(QPushButton):
    """Click it to choose the key or input used for an action."""

    captured = Signal(str)

    def __init__(self, keyboard_only: bool = False, action_label: str = "interact key"):
        super().__init__()
        self.setObjectName("capture")
        self.current = "E"
        self.listening = False
        self.keyboard_only = keyboard_only
        self.action_label = action_label
        self.pad_timer = QTimer(self)
        self.pad_timer.setInterval(30)
        self.pad_timer.timeout.connect(self._check_pad)
        self.clicked.connect(self._listen)
        self._refresh()

    def set_key(self, name: str) -> None:
        self.current = name
        self._refresh()

    def _refresh(self) -> None:
        controller = "" if self.keyboard_only else " or controller button"
        prompt = f"Press your {self.action_label}{controller} (Esc cancels)"
        self.setText(prompt if self.listening else key_label(self.current))
        self.setProperty("listening", self.listening)
        self.style().unpolish(self)
        self.style().polish(self)

    def _listen(self) -> None:
        self.listening = True
        self.grabKeyboard()
        if not self.keyboard_only:
            self.grabMouse()
            try:
                shared_gamepad().take_any()  # forget presses from before this click
                self.pad_timer.start()
            except Exception as error:
                log.warning("Controller input unavailable: %s", error)
        self._refresh()

    def _check_pad(self) -> None:
        try:
            name = shared_gamepad().take_any()
        except Exception:
            self.pad_timer.stop()
            return
        if name:
            self._finish(name)

    def _finish(self, name: str | None) -> None:
        self.listening = False
        self.pad_timer.stop()
        self.releaseKeyboard()
        if not self.keyboard_only:
            self.releaseMouse()
        if name:
            self.current = name
            self.captured.emit(name)
        self._refresh()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if not self.listening:
            super().keyPressEvent(event)
        elif event.key() == Qt.Key.Key_Escape:
            self._finish(None)
        else:
            name = qt_key_name(event.key())
            if name:
                self._finish(name)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self.listening:
            if self.keyboard_only:
                event.accept()
                return
            self._finish(MOUSE_NAMES.get(event.button()))
        else:
            super().mousePressEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        if self.listening and event.angleDelta().y():
            if self.keyboard_only:
                event.accept()
                return
            self._finish("WHEELUP" if event.angleDelta().y() > 0 else "WHEELDOWN")
        else:
            super().wheelEvent(event)


class SelectionView(QWidget):
    """Shows a screenshot and lets you drag a box. Big boxes zoom in so tiny text is easy to pick."""

    selected = Signal(object)  # (x, y, width, height) in image pixels, or None

    def __init__(self, image: np.ndarray):
        super().__init__()
        self.image = image
        height, width = image.shape[:2]
        self.qimage = QImage(image.data, width, height, image.strides[0], QImage.Format.Format_RGB32).copy()
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMinimumSize(640, 360)
        self.reset()

    def reset(self) -> None:
        self.view = QRect(0, 0, self.qimage.width(), self.qimage.height())
        self.selection: QRect | None = None
        self.drag_start: QPoint | None = None
        self.drag_now: QPoint | None = None
        self.selected.emit(None)
        self.update()

    def target(self) -> QRect:
        scale = min(self.width() / self.view.width(), self.height() / self.view.height())
        width, height = int(self.view.width() * scale), int(self.view.height() * scale)
        return QRect((self.width() - width) // 2, (self.height() - height) // 2, width, height)

    def to_image(self, point: QPoint) -> QPoint:
        target = self.target()
        x = self.view.x() + (point.x() - target.x()) * self.view.width() / target.width()
        y = self.view.y() + (point.y() - target.y()) * self.view.height() / target.height()
        return QPoint(int(x), int(y))

    def to_widget(self, rect: QRect) -> QRect:
        target = self.target()
        scale = target.width() / self.view.width()
        return QRect(
            target.x() + int((rect.x() - self.view.x()) * scale),
            target.y() + int((rect.y() - self.view.y()) * scale),
            int(rect.width() * scale),
            int(rect.height() * scale),
        )

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(DUSK))
        painter.drawImage(self.target(), self.qimage, self.view)
        painter.setPen(QPen(QColor(GOLD), 2))
        if self.drag_start and self.drag_now:
            painter.drawRect(QRect(self.drag_start, self.drag_now).normalized())
        elif self.selection:
            painter.drawRect(self.to_widget(self.selection))

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self.drag_start = self.drag_now = event.position().toPoint()
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        self.drag_now = event.position().toPoint()
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        start, end = self.to_image(self.drag_start), self.to_image(event.position().toPoint())
        self.drag_start = self.drag_now = None
        box = QRect(start, end).normalized().intersected(self.qimage.rect())
        if box.width() < 6 or box.height() < 6:
            self.update()
            return
        if selection_too_big(box.width(), box.height(), self.qimage.height()):
            margin = 12
            self.view = box.adjusted(-margin, -margin, margin, margin).intersected(self.qimage.rect())
            self.selection = None
            self.selected.emit(None)
        else:
            self.selection = box
            self.selected.emit((box.x(), box.y(), box.width(), box.height()))
        self.update()


class TotalDialog(QDialog):
    scanned = Signal(object)
    scan_progress = Signal(int, int)

    """Change the lifetime total by hand, undo earlier changes, or bring numbers in from another tracker."""

    def __init__(self, window: "MainWindow"):
        super().__init__(window)
        self.window_ = window
        self.setWindowTitle("Your total")
        self.setMinimumSize(520, 420)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 20)
        outer.setSpacing(10)
        outer.addWidget(label("Chests in total", "heading"))
        self.current = label("", "muted")
        outer.addWidget(self.current)
        outer.addWidget(label(
            "Type what your total should be. The difference is kept in the list below, so you can undo it. "
            "Today's and this session's counts don't change.", "muted", wrap=True,
        ))
        row = QHBoxLayout()
        self.total_edit = QLineEdit()
        self.total_edit.setPlaceholderText("New total")
        self.total_edit.returnPressed.connect(self.apply_total)
        row.addWidget(self.total_edit, 1)
        self.apply_button = QPushButton("Set total")
        self.apply_button.setObjectName("primary")
        self.apply_button.clicked.connect(self.apply_total)
        row.addWidget(self.apply_button)
        outer.addLayout(row)
        self.status = label("", "small", wrap=True)
        outer.addWidget(self.status)
        outer.addWidget(label("Changes you made", "subheading"))
        self.history = QListWidget()
        self.history.setObjectName("activityList")
        self.history.setMaximumHeight(120)
        outer.addWidget(self.history)
        self.undo = QPushButton("Undo selected change")
        self.undo.clicked.connect(self.undo_selected)
        outer.addWidget(self.undo)
        outer.addWidget(label("Count my past replays", "subheading"))
        outer.addWidget(label(
            "Reads the replays Fortnite has saved on this PC, from the season start date on. Matches the app "
            "never saw are added, and matches it counted from the screen are corrected. Counts from before your "
            "oldest replay stay as they are. You'll see the result and confirm before anything changes.",
            "muted", wrap=True,
        ))
        replay_row = QHBoxLayout()
        self.season_start = QLineEdit(window.settings["season_start"])
        self.season_start.setPlaceholderText("Season start, YYYY-MM-DD")
        self.season_start.setToolTip("Replays from before this date are ignored.")
        replay_row.addWidget(self.season_start, 1)
        self.scan_button = QPushButton("Count my past replays")
        self.scan_button.clicked.connect(self.start_scan)
        replay_row.addWidget(self.scan_button)
        outer.addLayout(replay_row)
        self.scanned.connect(self._scan_done)
        self.scan_progress.connect(lambda done, total: self.status.setText(f"Reading replays... {done} of {total}"))
        outer.addWidget(label("Bring in numbers from another tracker", "subheading"))
        def lookup(prize_id: str):
            prize = window.content_store.content.find_prize(prize_id)
            return (prize.name, prize.kind) if prize else None

        self.offers = importer.find_offers(lookup=lookup)
        self.offer_box = QComboBox()
        for offer in self.offers:
            self.offer_box.addItem(
                f"{offer.source} ({offer.label}): {offer.chests:,} chests, {len(offer.matches):,} matches", offer
            )
        outer.addWidget(self.offer_box)
        self.import_button = QPushButton("Import")
        self.import_button.clicked.connect(self.import_selected)
        outer.addWidget(self.import_button)
        self.import_note = label(
            "" if self.offers else
            "No ChestCounter or chest-tracker data was found on this PC (looked in your AppData folder).",
            "muted", wrap=True,
        )
        outer.addWidget(self.import_note)
        self.import_button.setEnabled(bool(self.offers))
        self.offer_box.setVisible(bool(self.offers))
        self.refresh()

    def refresh(self) -> None:
        total = self.window_.stats.total
        self.current.setText(f"Your total is {total:,}.")
        self.total_edit.setText(str(total))
        self.history.clear()
        for entry in reversed(self.window_.adjustments.entries):
            item = QListWidgetItem(f"{entry['chests']:+,}   {entry['note']}   ({entry['when'].replace('T', ' ')})")
            item.setData(Qt.ItemDataRole.UserRole, entry["id"])
            self.history.addItem(item)
        if not self.window_.adjustments.entries:
            self.history.addItem("Nothing changed by hand yet.")
        self.undo.setEnabled(bool(self.window_.adjustments.entries))

    def apply_total(self) -> None:
        text = self.total_edit.text().strip().replace(",", "")
        if not text.isdigit() or len(text) > 9:
            self.status.setText("Type a whole number, 0 or more.")
            return
        change = self.window_.set_total(int(text))
        self.status.setText("That's already your total." if change == 0 else f"Changed by {change:+,}.")
        self.refresh()

    def undo_selected(self) -> None:
        item = self.history.currentItem()
        entry_id = item.data(Qt.ItemDataRole.UserRole) if item else None
        if not entry_id:
            self.status.setText("Pick a change in the list first.")
            return
        self.window_.undo_adjustment(entry_id)
        self.status.setText("Undone.")
        self.refresh()

    def start_scan(self) -> None:
        try:
            since = datetime.fromisoformat(self.season_start.text().strip())
        except ValueError:
            self.status.setText("Type the season start as a date like 2026-11-01.")
            return
        scanner = replays.find_scanner()
        if scanner is None:
            self.status.setText("The replay reader isn't part of this build, so past replays can't be counted.")
            return
        self.window_.settings.set(season_start=since.date().isoformat())
        folder = Path(self.window_.settings["replay_folder"] or replays.default_replay_folder())
        if not folder.is_dir():
            self.status.setText(f"No replay folder found at {folder}. Is Fortnite's Record Replays setting on?")
            return
        self.scan_button.setEnabled(False)
        self.status.setText("Reading replays...")

        def work() -> None:
            found = []
            try:
                found = backfill.scan_folder(scanner, folder, since, self.scan_progress.emit)
            except Exception:
                log.exception("Reading past replays failed")
            self.scanned.emit((since, found))

        threading.Thread(target=work, daemon=True, name="replay-backfill").start()

    def _scan_done(self, result) -> None:
        since, found = result
        self.scan_button.setEnabled(True)
        plan = backfill.make_plan(found, self.window_.matches.history, since)
        if plan.replays_in_season == 0:
            self.status.setText("No readable replays since that date. Finished matches only; one still recording is skipped.")
            return
        if plan.nothing_to_do:
            self.status.setText(f"{plan.replays_in_season} replays checked. Everything is already counted from them.")
            return
        total = self.window_.stats.total
        answer = QMessageBox.question(
            self, "Count past replays",
            f"Found {plan.replays_in_season} replays since {since.date().isoformat()}.\n\n"
            f"New matches added: {len(plan.new)}\n"
            f"Matches corrected from the replay: {len(plan.replaced) - plan.refreshed}\n"
            f"Matches that only get chest types and treasures filled in: {plan.refreshed}\n"
            f"Already counted from the replay: {plan.already}\n\n"
            f"Your total changes by {plan.total_change:+,}, from {total:,} to {max(0, total + plan.total_change):,}.\n"
            "Matches without a replay stay as they are. You can undo this afterwards.\n\nApply it?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            self.status.setText("Nothing changed.")
            return
        change = self.window_.apply_backfill(plan)
        self.status.setText(f"Done: total changed by {change:+,}.")
        self.refresh()

    def import_selected(self) -> None:
        offer = self.offer_box.currentData()
        if offer is None:
            return
        if self.window_.adjustments.has_import(offer.note):
            self.status.setText("That is already imported. Undo it in the list first to import again.")
            return
        added = self.window_.apply_import(offer)
        self.status.setText(f"Added {offer.chests:,} chests and {added:,} matches from {offer.source}.")
        self.refresh()


class PromptDialog(QDialog):
    """Guides the player through saving a picture of the SEARCH prompt."""

    def __init__(self, parent: QWidget, templates_dir: Path, search_area: list[float]):
        super().__init__(parent)
        self.templates_dir = templates_dir
        self.search_area = search_area
        self.setWindowTitle("Set up the chest prompt")
        self.setMinimumSize(560, 340)
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(28, 24, 28, 24)
        self.outer.setSpacing(14)
        self.heading = label("Capture the prompt", "heading")
        self.outer.addWidget(self.heading)
        self.instructions = label(
            "1.  Open Fortnite in <b>Windowed Fullscreen</b>.<br>"
            "2.  Walk up to a chest so the <b>SEARCH</b> prompt shows.<br>"
            "3.  Press <b>F8</b> while still in the game.",
            wrap=True,
        )
        self.outer.addWidget(self.instructions)
        self.status = label("Waiting for F8.", "muted", wrap=True)
        self.outer.addWidget(self.status)
        self.outer.addStretch(1)
        self.footer = QHBoxLayout()
        self.footer.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        self.footer.addWidget(cancel)
        self.outer.addLayout(self.footer)

        self.hotkey = KeyEdge(VK_F8)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._poll)
        self.timer.start(30)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        dark_title_bar(self)

    def done(self, result: int) -> None:
        # Cancel, Save or the window's X: either way, stop watching for F8. Otherwise the
        # hidden dialog stays alive and pops back up the next time F8 is pressed in game.
        self.timer.stop()
        super().done(result)

    def _poll(self) -> None:
        if not self.isVisible() or not self.hotkey.pressed():
            return
        if not fortnite_focused():
            self.status.setText("Fortnite wasn't the active window. Click into the game and press F8 again.")
            return
        self.timer.stop()
        self.show_selection(capture_focused_screen())
        self.raise_()
        self.activateWindow()

    def show_selection(self, image: np.ndarray) -> None:
        self.image = image
        self.selection = None
        self.heading.setText("Select the word SEARCH")
        self.instructions.setText(
            "Drag a box around the prompt to zoom in, then drag a tight box around only the word "
            "<b>SEARCH</b>. Leave out the chest, your character and the key icon."
        )
        self.status.hide()
        self.view = SelectionView(image)
        self.view.selected.connect(self._selected)
        self.outer.insertWidget(2, self.view, 1)
        self.outer.setStretch(4, 0)  # the empty space under the instructions goes to the screenshot

        self.preview = QLabel()
        self.footer.insertWidget(0, self.preview)
        again = QPushButton("Start over")
        again.clicked.connect(self.view.reset)
        self.footer.insertWidget(2, again)
        self.save = QPushButton("Save prompt")
        self.save.setObjectName("primary")
        self.save.setEnabled(False)
        self.save.clicked.connect(self._save)
        self.footer.addWidget(self.save)
        self.showMaximized()

    def _selected(self, box) -> None:
        self.selection = box
        self.save.setEnabled(box is not None)
        if box is None:
            self.preview.clear()
            return
        x, y, width, height = box
        rect = QRect(x, y, width, height)
        self.preview.setPixmap(QPixmap.fromImage(self.view.qimage.copy(rect)).scaledToHeight(
            min(44, height * 3), Qt.TransformationMode.FastTransformation
        ))

    def _save(self) -> None:
        x, y, width, height = self.selection
        screen_height, screen_width = self.image.shape[:2]
        left, top, right, bottom = self.search_area
        if (
            x < left * screen_width or x + width > right * screen_width
            or y < top * screen_height or y + height > bottom * screen_height
        ):
            QMessageBox.warning(
                self, "Outside the watched area",
                "That spot is too close to the screen edge for the app to watch. Select the prompt near the center.",
            )
            return
        gray = cv2.cvtColor(self.image[y:y + height, x:x + width], cv2.COLOR_BGRA2GRAY)
        self.templates_dir.mkdir(exist_ok=True)
        numbers = [int(p.stem.split("_")[-1]) for p in self.templates_dir.glob("chest_*.png")]
        cv2.imwrite(str(self.templates_dir / f"chest_{max(numbers, default=0) + 1}.png"), gray)
        self.accept()


class TrackerPage(QWidget):
    def __init__(self, window: "MainWindow"):
        super().__init__()
        self.setObjectName("page")
        self.clock_format = window.settings["clock_format"]
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll, dashboard = scroll_page((24, 16, 24, 20))
        outer.addWidget(scroll)
        dashboard.setSpacing(12)

        heading = QHBoxLayout()
        heading.addWidget(label("Tracker", "heading"), 1)
        self.remove = QPushButton("Undo last chest")
        self.remove.setToolTip("Use your undo key while Fortnite is focused.")
        self.remove.clicked.connect(lambda: window.record_chest(-1, "manual"))
        heading.addWidget(self.remove)
        self.edit_total = QPushButton("Edit total...")
        self.edit_total.setToolTip("Change your total, import counts, or count past replays.")
        self.edit_total.clicked.connect(window.open_total_dialog)
        heading.addWidget(self.edit_total)
        self.pause = QPushButton("Pause tracking")
        self.pause.setObjectName("primary")
        self.pause.clicked.connect(window.toggle_pause)
        heading.addWidget(self.pause)
        dashboard.addLayout(heading)

        replay_panel = QFrame()
        replay_panel.setObjectName("replayPanel")
        replay_row = QHBoxLayout(replay_panel)
        replay_row.setContentsMargins(16, 10, 14, 10)
        replay_row.setSpacing(12)
        replay_copy = QVBoxLayout()
        replay_copy.setSpacing(4)
        self.replay_status = label("", "replayTitle")
        self.replay_detail = label("", "replayDetail", wrap=True)
        replay_copy.addWidget(self.replay_status)
        replay_copy.addWidget(self.replay_detail)
        replay_row.addLayout(replay_copy, 1)
        self.replay_action = QPushButton("Replay setup")
        self.replay_action.clicked.connect(window.open_replay_setup)
        replay_row.addWidget(self.replay_action)
        dashboard.addWidget(replay_panel)

        metrics = QHBoxLayout()
        metrics.setSpacing(12)
        match_layout, self.match_count = self._metric(metrics, "THIS MATCH", live=True)
        self.live_detail = label("Live openings", "small")
        match_layout.addWidget(self.live_detail)
        self.live_setup = QPushButton("Set up live opens")
        self.live_setup.clicked.connect(window.open_live_setup)
        match_layout.addWidget(self.live_setup, 0, Qt.AlignmentFlag.AlignLeft)
        self.match_goal = label("", "small")
        self.match_bar = GoalBar()
        match_layout.addWidget(self.match_goal)
        match_layout.addWidget(self.match_bar)
        self.match_goal.hide()
        self.match_bar.hide()
        match_layout.addStretch(1)

        today_layout, self.today = self._metric(metrics, "TODAY")
        today_layout.addWidget(label("Chests counted today", "small"))
        self.day_goal = label("", "small")
        self.day_bar = GoalBar()
        today_layout.addWidget(self.day_goal)
        today_layout.addWidget(self.day_bar)
        self.day_goal.hide()
        self.day_bar.hide()
        today_layout.addStretch(1)

        session_layout, self.session = self._metric(metrics, "SESSION CHESTS")
        self.session_matches = label("No matches finished yet this session", "small", wrap=True)
        session_layout.addWidget(self.session_matches)
        session_layout.addStretch(1)
        dashboard.addLayout(metrics)

        columns = QHBoxLayout()
        columns.setSpacing(12)
        self.stage = ChestStage()
        columns.addWidget(self.stage, 1)

        side = QVBoxLayout()
        side.setContentsMargins(0, 0, 0, 0)
        side.setSpacing(12)
        last_card = QFrame()
        last_card.setObjectName("statCard")
        last_layout = QVBoxLayout(last_card)
        last_layout.setContentsMargins(16, 12, 16, 13)
        last_layout.setSpacing(8)
        last_header = QHBoxLayout()
        last_header.addWidget(label("Last match", "subheading"), 1)
        self.last_source = label("", "small")
        last_header.addWidget(self.last_source)
        last_layout.addLayout(last_header)
        breakdown = QHBoxLayout()
        self.last_match = label("—", "matchDetailCount")
        self.last_opened = label("—", "matchDetailCount")
        self.last_broken = label("—", "breakCount")
        for title, value in (("Broken", self.last_broken), ("Opened", self.last_opened), ("Total", self.last_match)):
            tile = QFrame()
            if title == "Broken":
                tile.setObjectName("brokenTile")
            column = QVBoxLayout(tile)
            column.setContentsMargins(10, 6, 8, 6)
            column.setSpacing(2)
            column.addWidget(label(title, "small"))
            column.addWidget(value)
            breakdown.addWidget(tile, 1)
        last_layout.addLayout(breakdown)
        self.match_summary = label("No finished matches yet", "small", wrap=True)
        last_layout.addWidget(self.match_summary)
        match_buttons = QHBoxLayout()
        self.new_match = QPushButton("Finish match")
        self.new_match.setToolTip("Close the live count for this match. Saved replays are picked up automatically.")
        self.new_match.clicked.connect(lambda: window.finish_match("button"))
        match_buttons.addWidget(self.new_match)
        self.export_matches = QPushButton("Export history")
        self.export_matches.clicked.connect(window.export_match_history)
        match_buttons.addWidget(self.export_matches)
        last_layout.addLayout(match_buttons)
        side.addWidget(last_card)

        activity_card = QFrame()
        activity_card.setObjectName("activityCard")
        activity_layout = QVBoxLayout(activity_card)
        activity_layout.setContentsMargins(18, 14, 18, 10)
        activity_layout.setSpacing(4)
        activity_layout.addWidget(label("Recent activity", "subheading"))
        self.activity = QListWidget()
        self.activity.setObjectName("activityList")
        self.activity.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        self.activity.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.activity.setWordWrap(True)
        self.activity.setMinimumHeight(58)
        activity_layout.addWidget(self.activity, 1)
        self.empty = QListWidgetItem("No chest activity yet")
        self.empty.setForeground(QColor(ASH))
        self.activity.addItem(self.empty)
        side.addWidget(activity_card, 1)
        rail = QWidget()
        rail.setLayout(side)
        rail.setFixedWidth(354)
        columns.addWidget(rail)
        dashboard.addLayout(columns, 1)

    @staticmethod
    def _metric(row: QHBoxLayout, title: str, live: bool = False) -> tuple[QVBoxLayout, QLabel]:
        card = QFrame()
        card.setObjectName("liveCard" if live else "statCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 11, 16, 12)
        layout.setSpacing(3)
        layout.addWidget(label(title, "cardTitle"))
        count = label("0", "liveCount" if live else "sessionCount")
        layout.addWidget(count)
        row.addWidget(card, 1)
        return layout, count

    def show_stats(self, stats: Stats) -> None:
        self.today.setText(f"{stats.today:,}")
        self.session.setText(f"{stats.session:,}")
        self.remove.setEnabled(stats.total > 0)

    def show_goals(self, day_goal: int, today: int, streak: int, match_goal: int, match: int) -> None:
        """The progress bars under today's and this match's counts. They stay hidden with no goal set."""
        for goal, text, bar, line in (
            (day_goal, today, self.day_bar, self.day_goal),
            (match_goal, match, self.match_bar, self.match_goal),
        ):
            bar.setVisible(goal > 0)
            line.setVisible(goal > 0)
            bar.set_value(goals.fraction(text, goal))
        shown = goals.progress_text(today, day_goal, "today")
        if day_goal and streak > 1:
            shown += f" · {streak}-day streak"
        self.day_goal.setText(shown)
        self.match_goal.setText(goals.progress_text(match, match_goal, "chests"))

    def show_matches(self, matches: MatchLog, latest_replay: replays.ReplayCount | None = None) -> None:
        self.match_count.setText(f"{matches.current:,}")
        self.export_matches.setEnabled(bool(matches.history))
        last = matches.history[-1] if matches.history else {}
        if latest_replay is not None:
            latest = latest_replay.as_match()
            if not last or latest["end"] >= last["end"]:
                last = latest
        source = last.get("source")
        for value, number in ((self.last_match, last.get("chests")),
                              (self.last_opened, last.get("opened", last.get("chests"))),
                              (self.last_broken, last.get("broken"))):
            value.setText("—" if number is None else f"{number:,}")
        if source == "replay":
            self.last_source.setText("Partial replay" if last.get("vehicle_loot_unexplained", 0) >= 3 else "Replay count")
        elif source == "import":
            self.last_source.setText("Imported")
        else:
            self.last_source.setText("Screen estimate" if last else "")
        done = matches.session_matches
        self.session_matches.setText(
            "No matches finished yet this session" if not done
            else f"{done:,} {'match' if done == 1 else 'matches'} finished this session"
        )
        summary = matches.stats()
        if summary is None:
            self.match_summary.setText("No finished matches yet")
        else:
            self.match_summary.setText(
                f"{summary.matches:,} {'match' if summary.matches == 1 else 'matches'} · average {summary.average:.1f} · "
                f"median {summary.median:g} · best {summary.best:,}"
            )

    def log(self, text: str, color: str = BONE) -> None:
        if self.empty is not None:
            self.activity.takeItem(self.activity.row(self.empty))
            self.empty = None
        top = self.activity.item(0)
        line = f"{timefmt.format_time(datetime.now(), self.clock_format)}   {text}"
        if top and top.text() == line:
            return
        item = QListWidgetItem(line)
        item.setForeground(QColor(color))
        self.activity.insertItem(0, item)
        while self.activity.count() > 100:
            self.activity.takeItem(self.activity.count() - 1)


class Step(QWidget):
    """One numbered setup step. Its body opens when the header is clicked."""

    opened = Signal(object)

    def __init__(self, number: int, title: str, last: bool = False):
        super().__init__()
        self.setObjectName("step")
        self.last = last
        self.title = title
        grid = QVBoxLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(0)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.badge = StepBadge(number)
        row.addWidget(self.badge)
        self.header = QPushButton(title)
        self.header.setObjectName("stepHeader")
        self.header.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.header.clicked.connect(lambda: self.opened.emit(self))
        row.addWidget(self.header, 1)
        self.summary = label("", "muted")
        self.summary.setTextFormat(Qt.TextFormat.PlainText)
        row.addWidget(self.summary)
        grid.addLayout(row)
        self.body = QWidget()
        self.content = QVBoxLayout(self.body)
        self.content.setContentsMargins(46, 6, 2, 14)
        self.content.setSpacing(10)
        grid.addWidget(self.body)
        grid.addSpacing(14)
        self.done = False
        self.set_open(False)

    def set_open(self, is_open: bool) -> None:
        self.is_open = is_open
        self.body.setVisible(is_open)
        self.summary.setVisible(not is_open)
        self.badge.set_status(self.done, is_open)

    def set_done(self, done: bool, summary: str) -> None:
        self.done = done
        self.summary.setText(summary if done else "Not done yet")
        self.badge.set_status(done, self.is_open)

    def paintEvent(self, event) -> None:
        if self.last:
            return
        p = QPainter(self)
        p.setPen(QPen(QColor(LINE), 2))
        p.drawLine(15, 34, 15, self.height())


UPDATE_MODES = (
    ("notify", "Tell me when there's a new version"),
    ("auto", "Install new versions automatically"),
    ("off", "Don't check for updates"),
)
UPDATE_CHECK_HOURS = 6


class SetupPage(QWidget):
    webhook_result = Signal(bool, str)

    def __init__(self, window: "MainWindow"):
        super().__init__()
        self.window_ = window
        settings = window.settings
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll, layout = scroll_page()
        outer.addWidget(scroll)
        layout.setSpacing(4)
        layout.addWidget(label("Setup", "heading"))
        layout.addSpacing(14)

        replay_card = QFrame()
        replay_card.setObjectName("liveCard")
        replay_layout = QVBoxLayout(replay_card)
        replay_layout.setContentsMargins(16, 12, 16, 14)
        replay_layout.setSpacing(8)
        replay_layout.addWidget(label("Replay counting", "subheading"))
        replay_layout.addWidget(label(
            'Turn on “Record Replays” in Fortnite and finish a match. Chest Tracker picks up the saved replay '
            'automatically, even when Fortnite is minimized.', "muted", wrap=True,
        ))
        replay_controls = QHBoxLayout()
        self.replay_count = QCheckBox("Read completed match replays")
        self.replay_count.setChecked(bool(settings["replay_count"]))
        self.replay_count.toggled.connect(window.set_replay_counting)
        replay_controls.addWidget(self.replay_count, 1)
        choose_folder = QPushButton("Choose replay folder...")
        choose_folder.clicked.connect(lambda: window.settings_page.browse())
        replay_controls.addWidget(choose_folder)
        replay_layout.addLayout(replay_controls)
        self.replay_feedback = label("", "small", wrap=True)
        replay_layout.addWidget(self.replay_feedback)
        self.replay_path = label("", "small", wrap=True)
        self.replay_path.setTextFormat(Qt.TextFormat.PlainText)
        self.replay_path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        replay_layout.addWidget(self.replay_path)
        layout.addWidget(replay_card)
        layout.addSpacing(18)
        layout.addWidget(label("Live openings (optional)", "subheading"))
        layout.addWidget(label("Set your interact key and save the SEARCH prompt to see opens during play.", "muted", wrap=True))
        layout.addSpacing(6)

        self.name_step = Step(3, "Your name")
        self.name_step.content.addWidget(label(
            "Optional. This is how you appear on your group's leaderboard if you connect Discord.",
            "muted", wrap=True,
        ))
        self.name = QLineEdit(settings["player_name"])
        self.name.setPlaceholderText("Player name")
        self.name.setMaxLength(MAX_NAME_LENGTH)
        self.name.editingFinished.connect(self._save_name)
        self.name_step.content.addWidget(self.name)
        self.name_status = label("", "small", wrap=True)
        self.name_status.hide()
        self.name_step.content.addWidget(self.name_status)

        self.webhook_step = Step(4, "Discord channel link", last=True)
        self.webhook_step.content.addWidget(label(
            "Optional. Without a webhook, counts stay on this PC. To share counts, paste the webhook "
            "URL your group shares. In Discord, open the channel's Edit Channel, "
            "then Integrations, then Webhooks. Keep it within your group, because anyone who has it "
            "can post to the channel.",
            "muted", wrap=True,
        ))
        row = QHBoxLayout()
        self.webhook = QLineEdit(settings["webhook_url"])
        self.webhook.setPlaceholderText("https://discord.com/api/webhooks/...")
        self.webhook.setEchoMode(QLineEdit.EchoMode.PasswordEchoOnEdit)
        self.webhook.editingFinished.connect(self._save_webhook)
        row.addWidget(self.webhook, 1)
        self.test = QPushButton("Check link")
        self.test.clicked.connect(self._test_webhook)
        row.addWidget(self.test)
        self.webhook_step.content.addLayout(row)
        self.webhook_status = label("", "small", wrap=True)
        self.webhook_status.hide()
        self.webhook_step.content.addWidget(self.webhook_status)
        self.webhook_result.connect(self._show_webhook_result)

        self.webhook_step.content.addWidget(label("Match reports (optional)", "small"))
        self.webhook_step.content.addWidget(label(
            "Posts one line per finished match, for example \"14 chests this match\", to a second "
            "webhook. Point it at a different channel than the one above if you like.",
            "muted", wrap=True,
        ))
        self.match_webhook = QLineEdit(settings["match_webhook_url"])
        self.match_webhook.setPlaceholderText("https://discord.com/api/webhooks/... (match reports channel)")
        self.match_webhook.setEchoMode(QLineEdit.EchoMode.PasswordEchoOnEdit)
        self.match_webhook.editingFinished.connect(self._save_match_webhook)
        self.webhook_step.content.addWidget(self.match_webhook)
        self.match_post = QCheckBox("Post each match to Discord")
        self.match_post.setToolTip("Turn this off to keep your matches to yourself.")
        self.match_post.setChecked(bool(settings["match_post"]))
        self.match_post.toggled.connect(self._save_match_post)
        self.webhook_step.content.addWidget(self.match_post)
        self.treasure_post = QCheckBox("Also post treasures I find")
        self.treasure_post.setToolTip("A line like 'Found a treasure: Solid Gold ...' in the same channel. Needs replay counting.")
        self.treasure_post.setChecked(bool(settings["treasure_post"]))
        self.treasure_post.toggled.connect(lambda on: self.window_.settings.set(treasure_post=on))
        self.webhook_step.content.addWidget(self.treasure_post)
        self.webhook_step.content.addWidget(label(
            "Playing with friends? Everyone enters the same party code (3 to 12 letters or numbers) "
            "and the bot posts one group game report. Leave it empty if you play solo.",
            "muted", wrap=True,
        ))
        self.party = QLineEdit(settings["party_code"])
        self.party.setPlaceholderText("Party code, for example SQUAD42")
        self.party.setMaxLength(24)
        self.party.editingFinished.connect(self._save_party)
        self.webhook_step.content.addWidget(self.party)
        self.match_status = label("", "small", wrap=True)
        self.match_status.hide()
        self.webhook_step.content.addWidget(self.match_status)

        self.key_step = Step(1, "Interact key")
        self.key_step.content.addWidget(label(
            "Click the button, then press the key or scroll the wheel the way you open chests in Fortnite.",
            "muted", wrap=True,
        ))
        self.capture = KeyCapture()
        self.capture.set_key(settings["interact_keys"][0])
        self.capture.captured.connect(self._save_key)
        self.key_step.content.addWidget(self.capture)
        self.key_step.content.addWidget(label(
            "Click to choose an undo key. It works only while Fortnite is focused; F10 is the default.",
            "muted", wrap=True,
        ))
        self.remove_capture = KeyCapture(keyboard_only=True, action_label="undo key")
        self.remove_capture.set_key(settings["remove_key"])
        self.remove_capture.captured.connect(self._save_remove_key)
        self.key_step.content.addWidget(self.remove_capture)
        self.key_step.content.addWidget(label(
            "Click to choose a pause key. Press it in Fortnite to stop counting, and press it again to resume; "
            "F9 is the default.",
            "muted", wrap=True,
        ))
        self.pause_capture = KeyCapture(keyboard_only=True, action_label="pause key")
        self.pause_capture.set_key(settings["pause_key"])
        self.pause_capture.captured.connect(self._save_pause_key)
        self.key_step.content.addWidget(self.pause_capture)
        self.key_step.content.addWidget(label(
            "Click to choose a new-match key. Press it in Fortnite to start counting a new match "
            "if the app missed the end-of-match screen; F8 is the default.",
            "muted", wrap=True,
        ))
        self.match_capture = KeyCapture(keyboard_only=True, action_label="new-match key")
        self.match_capture.set_key(settings["match_key"])
        self.match_capture.captured.connect(self._save_match_key)
        self.key_step.content.addWidget(self.match_capture)

        self.prompt_step = Step(2, "Chest prompt", last=True)
        self.prompt_step.content.addWidget(label(
            "A small picture of the word SEARCH, so the app recognizes the prompt. Set it up again if "
            "you change your resolution or HUD scale.",
            "muted", wrap=True,
        ))
        self.gallery = QHBoxLayout()
        self.gallery.setSpacing(10)
        self.prompt_step.content.addLayout(self.gallery)
        add_row = QHBoxLayout()
        self.add_prompt = QPushButton("Set up prompt")
        self.add_prompt.setObjectName("primary")
        self.add_prompt.clicked.connect(self._calibrate)
        add_row.addWidget(self.add_prompt)
        add_row.addStretch(1)
        self.prompt_step.content.addLayout(add_row)
        self.prompt_step.content.addSpacing(8)
        self.prompt_step.content.addWidget(label("Live match", "subheading"))
        self.prompt_step.content.addWidget(label(
            "Look at a chest in Fortnite. The live bar should reach the marker. Drag the marker to "
            "change the required match: lower values are more permissive, while higher values are stricter.",
            "muted", wrap=True,
        ))
        self.meter = MatchMeter(settings["match_threshold"])
        self.meter.threshold_changed.connect(self._save_threshold)
        self.prompt_step.content.addWidget(self.meter)
        self.score_text = label("Not in game", "small")
        self.prompt_step.content.addWidget(self.score_text)

        self.steps = [self.key_step, self.prompt_step, self.name_step, self.webhook_step]
        for step in self.steps:
            if step is self.name_step:
                layout.addWidget(label("Discord sharing (optional)", "subheading"))
            step.opened.connect(self._open_step)
            layout.addWidget(step)

        layout.addSpacing(12)
        layout.addWidget(label("In-game overlay", "subheading"))
        layout.addWidget(label(
            "Show your live chest count over Fortnite. Turn on positioning to drag the badge somewhere "
            "that does not cover your HUD, then finish positioning before you play.",
            "muted", wrap=True,
        ))
        overlay_row = QHBoxLayout()
        self.overlay_enabled = QCheckBox("Show the chest count over Fortnite")
        self.overlay_enabled.setChecked(settings["overlay_enabled"])
        self.overlay_enabled.toggled.connect(window.set_overlay_enabled)
        overlay_row.addWidget(self.overlay_enabled, 1)
        self.overlay_position = QPushButton("Set overlay position")
        self.overlay_position.clicked.connect(self._toggle_overlay_position)
        overlay_row.addWidget(self.overlay_position)
        layout.addLayout(overlay_row)
        self.overlay_match = QCheckBox("Also show this match's chest count")
        self.overlay_match.setChecked(settings["overlay_show_match"])
        self.overlay_match.toggled.connect(window.set_overlay_match)
        layout.addWidget(self.overlay_match)
        self.overlay_hour = QCheckBox("Show the next Treasure Hour (during the treasure hunt)")
        self.overlay_hour.setChecked(settings["overlay_show_hour"])
        self.overlay_hour.toggled.connect(window.set_overlay_hour)
        layout.addWidget(self.overlay_hour)
        self.overlay_last = QCheckBox("Also show the last match and this session")
        self.overlay_last.setChecked(settings["overlay_show_last"])
        self.overlay_last.toggled.connect(window.set_overlay_last)
        layout.addWidget(self.overlay_last)
        self.size_slider, self.size_text = self._option_slider(
            layout, "Size", 100 * MIN_SCALE, 100 * MAX_SCALE,
            100 * clamp(settings["overlay_scale"], MIN_SCALE, MAX_SCALE, 1.0), "{}%", self._save_overlay_scale,
        )
        self.opacity_slider, self.opacity_text = self._option_slider(
            layout, "Opacity", 100 * MIN_OPACITY, 100 * MAX_OPACITY,
            100 * clamp(settings["overlay_opacity"], MIN_OPACITY, MAX_OPACITY, 1.0), "{}%", self._save_overlay_opacity,
        )
        layout.addWidget(label(
            "Use Set overlay position to see the badge while you adjust size and opacity.", "small", wrap=True,
        ))

        layout.addSpacing(12)
        layout.addWidget(label("Chest map overlay (experimental)", "subheading"))
        layout.addWidget(label(
            "Draws the chests you have searched as dots on Fortnite's full map. Open the map, then press the key below "
            "to show or hide the dots. It finds the island by looking at the screen, so it follows you as you pan and "
            "zoom out; zoomed in too far, it hides. Use Fortnite in Windowed Fullscreen so the dots can sit on top of it.",
            "muted", wrap=True,
        ))
        self.map_overlay = QCheckBox("Allow the chest map overlay")
        self.map_overlay.setChecked(settings["map_overlay"])
        self.map_overlay.toggled.connect(window.set_map_overlay)
        layout.addWidget(self.map_overlay)
        map_key_row = QHBoxLayout()
        map_key_row.addWidget(label("Show / hide key", "muted"))
        self.map_overlay_capture = KeyCapture(keyboard_only=True, action_label="map overlay key")
        self.map_overlay_capture.set_key(settings["map_overlay_key"])
        self.map_overlay_capture.captured.connect(window.set_map_overlay_key)
        map_key_row.addWidget(self.map_overlay_capture)
        map_key_row.addStretch(1)
        layout.addLayout(map_key_row)

        layout.addSpacing(12)
        layout.addWidget(label("Chime", "subheading"))
        layout.addWidget(label(
            "A short sound each time a chest is counted, for when you miss the animation.",
            "muted", wrap=True,
        ))
        chime_row = QHBoxLayout()
        self.chime_enabled = QCheckBox("Play a sound when a chest is counted")
        self.chime_enabled.setChecked(bool(settings["chime_enabled"]))
        self.chime_enabled.toggled.connect(self._save_chime_enabled)
        chime_row.addWidget(self.chime_enabled, 1)
        self.chime_test = QPushButton("Play sound")
        self.chime_test.clicked.connect(self.window_.play_chime)
        chime_row.addWidget(self.chime_test)
        layout.addLayout(chime_row)
        self.volume_slider, self.volume_text = self._option_slider(
            layout, "Volume", 100 * MIN_VOLUME, 100 * MAX_VOLUME,
            100 * clamp_volume(settings["chime_volume"]), "{}%", self._save_chime_volume,
        )
        layout.addSpacing(12)
        layout.addWidget(label("Updates", "small"))
        self.version_label = label(f"You have version {VERSION}.", "muted")
        layout.addWidget(self.version_label)
        update_row = QHBoxLayout()
        self.update_mode = QComboBox()
        for key, text in UPDATE_MODES:
            self.update_mode.addItem(text, key)
        self.update_mode.setCurrentIndex(max(0, self.update_mode.findData(settings["update_mode"])))
        self.update_mode.currentIndexChanged.connect(self._save_update_mode)
        update_row.addWidget(self.update_mode, 1)
        self.update_check = QPushButton("Check for updates")
        self.update_check.clicked.connect(lambda: window.check_for_updates(manual=True))
        update_row.addWidget(self.update_check)
        layout.addLayout(update_row)
        self.update_status = label("", "muted", wrap=True)
        layout.addWidget(self.update_status)
        layout.addStretch(1)
        self.refresh_gallery()
        self.refresh_steps()
        self._show_name_problem(name_problem(settings["player_name"]))
        if self.prompt_step.done or not settings["replay_count"]:
            self._open_step(self.prompt_step)

    def _open_step(self, chosen: Step) -> None:
        for step in self.steps:
            step.set_open(step is chosen and not (step.is_open and step is chosen))

    def _option_slider(self, layout, name: str, low: float, high: float, value: float, text: str, on_done):
        """A labelled slider that applies as it moves and saves when released."""
        row = QHBoxLayout()
        title = label(name, "muted")
        title.setMinimumWidth(70)
        row.addWidget(title)
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(round(low), round(high))
        slider.setValue(round(value))
        shown = label(text.format(slider.value()), "small")
        shown.setMinimumWidth(48)
        slider.valueChanged.connect(lambda v: shown.setText(text.format(v)))
        slider.valueChanged.connect(lambda v: on_done(v / 100, False))
        slider.sliderReleased.connect(lambda: on_done(slider.value() / 100, True))
        row.addWidget(slider, 1)
        row.addWidget(shown)
        layout.addLayout(row)
        return slider, shown

    def _save_overlay_scale(self, value: float, final: bool) -> None:
        self.window_.set_overlay_scale(value, save=final or not self.size_slider.isSliderDown())

    def _save_overlay_opacity(self, value: float, final: bool) -> None:
        self.window_.set_overlay_opacity(value, save=final or not self.opacity_slider.isSliderDown())

    def _save_chime_enabled(self, enabled: bool) -> None:
        self.window_.settings.set(chime_enabled=enabled)
        if enabled:
            self.window_.play_chime()

    def _save_chime_volume(self, value: float, final: bool) -> None:
        if final or not self.volume_slider.isSliderDown():
            self.window_.settings.set(chime_volume=clamp_volume(value))
        if final:
            self.window_.play_chime(volume=value)

    def _toggle_overlay_position(self) -> None:
        self.window_.toggle_overlay_positioning()
        self.overlay_position.setText(
            "Done positioning" if self.window_._overlay_positioning else "Set overlay position"
        )

    def refresh_steps(self) -> None:
        settings = self.window_.settings
        name_summary = settings["player_name"] or (
            "Needed to share" if settings["webhook_url"] else "Optional"
        )
        self.name_step.set_done(not settings["webhook_url"] or bool(settings["player_name"]), name_summary)
        self.webhook_step.set_done(True, "Linked" if settings["webhook_url"] else "Local only")
        self.key_step.set_done(
            True,
            f"{key_label(settings['interact_keys'][0])} interact · {key_label(settings['remove_key'])} undo"
            f" · {key_label(settings['pause_key'])} pause · {key_label(settings['match_key'])} new match",
        )
        count = len(list(self.window_.templates_dir.glob("*.png")))
        self.prompt_step.set_done(count > 0, f"{count} saved")

    def refresh_gallery(self) -> None:
        while self.gallery.count():
            item = self.gallery.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        paths = sorted(self.window_.templates_dir.glob("*.png"))
        if not paths:
            self.gallery.addWidget(label("No prompt saved yet.", "small"))
        for path in paths:
            box = QWidget()
            holder = QVBoxLayout(box)
            holder.setContentsMargins(0, 0, 0, 0)
            holder.setSpacing(6)
            thumb = QLabel()
            thumb.setObjectName("promptThumb")
            image = QPixmap(str(path))
            if image.width() > 150 or image.height() > 60:
                image = image.scaled(150, 60, Qt.AspectRatioMode.KeepAspectRatio)
            thumb.setPixmap(image)
            remove = QPushButton("Remove")
            remove.clicked.connect(lambda _=False, p=path: self._remove(p))
            holder.addWidget(thumb)
            holder.addWidget(remove)
            self.gallery.addWidget(box)
        self.gallery.addStretch(1)

    def _remove(self, path: Path) -> None:
        path.unlink(missing_ok=True)
        self.refresh_gallery()
        self.refresh_steps()
        self.window_.restart_engine()

    def _calibrate(self) -> None:
        dialog = PromptDialog(self, self.window_.templates_dir, self.window_.settings["search_area"])
        saved = dialog.exec()
        dialog.deleteLater()
        if saved:
            self.refresh_gallery()
            self.refresh_steps()
            self.window_.restart_engine()

    def _show_name_problem(self, problem: str | None) -> None:
        self.name_status.setVisible(bool(problem))
        if problem:
            self.name_status.setText(f'<span style="color:{EMBER}">{problem}</span>')

    def _save_name(self) -> None:
        name = self.name.text().strip()
        problem = name_problem(name)
        self._show_name_problem(problem)
        if problem:  # Discord would refuse every post under this name, so don't keep it
            return
        if name != self.window_.settings["player_name"]:
            self.window_.settings.set(player_name=name)
            self.refresh_steps()
            self.window_.apply_identity()

    def _save_webhook(self) -> None:
        url = self.webhook.text().strip()
        if url != self.window_.settings["webhook_url"]:
            self.window_.settings.set(webhook_url=url)
            self.refresh_steps()
            self.window_.apply_identity()
            if url:
                self._test_webhook()

    def _save_key(self, name: str) -> None:
        if self._key_taken(name, "interact"):
            self.capture.set_key(self.window_.settings["interact_keys"][0])
            QMessageBox.warning(
                self, "Keys must be different", "Choose a different key for interact, undo, pause and new match."
            )
            return
        self.window_.settings.set(interact_keys=[name])
        self.refresh_steps()
        self.window_.restart_engine()

    def _key_taken(self, name: str, own: str) -> bool:
        """True if another action already uses this key (interact, undo, pause and new match differ)."""
        settings = self.window_.settings
        others = {
            "interact": settings["interact_keys"][0], "remove": settings["remove_key"],
            "pause": settings["pause_key"], "match": settings["match_key"],
        }
        others.pop(own)
        return name in others.values()

    def _typing_key_allowed(self, name: str, what: str) -> bool:
        """Typing in Fortnite (chat, search boxes, party names) would trigger a letter or space key."""
        if not (name == "BACKSPACE" or len(name) == 1 or name == "SPACE"):
            return True
        answer = QMessageBox.question(
            self, "This key is used for typing",
            f"{key_label(name)} is pressed while typing in Fortnite, so chat or a search box could "
            f"{what} by accident. Use it anyway?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    def _save_remove_key(self, name: str) -> None:
        settings = self.window_.settings
        if self._key_taken(name, "remove"):
            self.remove_capture.set_key(settings["remove_key"])
            QMessageBox.warning(
                self, "Keys must be different", "Choose a different key for interact, undo, pause and new match."
            )
            return
        if not self._typing_key_allowed(name, "remove chests"):
            self.remove_capture.set_key(settings["remove_key"])
            return
        settings.set(remove_key=name)
        self.refresh_steps()
        self.window_.restart_engine()

    def _save_pause_key(self, name: str) -> None:
        settings = self.window_.settings
        if self._key_taken(name, "pause"):
            self.pause_capture.set_key(settings["pause_key"])
            QMessageBox.warning(
                self, "Keys must be different", "Choose a different key for interact, undo, pause and new match."
            )
            return
        if not self._typing_key_allowed(name, "pause tracking"):
            self.pause_capture.set_key(settings["pause_key"])
            return
        settings.set(pause_key=name)
        self.refresh_steps()
        self.window_.restart_engine()

    def _save_match_key(self, name: str) -> None:
        settings = self.window_.settings
        if self._key_taken(name, "match"):
            self.match_capture.set_key(settings["match_key"])
            QMessageBox.warning(self, "Keys must be different", "Choose a different key for interact, undo, pause and new match.")
            return
        if not self._typing_key_allowed(name, "start a new match"):
            self.match_capture.set_key(settings["match_key"])
            return
        settings.set(match_key=name)
        self.refresh_steps()
        self.window_.restart_engine()

    def _save_threshold(self, value: float) -> None:
        if value != self.window_.settings["match_threshold"]:
            self.window_.settings.set(match_threshold=value)
            self.window_.restart_engine()

    def _save_update_mode(self) -> None:
        self.window_.settings.set(update_mode=self.update_mode.currentData())
        self.window_.schedule_update_checks()

    def show_update_status(self, text: str, problem: bool = False) -> None:
        color = EMBER if problem else ASH
        self.update_status.setText(f'<span style="color:{color}">{text}</span>' if text else "")

    def _show_match_problem(self, text: str | None) -> None:
        self.match_status.setText(f'<span style="color:{EMBER}">{text}</span>' if text else "")
        self.match_status.setVisible(bool(text))

    def _save_match_webhook(self) -> None:
        url = self.match_webhook.text().strip()
        if url and not is_webhook_url(url):
            self._show_match_problem("That doesn't look like a Discord webhook URL.")
            return
        self._show_match_problem(None)
        if url != self.window_.settings["match_webhook_url"]:
            self.window_.settings.set(match_webhook_url=url)
            self.window_.apply_identity()

    def _save_match_post(self, on: bool) -> None:
        self.window_.settings.set(match_post=on)

    def _save_party(self) -> None:
        text = self.party.text()
        problem = party_problem(text)
        self._show_match_problem(problem)
        if problem:
            return
        code = normalize_party(text)
        self.party.setText(code)
        if code != self.window_.settings["party_code"]:
            self.window_.settings.set(party_code=code)

    def _test_webhook(self) -> None:
        url = self.webhook.text().strip()
        self.test.setEnabled(False)
        self.webhook_status.setText("Checking the link.")
        self.webhook_status.show()
        threading.Thread(
            target=lambda: self.webhook_result.emit(*check_webhook(url)), daemon=True
        ).start()

    def _show_webhook_result(self, ok: bool, message: str) -> None:
        self.test.setEnabled(True)
        color = MINT if ok else EMBER
        self.webhook_status.setText(f'<span style="color:{color}">{message}</span>')

    def show_score(self, score: float) -> None:
        self.meter.set_score(score)
        seen = score >= self.window_.settings["match_threshold"]
        self.score_text.setText(f"Match {score:.2f}, needs {self.meter.threshold:.2f}" + (". Prompt seen." if seen else ""))

    def clear_score(self, text: str) -> None:
        self.meter.set_score(0)
        self.score_text.setText(text)


class FortniteStatsPage(QWidget):
    result_ready = Signal(object, str)

    METRICS = (
        ("wins", "Wins"),
        ("winRate", "Win rate"),
        ("kd", "K/D"),
        ("kills", "Eliminations"),
    )

    def __init__(self, window: "MainWindow"):
        super().__init__()
        self.window_ = window
        settings = window.settings
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll, layout = scroll_page()
        outer.addWidget(scroll)

        layout.addWidget(label("Fortnite stats", "heading"))
        layout.addWidget(label(
            "Look up Battle Royale lifetime or current-season stats. Fortnite-API.com is an independent "
            "service, not an Epic Games API. You provide its key and a public player name; this app does "
            "not sign in to Epic.",
            "muted", wrap=True,
        ))

        form = QFrame()
        form.setObjectName("statCard")
        fields = QGridLayout(form)
        fields.setContentsMargins(18, 16, 18, 16)
        fields.setHorizontalSpacing(12)
        fields.setVerticalSpacing(10)
        fields.addWidget(label("Fortnite-API key", "small"), 0, 0)
        self.api_key = QLineEdit(settings["fortnite_api_key"])
        self.api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key.setPlaceholderText("Paste your API key; it stays in this app's local settings")
        fields.addWidget(self.api_key, 0, 1, 1, 2)
        api_link = QPushButton("Get API key")
        api_link.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://dash.fortnite-api.com/account")))
        fields.addWidget(api_link, 0, 3)

        fields.addWidget(label("Player name", "small"), 1, 0)
        self.account_name = QLineEdit(settings["fortnite_account_name"])
        self.account_name.setPlaceholderText("Fortnite display name")
        fields.addWidget(self.account_name, 1, 1)
        fields.addWidget(label("Platform", "small"), 1, 2)
        self.account_type = QComboBox()
        for text, value in (("Epic", "epic"), ("PlayStation", "psn"), ("Xbox", "xbl")):
            self.account_type.addItem(text, value)
        self._set_combo_data(self.account_type, settings["fortnite_account_type"])
        fields.addWidget(self.account_type, 1, 3)

        fields.addWidget(label("Stats period", "small"), 2, 0)
        self.time_window = QComboBox()
        self.time_window.addItem("Lifetime", "lifetime")
        self.time_window.addItem("Current season", "season")
        self._set_combo_data(self.time_window, settings["fortnite_stats_window"])
        fields.addWidget(self.time_window, 2, 1)
        self.refresh = QPushButton("Refresh stats")
        self.refresh.setObjectName("primary")
        self.refresh.clicked.connect(self._fetch)
        fields.addWidget(self.refresh, 2, 3)
        layout.addWidget(form)

        self.share = QCheckBox("Share my stats with the group")
        self.share.setToolTip("Sends your overall lifetime and season numbers to your group's Discord channel.")
        self.share.setChecked(bool(settings["share_fortnite"]))
        self.share.toggled.connect(self._share_toggled)
        layout.addWidget(self.share)
        layout.addWidget(label(
            "Sends your overall lifetime and current-season wins, eliminations, matches, K/D and time played to "
            "your group's Discord channel (the same one as your chest counts), where they show on the "
            "Leaderboards tab. Your API key and Epic name are never sent. It needs your player name and webhook "
            "set up in Setup, and refreshes every few hours while the app is open.", "muted", wrap=True,
        ))

        self.status = label("Enter your key and a player name, then select Refresh stats.", "small", wrap=True)
        layout.addWidget(self.status)
        self.profile_title = label("No stats loaded yet", "subheading")
        layout.addWidget(self.profile_title)

        layout.addWidget(label("Overall", "subheading"))
        self.overall_values = self._add_metric_cards(layout, 4)

        layout.addWidget(label("By game mode", "subheading"))
        self.mode_values = {}
        mode_grid = QGridLayout()
        mode_grid.setHorizontalSpacing(12)
        mode_grid.setVerticalSpacing(12)
        for column, (mode, title) in enumerate((("solo", "Solo"), ("duo", "Duos"), ("squad", "Squads"))):
            self.mode_values[mode] = self._add_mode_card(mode_grid, column, title)
        layout.addLayout(mode_grid)
        layout.addStretch(1)

        self.result_ready.connect(self._show_result)
        cached = settings["fortnite_stats_cache"]
        if isinstance(cached, dict) and cached.get("account"):
            self._render_stats(cached, cached=True)

    @staticmethod
    def _set_combo_data(combo: QComboBox, value: str) -> None:
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)

    def _add_metric_cards(self, layout: QVBoxLayout, columns: int) -> dict[str, QLabel]:
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)
        values = {}
        for index, (key, title) in enumerate(self.METRICS):
            card = QFrame()
            card.setObjectName("statCard")
            box = QVBoxLayout(card)
            box.setContentsMargins(16, 12, 16, 12)
            box.setSpacing(4)
            box.addWidget(label(title, "cardTitle"))
            value = label("—", "sessionCount")
            box.addWidget(value)
            grid.addWidget(card, index // columns, index % columns)
            values[key] = value
        layout.addLayout(grid)
        return values

    def _add_mode_card(self, grid: QGridLayout, column: int, title: str) -> dict[str, QLabel]:
        card = QFrame()
        card.setObjectName("statCard")
        box = QVBoxLayout(card)
        box.setContentsMargins(16, 12, 16, 12)
        box.setSpacing(6)
        box.addWidget(label(title, "subheading"))
        values = {}
        for key, caption in (("wins", "Wins"), ("winRate", "Win rate"), ("kd", "K/D")):
            row = QHBoxLayout()
            row.addWidget(label(caption, "muted"))
            row.addStretch(1)
            value = label("—", "small")
            row.addWidget(value)
            box.addLayout(row)
            values[key] = value
        grid.addWidget(card, 0, column)
        return values

    def _share_toggled(self, on: bool) -> None:
        self.window_.settings.set(share_fortnite=on)
        if on:
            self.window_.share_fortnite_stats()

    def _fetch(self) -> None:
        key = self.api_key.text().strip()
        name = self.account_name.text().strip()
        account_type = self.account_type.currentData()
        time_window = self.time_window.currentData()
        self.window_.settings.set(
            fortnite_api_key=key,
            fortnite_account_name=name,
            fortnite_account_type=account_type,
            fortnite_stats_window=time_window,
        )
        self.status.setText("Fetching stats…")
        self.refresh.setEnabled(False)

        def request() -> None:
            try:
                result = fetch_stats(key, name, account_type, time_window)
            except FortniteStatsError as error:
                self.result_ready.emit(None, str(error))
            except Exception as error:
                log.warning("Fortnite stats lookup failed: %s", error.__class__.__name__)
                self.result_ready.emit(None, "The stats lookup failed unexpectedly. Please try again.")
            else:
                self.result_ready.emit(result, "")

        threading.Thread(target=request, name="fortnite-stats", daemon=True).start()

    def _show_result(self, result: object, error: str) -> None:
        self.refresh.setEnabled(True)
        if error:
            self.status.setText(error)
            return
        if not isinstance(result, dict):
            self.status.setText("The stats service returned no usable stats.")
            return
        self.window_.settings.set(fortnite_stats_cache=result)
        self._render_stats(result, cached=False)

    def _render_stats(self, result: dict, cached: bool) -> None:
        account = result.get("account") or {}
        stats = result.get("stats") or {}
        overall = stats.get("overall") or {}
        self.profile_title.setText(f"{account.get('name', 'Player')} · {result.get('time_window', 'lifetime').title()}")
        for key, _title in self.METRICS:
            self.overall_values[key].setText(self._format_stat(key, overall.get(key)))
        for mode, values in self.mode_values.items():
            row = stats.get(mode) or {}
            for key, value in values.items():
                value.setText(self._format_stat(key, row.get(key)))
        self.status.setText("Showing saved stats." if cached else f"Updated {datetime.now():%Y-%m-%d %H:%M}.")

    @staticmethod
    def _format_stat(key: str, value) -> str:
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            return "—"
        if key == "winRate":
            return f"{value:.1f}%"
        if key == "kd":
            return f"{value:.2f}"
        return f"{int(value):,}"


class GroupPage(QWidget):
    def __init__(self, window: "MainWindow"):
        super().__init__()
        self.window_ = window
        settings = window.settings
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll, layout = scroll_page()
        outer.addWidget(scroll)

        header = QHBoxLayout()
        header.addWidget(label("Leaderboards", "heading"))
        header.addStretch(1)
        self.group_total = label("", "muted")
        header.addWidget(self.group_total, 0, Qt.AlignmentFlag.AlignBottom)
        layout.addLayout(header)

        self.board_data: dict[str, list[dict]] = {}
        self.fortnite_data: dict[str, list[dict]] = {}
        pick = QHBoxLayout()
        self.period_box = QComboBox()
        for key, text in boards.PERIODS:
            self.period_box.addItem(text, key)
        self.category_box = QComboBox()
        for key, text in boards.CATEGORIES:
            self.category_box.addItem(text, key)
        for box in (self.period_box, self.category_box):
            box.activated.connect(lambda _: self.render())
            pick.addWidget(box, 1)
        layout.addLayout(pick)

        self.board = QVBoxLayout()
        self.board.setSpacing(2)
        layout.addLayout(self.board)
        self.glance_title = label("Everyone at a glance", "subheading")
        layout.addWidget(self.glance_title)
        self.glance = QGridLayout()
        self.glance.setHorizontalSpacing(14)
        self.glance.setVerticalSpacing(4)
        layout.addLayout(self.glance)
        self.sync_row = QWidget()
        sync = QHBoxLayout(self.sync_row)
        sync.setContentsMargins(0, 6, 0, 0)
        self.sync_text = label("", "muted", wrap=True)
        sync.addWidget(self.sync_text, 1)
        self.sync_button = QPushButton("Sync my total")
        self.sync_button.setToolTip("Post the difference so the leaderboard matches your total.")
        self.sync_button.clicked.connect(self.sync_now)
        sync.addWidget(self.sync_button)
        self.sync_row.hide()
        layout.addWidget(self.sync_row)
        share = QHBoxLayout()
        share.addWidget(label(
            "Match stats (best match, average, opened and broken, treasures) are sent as each match ends. "
            "To include matches you played before this version, share your match history once.", "muted", wrap=True,
        ), 1)
        self.share_button = QPushButton("Share my match history")
        self.share_button.clicked.connect(self.share_history)
        share.addWidget(self.share_button)
        layout.addLayout(share)
        layout.addSpacing(14)

        bot_row = QHBoxLayout()
        self.disclosure = QPushButton()
        self.disclosure.setObjectName("disclosure")
        self.disclosure.clicked.connect(lambda: self._show_connection(not self.connection.isVisible()))
        bot_row.addWidget(self.disclosure)
        bot_row.addStretch(1)
        self.pill = Pill()
        self.pill.show_state(ASH, "Bot off")
        bot_row.addWidget(self.pill)
        layout.addLayout(bot_row)

        self.connection = QWidget()
        section = QVBoxLayout(self.connection)
        section.setContentsMargins(0, 4, 0, 0)
        section.setSpacing(8)
        section.addWidget(label(
            "One person in your group runs the bot, and everyone else can skip this. It keeps the "
            "leaderboard and answers /chests and /leaderboard in Discord. If it's off, it catches up "
            "the next time it starts.",
            "muted", wrap=True,
        ))
        section.addWidget(label("Bot token", "small"))
        self.token = QLineEdit(settings["bot_token"])
        self.token.setEchoMode(QLineEdit.EchoMode.Password)
        self.token.setPlaceholderText("From the Discord Developer Portal, on the Bot page")
        self.token.editingFinished.connect(self._save)
        section.addWidget(self.token)
        section.addWidget(label("Channel ID", "small"))
        self.channel = QLineEdit(settings["channel_id"])
        self.channel.setPlaceholderText("Right-click the channel in Discord, then Copy Channel ID")
        self.channel.editingFinished.connect(self._save)
        section.addWidget(self.channel)
        section.addWidget(label("Match reports channel ID (optional)", "small"))
        self.match_channel = QLineEdit(settings["match_channel_id"])
        self.match_channel.setPlaceholderText("The channel your match reports webhook posts to")
        self.match_channel.editingFinished.connect(self._save)
        section.addWidget(self.match_channel)
        section.addWidget(label(
            "With this set, the bot posts a group game report in that channel when teammates using the "
            "same party code finish a match. It waits 3 minutes for the rest of the team.",
            "muted", wrap=True,
        ))
        self.auto = QCheckBox("Start the bot when the app opens")
        self.auto.setChecked(settings["run_bot"])
        self.auto.toggled.connect(lambda on: settings.set(run_bot=on))
        section.addWidget(self.auto)
        row = QHBoxLayout()
        self.toggle = QPushButton("Start bot")
        self.toggle.setObjectName("primary")
        self.toggle.clicked.connect(window.toggle_bot)
        row.addWidget(self.toggle)
        portal = QPushButton("Open Developer Portal")
        portal.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl("https://discord.com/developers/applications"))
        )
        row.addWidget(portal)
        row.addStretch(1)
        section.addLayout(row)
        self.message = label("", "small", wrap=True)
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        section.addWidget(self.message)
        layout.addWidget(self.connection)
        layout.addStretch(1)
        self._show_connection(not settings["bot_token"])

    def _show_connection(self, visible: bool) -> None:
        self.connection.setVisible(visible)
        self.disclosure.setText(("Hide" if visible else "Show") + " bot connection")

    def _save(self) -> None:
        self.window_.settings.set(
            bot_token=self.token.text().strip(), channel_id=self.channel.text().strip(),
            match_channel_id=self.match_channel.text().strip(),
        )

    def show_board(self, data: dict[str, list[dict]], total: int, fortnite: dict[str, list[dict]] | None = None) -> None:
        """New numbers from the bot's database: match stats per period, and Fortnite stats per window."""
        self.board_data = data
        self.fortnite_data = fortnite or {}
        self.group_total.setText(f"{total:,} chests between you" if total else "")
        self.render()
        self.update_sync()

    def render(self) -> None:
        period = self.period_box.currentData()
        category = self.category_box.currentData()
        rows = boards.rows_for(category, period, self.board_data.get(period, []), self.fortnite_data)
        ranked = boards.rank(rows, category)
        me = self.window_.settings["player_name"].strip().lower()
        clear_layout(self.board)
        if not ranked:
            note = ""
            if boards.is_fortnite(category):
                note = (" Fortnite stats cover this season and all time, and appear when players turn on "
                        "\"Share my stats with the group\" in their Fortnite Stats tab.") if period == "week" else (
                        " They appear when players turn on \"Share my stats with the group\" in their "
                        "Fortnite Stats tab. K/D and win rate need "
                        f"{boards.MIN_FORTNITE_MATCHES} matches.")
            elif category == "average":
                note = f" Averages need {boards.MIN_MATCHES_FOR_AVERAGE} matches."
            elif period != "all" and category != "chests":
                note = " Match stats come from each player's app (version 1.9.0 or newer)."
            self.board.addWidget(label(
                "Nothing here yet. The player running the bot sees the numbers once anyone in the group "
                "finishes a match." + note, "muted", wrap=True,
            ))
        top = boards.value(ranked[0], category) if ranked else 0
        for number, row in enumerate(ranked, 1):
            self.board.addWidget(LeaderRow(
                number, row["name"], boards.value(row, category), top, row["name"].lower() == me,
                boards.shown(row, category),
            ))
        self._render_glance(rows, category, me)

    GLANCE = (("matches", "Matches"), ("chests", "Chests"), ("best", "Best"), ("average", "Avg"),
              ("opened", "Opened"), ("broken", "Broken"), ("treasures", "Treasures"))
    GLANCE_FORTNITE = (("fn_wins", "Wins"), ("fn_winrate", "Win rate"), ("fn_kd", "K/D"),
                       ("fn_kills", "Eliminations"), ("fn_matches", "Matches"))

    def _render_glance(self, rows: list[dict], category: str, me: str) -> None:
        """A small table so everyone's numbers can be compared side by side."""
        clear_layout(self.glance)
        shown_rows = sorted(rows, key=lambda r: (-boards.value(r, category), r["name"].lower()))[:10]
        self.glance_title.setVisible(bool(shown_rows))
        if not shown_rows:
            return
        columns = self.GLANCE_FORTNITE if boards.is_fortnite(category) else self.GLANCE
        self.glance.addWidget(label("", "small"), 0, 0)
        for column, (_, title) in enumerate(columns, 1):
            head = label(title, "small")
            head.setAlignment(Qt.AlignmentFlag.AlignRight)
            self.glance.addWidget(head, 0, column)
        for line, row in enumerate(shown_rows, 1):
            mine = row["name"].lower() == me
            self.glance.addWidget(label(row["name"] + (" (you)" if mine else ""), "" if mine else "small"), line, 0)
            for column, (key, _) in enumerate(columns, 1):
                cell = label(boards.shown(row, key) if key != "average" or row["matches"] else "-", "" if mine else "small")
                cell.setAlignment(Qt.AlignmentFlag.AlignRight)
                self.glance.addWidget(cell, line, column)
        self.glance.setColumnStretch(0, 1)

    def update_sync(self) -> None:
        """Offer to bring your leaderboard number in line with your total (edits, imports and past replays)."""
        gap = self.window_.group_gap()
        self.sync_row.setVisible(bool(gap))
        if gap:
            direction = "short" if gap > 0 else "too high"
            self.sync_text.setText(
                f"Your total is {self.window_.stats.total:,}, but the leaderboard has you {abs(gap):,} {direction}."
            )

    def share_history(self) -> None:
        sent = self.window_.share_match_history()
        self.share_button.setText("Shared" if sent else "Nothing to share")
        QTimer.singleShot(2500, lambda: self.share_button.setText("Share my match history"))

    def sync_now(self) -> None:
        gap = self.window_.sync_group_total()
        if gap:
            self.sync_row.hide()
            self.sync_text.setText("")


def clear_layout(layout) -> None:
    """Remove every widget from a layout right away (deleteLater alone leaves them drawn until the next event)."""
    while layout.count():
        widget = layout.takeAt(0).widget()
        if widget is not None:
            widget.hide()
            widget.setParent(None)
            widget.deleteLater()


class DayChart(QWidget):
    """Bars of chests per day."""

    def __init__(self):
        super().__init__()
        self.days: list[tuple] = []
        self.setMinimumHeight(150)

    def set_days(self, days: list[tuple]) -> None:
        self.days = days
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.days:
            return
        top = max((n for _, n in self.days), default=0) or 1
        width = self.width() / len(self.days)
        base = self.height() - 18
        for index, (day, count) in enumerate(self.days):
            height = (base - 16) * count / top
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(GOLD))
            painter.drawRoundedRect(QRect(round(index * width + 4), round(base - height), max(2, round(width - 8)), max(1, round(height))), 3, 3)
            painter.setPen(QColor(BONE))
            painter.drawText(QRect(round(index * width), round(base - height) - 16, round(width), 14), Qt.AlignmentFlag.AlignCenter, str(count) if count else "")
            painter.setPen(QColor(ASH))
            painter.drawText(QRect(round(index * width), base + 2, round(width), 14), Qt.AlignmentFlag.AlignCenter, str(day.day))


class ShareCardDialog(QDialog):
    """Makes a picture of your week (or month, or season) to save, copy or post to Discord."""

    posted = Signal(bool, str)

    def __init__(self, window: "MainWindow"):
        super().__init__(window)
        self.window_ = window
        self.png = b""
        self.setWindowTitle("Share card")
        self.setMinimumWidth(640)
        box = QVBoxLayout(self)
        box.addWidget(label("Share card", "heading"))
        row = QHBoxLayout()
        row.addWidget(label("Period", "small"))
        self.period = QComboBox()
        for key, text in sharecard.PERIODS:
            self.period.addItem(text, key)
        self.period.activated.connect(lambda _: self.make())
        row.addWidget(self.period)
        row.addStretch(1)
        box.addLayout(row)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box.addWidget(self.preview)
        self.status = label("", "small", wrap=True)
        box.addWidget(self.status)
        buttons = QHBoxLayout()
        self.copy_button = QPushButton("Copy picture")
        self.copy_button.clicked.connect(self.copy)
        self.save_button = QPushButton("Save as PNG...")
        self.save_button.clicked.connect(self.save)
        self.post_button = QPushButton("Post to Discord")
        self.post_button.setObjectName("primary")
        self.post_button.clicked.connect(self.post)
        for button in (self.copy_button, self.save_button, self.post_button):
            buttons.addWidget(button)
        buttons.addStretch(1)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        box.addLayout(buttons)
        self.posted.connect(self._posted)
        self.make()

    def webhook(self) -> str:
        """Match posts go to the match channel when there is one, otherwise the main channel."""
        s = self.window_.settings
        return s["match_webhook_url"] or s["webhook_url"]

    def make(self) -> None:
        w = self.window_
        card = sharecard.collect(
            w.matches.history, self.period.currentData(), date.today(), w.settings["season_start"],
            w.settings["player_name"], goals.clean_goal(w.settings["daily_goal"]), w.stats.today,
        )
        self.png = sharecard_render.to_png(card)
        image = QImage.fromData(self.png)
        self.preview.setPixmap(QPixmap.fromImage(image).scaledToWidth(600, Qt.TransformationMode.SmoothTransformation))
        self.post_button.setEnabled(bool(self.webhook()))
        self.post_button.setToolTip("" if self.webhook() else "Add a Discord webhook in Setup first.")
        self.status.setText("")

    def copy(self) -> None:
        QGuiApplication.clipboard().setImage(QImage.fromData(self.png))
        self.status.setText("Copied. Paste it into Discord with Ctrl+V.")

    def save(self) -> None:
        name, _ = QFileDialog.getSaveFileName(
            self, "Save share card", str(Path.home() / "chest-tracker-card.png"), "PNG picture (*.png)"
        )
        if not name:
            return
        try:
            Path(name).write_bytes(self.png)
        except OSError as error:
            self.status.setText(f"Couldn't save the picture: {error.strerror or error.__class__.__name__}")
            return
        self.status.setText("Saved.")

    def post(self) -> None:
        url, player, png = self.webhook(), self.window_.settings["player_name"], self.png
        self.post_button.setEnabled(False)
        self.status.setText("Posting...")

        def work() -> None:
            self.posted.emit(*post_image(url, player, png, "chest-tracker-card.png"))

        threading.Thread(target=work, daemon=True, name="share-card").start()

    def _posted(self, ok: bool, message: str) -> None:
        self.status.setText(message)
        self.post_button.setEnabled(bool(self.webhook()))


class ReportPage(QWidget):
    PAGE = 10  # matches shown at a time

    def __init__(self, window: "MainWindow"):
        super().__init__()
        self.window_ = window
        self.shown = self.PAGE
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll, layout = scroll_page()
        outer.addWidget(scroll)
        head = QHBoxLayout()
        head.addWidget(label("Report", "heading"), 1)
        self.open_button = QPushButton("Open as a web page")
        self.open_button.setToolTip("Saves report.html in the app's data folder and opens it in your browser.")
        self.open_button.clicked.connect(window.open_report)
        head.addWidget(self.open_button)
        self.card_button = QPushButton("Share card...")
        self.card_button.setToolTip("Make a picture of your week to post in Discord.")
        self.card_button.clicked.connect(window.open_share_card)
        head.addWidget(self.card_button)
        layout.addLayout(head)
        self.tiles = QHBoxLayout()
        layout.addLayout(self.tiles)
        layout.addWidget(label("Chests per day", "subheading"))
        self.chart = DayChart()
        layout.addWidget(self.chart)
        layout.addWidget(label("By chest type", "subheading"))
        self.kinds = QVBoxLayout()
        layout.addLayout(self.kinds)
        layout.addWidget(label("Latest matches", "subheading"))
        self.latest = QListWidget()
        self.latest.setObjectName("activityList")
        self.latest.setToolTip("Click a match for its details.")
        self.latest.itemClicked.connect(self.show_details)
        layout.addWidget(self.latest)
        self.more = QPushButton("Show 10 more")
        self.more.clicked.connect(self.show_more)
        layout.addWidget(self.more)
        layout.addStretch(1)

    def show_more(self) -> None:
        self.shown += self.PAGE
        self.refresh()

    def show_details(self, item) -> None:
        match = item.data(Qt.ItemDataRole.UserRole)
        if match:
            QMessageBox.information(self, "Match details", report.match_details(match, self.window_.settings["clock_format"]))

    def refresh(self) -> None:
        window = self.window_
        data = report.build(window.matches.history, window.stats.total, window.stats.session)
        clear_layout(self.tiles)
        for value, name in (
            (f"{data.total:,}", "chests in total"), (f"{data.session:,}", "this session"),
            (f"{data.match_count:,}", "matches"), (f"{data.average:.1f}", "per match"), (f"{data.best:,}", "best match"),
        ):
            card = QFrame()
            card.setObjectName("statCard")
            inner = QVBoxLayout(card)
            inner.setContentsMargins(14, 10, 14, 10)
            inner.addWidget(label(value, "bigNumber"))
            inner.addWidget(label(name, "muted"))
            self.tiles.addWidget(card)
        self.chart.set_days(data.days)
        clear_layout(self.kinds)
        for name, count in data.kinds or [("Nothing yet", 0)]:
            self.kinds.addWidget(label(f"{name}: {count:,}" if count else name, "small"))
        self.latest.clear()
        clock = window.settings["clock_format"]
        for m in data.latest[: self.shown]:
            row = QListWidgetItem(report.match_line(m, clock))
            row.setData(Qt.ItemDataRole.UserRole, m)
            self.latest.addItem(row)
        if not data.latest:
            self.latest.addItem("No finished matches yet")
        self.more.setVisible(len(data.latest) > self.shown)
        self.latest.setMinimumHeight(min(self.shown, max(1, len(data.latest))) * 26 + 12)


class SettingsPage(QWidget):
    def __init__(self, window: "MainWindow"):
        super().__init__()
        self.window_ = window
        settings = window.settings
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll, layout = scroll_page()
        outer.addWidget(scroll)
        layout.addWidget(label("Settings", "heading"))

        layout.addWidget(label("Replays", "subheading"))
        layout.addWidget(label(
            "Where Fortnite keeps its replay files. Leave it on the default unless you moved them.", "muted", wrap=True,
        ))
        row = QHBoxLayout()
        self.replay_folder = QLineEdit(settings["replay_folder"])
        self.replay_folder.setPlaceholderText(str(replays.default_replay_folder()))
        self.replay_folder.editingFinished.connect(self.save_folder)
        row.addWidget(self.replay_folder, 1)
        browse = QPushButton("Browse...")
        browse.clicked.connect(self.browse)
        row.addWidget(browse)
        default = QPushButton("Use default")
        default.clicked.connect(self.use_default)
        row.addWidget(default)
        layout.addLayout(row)

        layout.addSpacing(8)
        layout.addWidget(label("Goals", "subheading"))
        layout.addWidget(label(
            "Set a target for each day and for each match. Progress shows on the Tracker tab and on the overlay. "
            "Leave a goal at 0 for none.", "muted", wrap=True,
        ))
        goals_row = QHBoxLayout()
        self.day_goal_box = QSpinBox()
        self.match_goal_box = QSpinBox()
        for box, key, text in ((self.day_goal_box, "daily_goal", "Chests per day"),
                               (self.match_goal_box, "match_goal", "Chests per match")):
            box.setRange(0, goals.MAX_GOAL)
            box.setValue(goals.clean_goal(settings[key]))
            box.setSpecialValueText("None")
            box.valueChanged.connect(lambda value, k=key: self.save_goal(k, value))
            goals_row.addWidget(label(text, "small"))
            goals_row.addWidget(box)
            goals_row.addSpacing(14)
        goals_row.addStretch(1)
        layout.addLayout(goals_row)
        self.goal_sound = QCheckBox("Play a double chime when I reach a goal")
        self.goal_sound.setChecked(bool(settings["goal_sound"]))
        self.goal_sound.toggled.connect(lambda on: window.settings.set(goal_sound=on))
        layout.addWidget(self.goal_sound)

        layout.addSpacing(8)
        layout.addWidget(label("Clock", "subheading"))
        self.clock = QComboBox()
        for value, name in timefmt.CLOCKS:
            self.clock.addItem(name, value)
        self.clock.setCurrentIndex(max(0, self.clock.findData(settings["clock_format"])))
        self.clock.currentIndexChanged.connect(self.save_clock)
        layout.addWidget(self.clock)

        layout.addSpacing(8)
        layout.addWidget(label("Window", "subheading"))
        self.tray = QCheckBox("Minimize to the system tray instead of the taskbar")
        self.tray.setChecked(bool(settings["minimize_to_tray"]))
        self.tray.toggled.connect(lambda on: window.settings.set(minimize_to_tray=on))
        layout.addWidget(self.tray)
        exe = updater.running_exe()
        self.startup = QCheckBox("Start with Windows, minimized to the tray")
        self.startup.setEnabled(startup.supported(exe))
        self.startup.setChecked(startup.is_enabled())
        self.startup.toggled.connect(self.save_startup)
        layout.addWidget(self.startup)
        self.startup_note = label(
            "" if startup.supported(exe) else "Only available in the installed Chest-Tracker.exe on Windows.",
            "muted", wrap=True,
        )
        layout.addWidget(self.startup_note)

        layout.addSpacing(8)
        layout.addWidget(label("Messages", "subheading"))
        self.notices_box = QCheckBox("Show short messages from the developer (for example about a Fortnite update)")
        self.notices_box.setChecked(bool(settings["show_notices"]))
        self.notices_box.toggled.connect(self.save_notices)
        layout.addWidget(self.notices_box)

        layout.addSpacing(8)
        layout.addWidget(label("Backup", "subheading"))
        layout.addWidget(label(
            "Saves your total, match history and list of changes in one file (not your Discord settings). "
            "A backup is also made automatically once a day and the last week is kept.", "muted", wrap=True,
        ))
        self.auto_backup = QCheckBox("Back up automatically")
        self.auto_backup.setChecked(bool(settings["auto_backup"]))
        self.auto_backup.toggled.connect(lambda on: window.settings.set(auto_backup=on))
        layout.addWidget(self.auto_backup)
        backup_row = QHBoxLayout()
        save_backup = QPushButton("Back up now...")
        save_backup.clicked.connect(self.back_up_now)
        backup_row.addWidget(save_backup)
        restore = QPushButton("Restore from a backup...")
        restore.clicked.connect(self.restore)
        backup_row.addWidget(restore)
        backup_row.addStretch(1)
        layout.addLayout(backup_row)
        self.backup_status = label("", "small", wrap=True)
        layout.addWidget(self.backup_status)

        layout.addSpacing(8)
        layout.addWidget(label("Files", "subheading"))
        folder = QPushButton("Open the data folder")
        folder.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(window.folder))))
        layout.addWidget(folder)
        layout.addStretch(1)

    def save_notices(self, on: bool) -> None:
        self.window_.settings.set(show_notices=on)
        self.window_._refresh_notice()

    def back_up_now(self) -> None:
        suggested = backup.backups_folder(self.window_.folder) / f"chest-tracker-backup-{datetime.now():%Y-%m-%d}.json"
        chosen, _ = QFileDialog.getSaveFileName(self, "Save a backup", str(suggested), "Backup (*.json)")
        if not chosen:
            return
        try:
            backup.write(self.window_.folder, Path(chosen))
        except OSError as error:
            self.backup_status.setText(f"The backup couldn't be saved: {error}")
            return
        self.backup_status.setText(f"Saved to {chosen}")

    def restore(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(
            self, "Choose a backup", str(backup.backups_folder(self.window_.folder)), "Backup (*.json)")
        if not chosen:
            return
        try:
            summary = backup.describe(backup.read(Path(chosen)))
        except backup.BadBackup as error:
            self.backup_status.setText(str(error))
            return
        answer = QMessageBox.question(
            self, "Restore a backup",
            f"{summary}\n\nThis replaces your current total, match history and list of changes. Your current data "
            "is saved first, so you can go back.\n\nRestore it?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        problem = self.window_.restore_backup(Path(chosen))
        self.backup_status.setText(problem or "Restored. Your previous data was saved in the backups folder.")

    def save_folder(self) -> None:
        self.window_.settings.set(replay_folder=self.replay_folder.text().strip())
        self.window_._poll_replays()
        self.window_._show_replay_status()

    def browse(self) -> None:
        start = self.replay_folder.text().strip() or str(replays.default_replay_folder())
        chosen = QFileDialog.getExistingDirectory(self, "Fortnite replay folder", start)
        if chosen:
            self.replay_folder.setText(chosen)
            self.save_folder()

    def use_default(self) -> None:
        self.replay_folder.setText("")
        self.save_folder()

    def save_goal(self, key: str, value: int) -> None:
        self.window_.settings.set(**{key: value})
        self.window_._show_goals()

    def save_clock(self) -> None:
        self.window_.settings.set(clock_format=self.clock.currentData())
        self.window_.tracker.clock_format = self.clock.currentData()
        self.window_.report.refresh()

    def save_startup(self, on: bool) -> None:
        done = startup.set_enabled(on, updater.running_exe())
        if not done:
            self.startup.blockSignals(True)
            self.startup.setChecked(not on)
            self.startup.blockSignals(False)
            self.startup_note.setText("Windows wouldn't let the app change this.")
            return
        self.window_.settings.set(start_with_windows=on)
        self.startup_note.setText("")


class MapView(QWidget):
    """Draws the chest map: a soft gold glow wherever chests were searched, over a grid or over a map picture.

    With a picture, drag to move the dots and scroll to resize them until they match the picture."""

    placed = Signal(float, float, float)  # scale, dx, dy after the person drags or scrolls

    def __init__(self):
        super().__init__()
        self.points: list[tuple[int, int]] = []
        self.tags: list[tuple | None] = []  # (chest type, broken) for each point, or None
        self.mode = "heat"
        self.key: list[tuple[str, str]] = []
        self.picture: QPixmap | None = None
        self.scale, self.dx, self.dy = heatmap.DEFAULT_SCALE, 0.5, 0.5
        self._drag: QPointF | None = None
        self.setMinimumSize(360, 360)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_points(self, points: list[tuple[int, int]], tags: list | None = None, mode: str = "heat",
                   key: list | None = None) -> None:
        self.points = points
        self.tags = tags if tags is not None and len(tags) == len(points) else [None] * len(points)
        self.mode = mode
        self.key = key or []
        self.update()

    def set_picture(self, picture: QPixmap | None) -> None:
        self.picture = picture if picture is not None and not picture.isNull() else None
        self.setCursor(Qt.CursorShape.OpenHandCursor if self.picture else Qt.CursorShape.ArrowCursor)
        self.update()

    def set_placement(self, scale: float, dx: float, dy: float) -> None:
        self.scale, self.dx, self.dy = scale, dx, dy
        self.update()

    def _picture_box(self) -> QRectF:
        """Where the picture is drawn: as large as fits, keeping its shape."""
        ratio = self.picture.height() / self.picture.width()
        width = min(self.width() - 2, (self.height() - 2) / ratio)
        return QRectF((self.width() - width) / 2, (self.height() - width * ratio) / 2, width, width * ratio)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if self.picture is not None:
            self._paint_on_picture(painter)
        else:
            self._paint_grid(painter)

    def _glow(self, painter: QPainter, centre: QPointF, radius: float, tag: tuple | None = None) -> None:
        if self.mode == "heat":
            colour = QColor(255, 80, 60)
        elif self.mode == "type":
            colour = QColor(heatmap.kind_colour(tag[0] if tag else None))
        else:
            known = tag is not None and tag[1] is not None
            colour = QColor(heatmap.UNKNOWN_COLOUR if not known else (heatmap.BROKEN_COLOUR if tag[1] else heatmap.OPENED_COLOUR))
        glow = QRadialGradient(centre, radius)
        glow.setColorAt(0.0, QColor(colour.red(), colour.green(), colour.blue(), 170 if self.mode == "heat" else 90))
        glow.setColorAt(1.0, QColor(colour.red(), colour.green(), colour.blue(), 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(centre, radius, radius)
        if self.mode == "heat":
            painter.setBrush(QColor(255, 255, 255))
            painter.drawEllipse(centre, 2.0, 2.0)
        else:
            painter.setPen(QPen(QColor(0, 0, 0, 160), 1))
            painter.setBrush(colour)
            painter.drawEllipse(centre, 3.2, 3.2)

    def _paint_key(self, painter: QPainter, box: QRectF) -> None:
        """A small key for the colours, in the picture's bottom-right corner."""
        if not self.key:
            return
        painter.setFont(QFont(self.font().family(), 9))
        y = box.bottom() - 12 - 16 * (len(self.key) - 1)
        for name, colour in self.key:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 150))
            painter.drawRoundedRect(QRectF(box.right() - 160, y - 11, 150, 16), 4, 4)
            painter.setBrush(QColor(colour))
            painter.drawEllipse(QPointF(box.right() - 150, y - 3), 4, 4)
            painter.setPen(QColor(BONE))
            painter.drawText(QPointF(box.right() - 140, y), name)
            y += 16

    def _paint_on_picture(self, painter: QPainter) -> None:
        box = self._picture_box()
        painter.drawPixmap(box, self.picture, QRectF(self.picture.rect()))
        painter.setClipRect(box)
        for point, tag in zip(self.points, self.tags):
            u, v = heatmap.place(point, self.scale, self.dx, self.dy)
            self._glow(painter, QPointF(box.left() + u * box.width(), box.top() + v * box.width()), max(8.0, box.width() * 0.012), tag)
        painter.setClipping(False)
        self._paint_key(painter, box)
        painter.setPen(QColor(BONE))
        painter.setFont(QFont(self.font().family(), 9))
        painter.drawText(QPointF(box.left() + 10, box.bottom() - 10),
                         "Drag to move the dots, scroll to resize them (Shift for finer), arrow keys to nudge")

    def _paint_grid(self, painter: QPainter) -> None:
        side = min(self.width(), self.height()) - 2
        box = QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)
        painter.setPen(QPen(QColor(LINE), 1))
        painter.setBrush(QColor(DUSK))
        painter.drawRoundedRect(box, 10, 10)
        left, top, size = heatmap.frame(self.points)
        scale = side / size
        step = heatmap.grid_step(size)
        painter.setFont(QFont(self.font().family(), 8))
        painter.setPen(QPen(QColor(LINE), 1))
        for gx in range(-(-left // step) * step, left + size + 1, step):
            x = box.left() + (gx - left) * scale
            painter.drawLine(QPointF(x, box.top() + 6), QPointF(x, box.bottom() - 6))
        for gy in range(-(-top // step) * step, top + size + 1, step):
            y = box.top() + (gy - top) * scale
            painter.drawLine(QPointF(box.left() + 6, y), QPointF(box.right() - 6, y))
        for (px, py), tag in zip(self.points, self.tags):
            self._glow(painter, QPointF(box.left() + (px - left) * scale, box.top() + (py - top) * scale), max(7.0, side * 0.018), tag)
        self._paint_key(painter, box)
        bar_length = step * scale
        painter.setPen(QPen(QColor(BONE), 2))
        y = box.bottom() - 16
        painter.drawLine(QPointF(box.left() + 14, y), QPointF(box.left() + 14 + bar_length, y))
        painter.setPen(QColor(ASH))
        painter.drawText(QPointF(box.left() + 14, y - 6), heatmap.km(step))

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self.picture is not None and event.button() == Qt.MouseButton.LeftButton:
            self._drag = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag is not None and self.picture is not None:
            width = self._picture_box().width()
            self.dx += (event.position().x() - self._drag.x()) / width
            self.dy += (event.position().y() - self._drag.y()) / width
            self._drag = event.position()
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._drag is not None:
            self._drag = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            self.placed.emit(self.scale, self.dx, self.dy)

    def wheelEvent(self, event: QWheelEvent) -> None:
        if self.picture is None:
            return
        box = self._picture_box()
        at = ((event.position().x() - box.left()) / box.width(), (event.position().y() - box.top()) / box.width())
        fine = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        factor = heatmap.wheel_factor(event.angleDelta().y(), fine)
        self.scale, self.dx, self.dy = heatmap.zoom_about(self.scale, self.dx, self.dy, at, factor)
        self.update()
        self.placed.emit(self.scale, self.dx, self.dy)

    def resize_by(self, factor: float) -> None:
        """Resize the dots about the middle of the picture (the + and - buttons)."""
        if self.picture is None:
            return
        ratio = self.picture.height() / self.picture.width()
        self.scale, self.dx, self.dy = heatmap.zoom_about(self.scale, self.dx, self.dy, (0.5, 0.5 * ratio), factor)
        self.update()
        self.placed.emit(self.scale, self.dx, self.dy)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Arrow keys move the dots a pixel at a time (five with Shift)."""
        steps = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
        if self.picture is None or event.key() not in steps:
            super().keyPressEvent(event)
            return
        pixels = 5 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1
        width = self._picture_box().width()
        self.dx += steps[event.key()][0] * pixels / width
        self.dy += steps[event.key()][1] * pixels / width
        self.update()
        self.placed.emit(self.scale, self.dx, self.dy)


class MapPage(QWidget):
    """Where on the island you've been searching chests, from your replays."""

    def __init__(self, window: "MainWindow"):
        super().__init__()
        self.window_ = window
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.addWidget(label("Chest map", "heading"))
        layout.addWidget(label(
            "Where you stood each time you searched a chest, from your replays. Brighter means more chests. Only "
            "matches counted from a replay have positions; use Count my past replays (Edit total) to add older ones. "
            "Replays don't include the island's picture: choose a picture of the map, then drag and scroll the dots "
            "until they line up (use Turn and Mirror if they're the wrong way round). It's remembered.",
            "muted", wrap=True,
        ))
        row = QHBoxLayout()
        self.period = QComboBox()
        for key, text in heatmap.PERIODS:
            self.period.addItem(text, key)
        self.period.activated.connect(lambda _: self.refresh())
        row.addWidget(self.period)
        self.match_box = QComboBox()
        self.match_box.activated.connect(lambda _: self.refresh())
        self.match_box.hide()
        row.addWidget(self.match_box)
        self.turn = QPushButton("Turn")
        self.turn.setToolTip("Turn the dots a quarter turn.")
        self.turn.clicked.connect(self.rotate)
        row.addWidget(self.turn)
        self.mirror = QCheckBox("Mirror")
        self.mirror.setChecked(bool(window.settings["map_mirror"]))
        self.mirror.toggled.connect(self.set_mirror)
        row.addWidget(self.mirror)
        self.choose = QPushButton("Map picture...")
        self.choose.setToolTip("Pick a picture of the map (a screenshot of the in-game map works).")
        self.choose.clicked.connect(self.choose_picture)
        row.addWidget(self.choose)
        self.reset = QPushButton("Reset position")
        self.reset.setToolTip("Put the dots back in the middle of the picture.")
        self.reset.clicked.connect(self.reset_placement)
        row.addWidget(self.reset)
        row.addStretch(1)
        self.count = label("", "muted")
        row.addWidget(self.count)
        layout.addLayout(row)
        fit = QHBoxLayout()
        fit.addWidget(label("Dots size", "muted"))
        self.smaller = QPushButton("\u2212")
        self.smaller.setToolTip("Make the dots a little smaller.")
        self.smaller.clicked.connect(lambda: self.view.resize_by(1 / heatmap.BUTTON_STEP))
        fit.addWidget(self.smaller)
        self.larger = QPushButton("+")
        self.larger.setToolTip("Make the dots a little larger.")
        self.larger.clicked.connect(lambda: self.view.resize_by(heatmap.BUTTON_STEP))
        fit.addWidget(self.larger)
        self.width_box = QDoubleSpinBox()
        self.width_box.setDecimals(3)
        self.width_box.setRange(0.5, 50.0)
        self.width_box.setSingleStep(0.01)
        self.width_box.setSuffix(" km across the picture")
        self.width_box.setToolTip("How many kilometres the whole picture shows. Type a number to set the size exactly.")
        self.width_box.valueChanged.connect(self.set_width)
        fit.addWidget(self.width_box)
        self.save_default = QPushButton("Save as this picture's default")
        self.save_default.setToolTip("Reset position will come back to this alignment.")
        self.save_default.clicked.connect(self.save_as_default)
        fit.addWidget(self.save_default)
        fit.addStretch(1)
        layout.addLayout(fit)
        extra = QHBoxLayout()
        extra.addWidget(label("Show", "muted"))
        self.source = QComboBox()
        self.source.addItem("My chests", "mine")
        self.source.addItem("Group", "group")
        self.source.activated.connect(lambda _: self.refresh())
        extra.addWidget(self.source)
        extra.addWidget(label("Colour by", "muted"))
        self.colour = QComboBox()
        for key, text in heatmap.MODES:
            self.colour.addItem(text, key)
        self.colour.setCurrentIndex(max(0, self.colour.findData(window.settings["map_colour"])))
        self.colour.activated.connect(self.set_colour)
        extra.addWidget(self.colour)
        self.share = QCheckBox("Share my chest positions with the group")
        self.share.setToolTip("Sends where you searched chests to your group's Discord channel, for the group map. "
                              "Needs your webhook and player name. You can turn it off any time.")
        self.share.setChecked(bool(window.settings["share_map"]))
        self.share.toggled.connect(self.set_share)
        extra.addWidget(self.share)
        extra.addStretch(1)
        layout.addLayout(extra)
        self.group_rows: list[tuple] = []
        self.areas = label("", "muted", wrap=True)
        layout.addWidget(self.areas)
        self.view = MapView()
        self.view.placed.connect(self.save_placement)
        layout.addWidget(self.view, 1)
        self.load_picture()

    def picture_path(self) -> Path | None:
        name = str(self.window_.settings["map_image"])
        return Path(name) if name else None

    def load_picture(self) -> None:
        path = self.picture_path()
        picture = QPixmap(str(path)) if path is not None and path.is_file() else None
        self.view.set_picture(picture)
        have = self.view.picture is not None
        for widget in (self.reset, self.smaller, self.larger, self.width_box, self.save_default):
            widget.setEnabled(have)
        settings = self.window_.settings
        self.view.set_placement(float(settings["map_scale"]), float(settings["map_dx"]), float(settings["map_dy"]))
        self.show_width(float(settings["map_scale"]))

    def show_width(self, scale: float) -> None:
        self.width_box.blockSignals(True)
        self.width_box.setValue(heatmap.width_km(scale))
        self.width_box.blockSignals(False)

    def set_width(self, km: float) -> None:
        """Typing a size resizes the dots about the middle of the picture."""
        if self.view.picture is None or km <= 0:
            return
        self.view.resize_by(heatmap.scale_for_width(km) / self.view.scale)

    def save_as_default(self) -> None:
        v = self.view
        self.window_.settings.set(map_default=[v.scale, v.dx, v.dy])

    def choose_picture(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(self, "Choose a map picture", "", "Pictures (*.png *.jpg *.jpeg *.webp)")
        if not chosen:
            return
        self.set_picture_file(Path(chosen))

    def set_picture_file(self, source: Path) -> bool:
        """Keep a copy of the picture with the app's data, so it still works if the original moves."""
        picture = QPixmap(str(source))
        if picture.isNull():
            QMessageBox.warning(self, "Map picture", "That file couldn't be opened as a picture.")
            return False
        folder = self.window_.settings.path.parent
        target = folder / ("map-picture" + source.suffix.lower())
        try:
            shutil.copyfile(source, target)
        except (OSError, shutil.SameFileError):
            target = source
        self.window_.settings.set(map_image=str(target), map_default=[])
        self.load_picture()
        self.reset_placement()
        return True

    def reset_placement(self) -> None:
        if self.view.picture is None:
            return
        aspect = self.view.picture.height() / self.view.picture.width()
        saved = self.window_.settings["map_default"]
        if isinstance(saved, list) and len(saved) == 3 and all(isinstance(n, (int, float)) for n in saved):
            scale, dx, dy = (float(n) for n in saved)
        else:
            scale, dx, dy = heatmap.fit_to_picture(self.view.points, aspect)
        self.view.set_placement(scale, dx, dy)
        self.save_placement(scale, dx, dy)

    def save_placement(self, scale: float, dx: float, dy: float) -> None:
        self.window_.settings.set(map_scale=scale, map_dx=dx, map_dy=dy)
        self.show_width(scale)

    def rotate(self) -> None:
        self.window_.settings.set(map_rotation=(int(self.window_.settings["map_rotation"]) + 1) % 4)
        self.refresh()

    def set_mirror(self, on: bool) -> None:
        self.window_.settings.set(map_mirror=on)
        self.refresh()

    def set_colour(self, _index: int = 0) -> None:
        self.window_.settings.set(map_colour=self.colour.currentData())
        self.refresh()

    def set_share(self, on: bool) -> None:
        self.window_.settings.set(share_map=on)
        if on:
            self.window_.share_map_history()

    def set_group(self, rows: list[tuple]) -> None:
        """The group's shared positions, from the bot's database."""
        self.group_rows = rows
        if self.source.currentData() == "group":
            self.refresh()

    def refresh(self) -> None:
        w = self.window_
        group = self.source.currentData() == "group"
        self.colour.setEnabled(not group)
        self.match_box.setVisible(False)
        if group:
            period = self.period.currentData()
            found, players = heatmap.group_spots(self.group_rows, period if period in ("week", "season") else "all",
                                                 datetime.now(), w.settings["season_start"])
            areas = heatmap.top_areas(found)
            self.areas.setText("Most searched: " + " · ".join(f"{name} ({count})" for name, count in areas) if areas else "")
            turned = [heatmap.orient(p, int(w.settings["map_rotation"]), bool(w.settings["map_mirror"])) for p in found]
            self.view.set_points(turned)
            who = f"{players} player{'' if players == 1 else 's'}"
            self.count.setText(f"{len(found):,} chests from {who}" if found else
                               "No shared positions yet. Group members turn on sharing on this tab.")
            return
        single = self.period.currentData() == "match"
        if single:
            wanted = self.match_box.currentData()
            options = heatmap.choices(w.matches.history)
            self.match_box.blockSignals(True)
            self.match_box.clear()
            for start, text in options:
                self.match_box.addItem(text, start)
            index = self.match_box.findData(wanted)
            self.match_box.setCurrentIndex(max(0, index))
            self.match_box.blockSignals(False)
        self.match_box.setVisible(single)
        items = heatmap.details(w.matches.history, self.period.currentData(), datetime.now(), w.settings["season_start"],
                                self.match_box.currentData() or "")
        found = [(x, y) for x, y, _kind, _broken in items]
        areas = heatmap.top_areas(found)
        self.areas.setText("Most searched: " + " · ".join(f"{name} ({count})" for name, count in areas) if areas else "")
        turned = [heatmap.orient(p, int(w.settings["map_rotation"]), bool(w.settings["map_mirror"])) for p in found]
        mode = self.colour.currentData()
        key = heatmap.legend(mode, [kind for _x, _y, kind, _b in items])
        self.view.set_points(turned, [(kind, broken) for _x, _y, kind, broken in items], mode, key)
        self.count.setText(f"{len(found):,} chests shown" if found else "No positions yet")


class TreasuresPage(QWidget):
    def __init__(self, window: "MainWindow"):
        super().__init__()
        self.window_ = window
        self.shown_finds = 10
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll, layout = scroll_page()
        outer.addWidget(scroll)
        layout.addWidget(label("Treasures", "heading"))
        layout.addWidget(label(
            "Golden chests and their prizes during the Treasure Hunters hunt. Treasures are read from the replay "
            "after each match; anything the replays missed can be ticked off by hand.", "muted", wrap=True,
        ))
        self.tiles = QHBoxLayout()
        layout.addLayout(self.tiles)
        week_row = QHBoxLayout()
        self.week_title = label("", "subheading")
        week_row.addWidget(self.week_title, 1)
        self.week_box = QComboBox()
        self.week_box.setToolTip("Look at an earlier week.")
        self.week_box.activated.connect(lambda _: self.refresh())
        week_row.addWidget(self.week_box)
        layout.addLayout(week_row)
        self.week_note = label(
            "Tick a prize you got that the replays didn't show (prizes found in a replay are ticked for you).",
            "muted", wrap=True,
        )
        layout.addWidget(self.week_note)
        self.week = QVBoxLayout()
        layout.addLayout(self.week)
        layout.addWidget(label("Your chances", "subheading"))
        self.chances_note = label("", "muted", wrap=True)
        layout.addWidget(self.chances_note)
        self.chances = QVBoxLayout()
        layout.addLayout(self.chances)
        layout.addWidget(label("Treasure Hours", "subheading"))
        self.hours = QVBoxLayout()
        layout.addLayout(self.hours)
        layout.addWidget(label("Latest finds", "subheading"))
        self.latest = QListWidget()
        self.latest.setObjectName("activityList")
        layout.addWidget(self.latest)
        self.more = QPushButton("Show 10 more")
        self.more.clicked.connect(self.show_more)
        layout.addWidget(self.more)
        self.credit = label("", "muted", wrap=True)
        layout.addWidget(self.credit)
        layout.addStretch(1)

    def tick(self, prize_id: str, on: bool) -> None:
        self.window_.treasure_marks.set(prize_id, on)
        QTimer.singleShot(0, self.refresh)  # after this click has finished, since refreshing rebuilds the boxes

    def show_more(self) -> None:
        self.shown_finds += 10
        self.refresh()

    def refresh(self) -> None:
        window = self.window_
        content = window.content_store.content
        history = window.matches.history
        now = datetime.now(timezone.utc)
        clock = window.settings["clock_format"]
        all_finds = treasures.finds(history)
        marks = self.window_.treasure_marks
        weeks = treasures.started_weeks(content, now)
        numbers = [w.number for w in weeks]
        if numbers != [self.week_box.itemData(i) for i in range(self.week_box.count())]:
            keep = self.week_box.currentData()
            self.week_box.blockSignals(True)
            self.week_box.clear()
            for index, w in enumerate(weeks):
                self.week_box.addItem(f"Week {w.number}" + (" (this week)" if index == 0 and w.end > now else ""), w.number)
            self.week_box.setCurrentIndex(max(0, self.week_box.findData(keep)))
            self.week_box.blockSignals(False)
        week = next((w for w in weeks if w.number == self.week_box.currentData()), None) or content.shown_week(now)

        clear_layout(self.tiles)
        collection = treasures.collection(content, all_finds, week)
        found_now = [(p, n, marks.is_marked(p.id)) for p, n in collection]
        got = sum(1 for _, n, marked in found_now if n or marked)
        shop = sum(max(n, 1 if marked else 0) for p, n, marked in found_now if p.kind == "pirate-shop")
        for value, name in (
            (f"{treasures.total_found(content, all_finds, set(marks.found)):,}", "treasures found"),
            (f"{got} of {len(collection)}" if collection else "-", f"prizes found, week {week.number}" if week else "prizes found"),
            (f"{shop:,}", "Pirate Shop Access"),
        ):
            card = QFrame()
            card.setObjectName("statCard")
            inner = QVBoxLayout(card)
            inner.setContentsMargins(14, 10, 14, 10)
            inner.addWidget(label(value, "bigNumber"))
            inner.addWidget(label(name, "muted"))
            self.tiles.addWidget(card)

        self.week_title.setText(f"Week {week.number}: {week.title}" if week else "This week")
        clear_layout(self.week)
        for prize, count, marked in found_now:
            kind = "" if prize.kind == "pirate-shop" else f" ({treasures.kind_name(prize.kind)})"
            text = prize.name + kind + (f" x{count}" if count > 1 else "") + (" - found in a replay" if count else "")
            box = QCheckBox(text.replace("&", "&&"))  # a lone & would turn the next letter into a shortcut
            box.setChecked(bool(count or marked))
            box.setEnabled(not count)  # a replay already proves it
            box.toggled.connect(lambda on, pid=prize.id: self.tick(pid, on))
            self.week.addWidget(box)
        if not collection:
            self.week.addWidget(label("No hunt data available.", "small"))
        elif week and not week.prizes:
            self.week.addWidget(label("This week's prizes haven't been announced in the data yet.", "small"))

        clear_layout(self.chances)
        rows = treasures.chances(content, history, now, week)
        replay_chests = sum(1 for m in history if m.get("chest_times"))
        self.chances_note.setText(
            "Chance of finding each kind of prize at least once with the chests you opened, counting the boosted "
            "odds during Treasure Hours. Weekly prizes use this week's chests; the rest use the whole hunt."
            + ("" if replay_chests else " Chests counted from the screen only have a match time, so they count at the normal odds.")
        )
        for row in rows:
            self.chances.addWidget(label(
                f"{treasures.kind_name(row.odds.kind)}: 1 in {row.odds.one_in:,} per chest. "
                f"{row.chests:,} chests, {treasures.percent(row.at_least_once)} chance so far "
                f"(about {row.expected:.2f} expected)", "small",
            ))
        clear_layout(self.hours)
        upcoming = [h for h in content.hours if h.end > now][:6]
        for h in upcoming:
            start, end = h.start.astimezone().replace(tzinfo=None), h.end.astimezone().replace(tzinfo=None)
            boosts = ", ".join(f"{treasures.kind_name(k)} x{b:g}" for k, b in h.boosts.items())
            state = "now" if h.start <= now else ("confirmed" if h.confirmed else "expected, not announced yet")
            self.hours.addWidget(label(
                f"{timefmt.format_stamp(start, clock)} to {timefmt.format_time(end, clock)} ({state}): {boosts}", "small",
            ))
        if not upcoming:
            self.hours.addWidget(label("No Treasure Hours listed.", "small"))

        self.latest.clear()
        for f in all_finds[: self.shown_finds]:
            moment = (f.when or f.match_start).astimezone().replace(tzinfo=None)
            self.latest.addItem(f"{timefmt.format_stamp(moment, clock)}: {f.name}")
        if not all_finds:
            self.latest.addItem("No treasures found yet")
        self.latest.setMinimumHeight(min(self.shown_finds, max(1, len(all_finds))) * 26 + 12)
        self.more.setVisible(len(all_finds) > self.shown_finds)
        self.credit.setText(
            f"Hunt data: revision {content.revision} of ChestCounter's content.json (LED-N, MIT), "
            "refreshed from GitHub every couple of hours."
            + (f" Odds: {content.odds_source}" if content.odds_source else "")
            + (f" Treasure Hours: {content.hours_source}" if content.hours_source else "")
        )


class MainWindow(QMainWindow):
    chest = Signal(int, str)
    map_found = Signal(object)  # what the map locator saw, from its thread
    fortnite_lines = Signal(object)
    attempt = Signal(str)
    engine_state = Signal(str)
    match_score = Signal(float)
    delivery = Signal(bool, str)
    bot_status = Signal(str, str)
    pause_pressed = Signal()
    new_match_pressed = Signal()
    match_ended = Signal()
    update_checked = Signal(object, bool)  # the result, and whether the person asked
    update_progress = Signal(float)
    update_ready = Signal(object, object)  # the release and its downloaded file
    update_failed = Signal(str)
    content_refreshed = Signal()
    notices_changed = Signal()
    replay_read = Signal(object, object)  # the folder/file being read and its result

    def __init__(self, folder: Path, icon: QIcon):
        super().__init__()
        self.folder = folder
        self.templates_dir = folder / "templates"
        self.settings = Settings(folder)
        self.stats = Stats(folder)
        self.matches = MatchLog(folder / "matches.json")
        self.adjustments = Adjustments(folder / "adjustments.json")
        self.treasure_marks = TreasureMarks(folder / "treasure_marks.json")
        self.recap = RecapDetector.load_bundled()  # None: matches are then ended with the key or button
        self.engine: WatchEngine | None = None
        self.bot: BotRunner | None = None
        self.paused = False
        self.delivery_ok = True
        self.current_state = "off"
        self.leaderboard_seen = None
        self._board_state = None
        self.chime = Chime()
        self.box_filter = load_bundled()  # skips ammo and fruit boxes; None keeps counting everything
        self.overlay = ChestOverlay()
        self.overlay.set_scale(self.settings["overlay_scale"])
        self.overlay.set_opacity(self.settings["overlay_opacity"])
        self.overlay.set_count(self.stats.total)
        self.overlay.set_match(self.matches.current)
        self.overlay.set_match_visible(self.settings["overlay_show_match"])
        self.overlay.set_last_visible(self.settings["overlay_show_last"])
        self.overlay.set_hour_visible(self.settings["overlay_show_hour"])
        self.overlay.position_saved.connect(self._save_overlay_position)
        self._overlay_positioning = False
        self._overlay_screen = None
        self.map_layer = MapOverlay()
        self._map_locator = ingame.MapLocator()
        self._map_on = False  # the person has turned the dots on with the key
        self._map_edge = None
        self._map_busy = False
        self._map_found = None  # (matrix, factor, screen) of the last successful look
        self._map_seen = 0.0
        self._map_asked = 0.0

        self.setWindowTitle("Chest Tracker")
        self.setWindowIcon(icon)
        self.resize(1160, 780)
        self.setMinimumSize(920, 650)
        self.setStyleSheet(STYLE)

        root = QWidget()
        self.setCentralWidget(root)
        rows = QVBoxLayout(root)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(0)

        topbar = QFrame()
        topbar.setObjectName("topbar")
        top = QHBoxLayout(topbar)
        top.setContentsMargins(20, 0, 20, 0)
        top.setSpacing(4)
        logo = QLabel()
        logo.setPixmap(icon.pixmap(28, 28))
        top.addWidget(logo)
        top.addSpacing(6)
        self.brand = label("Chest Tracker", "brand")
        top.addWidget(self.brand)
        top.addSpacing(14)

        self.stack = QStackedWidget()
        self.tracker = TrackerPage(self)
        self.setup = SetupPage(self)
        self.group = GroupPage(self)
        self.fortnite_stats = FortniteStatsPage(self)
        self.content_store = content.ContentStore(folder)
        self._update_hour()
        self.report = ReportPage(self)
        self.treasures_page = TreasuresPage(self)
        self.map_page = MapPage(self)
        self.settings_page = SettingsPage(self)
        self.nav = QButtonGroup(self)
        for index, (name, page) in enumerate(
            (("Tracker", self.tracker), ("Setup", self.setup), ("Leaderboards", self.group),
             ("Fortnite Stats", self.fortnite_stats), ("Report", self.report), ("Settings", self.settings_page),
             ("Treasures", self.treasures_page), ("Map", self.map_page))
        ):
            self.stack.addWidget(page)
            button = QPushButton(name)
            button.setObjectName("tab")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            self.nav.addButton(button, index)
            top.addWidget(button)
        self.nav.idClicked.connect(self.stack.setCurrentIndex)
        self.stack.currentChanged.connect(self._page_shown)
        self.nav.button(0).setChecked(True)
        top.addStretch(1)
        self.pill = Pill()
        top.addWidget(self.pill)
        rows.addWidget(topbar)
        self.banner = QFrame()
        self.banner.setObjectName("updateBanner")
        banner_row = QHBoxLayout(self.banner)
        banner_row.setContentsMargins(20, 8, 20, 8)
        self.banner_text = label("", "", wrap=True)
        banner_row.addWidget(self.banner_text, 1)
        self.banner_notes = QPushButton("What's new")
        self.banner_notes.clicked.connect(self.show_update_notes)
        banner_row.addWidget(self.banner_notes)
        self.banner_install = QPushButton("Install and restart")
        self.banner_install.setObjectName("primary")
        self.banner_install.clicked.connect(self.install_update)
        banner_row.addWidget(self.banner_install)
        self.banner_later = QPushButton("Later")
        self.banner_later.clicked.connect(self.banner.hide)
        banner_row.addWidget(self.banner_later)
        self.banner.hide()
        rows.addWidget(self.banner)
        self.notice_banner = QFrame()
        self.notice_banner.setObjectName("updateBanner")
        notice_row = QHBoxLayout(self.notice_banner)
        notice_row.setContentsMargins(20, 8, 20, 8)
        self.notice_text = label("", "", wrap=True)
        notice_row.addWidget(self.notice_text, 1)
        self.notice_dismiss = QPushButton("Dismiss")
        self.notice_dismiss.clicked.connect(self.dismiss_notice)
        notice_row.addWidget(self.notice_dismiss)
        self.notice_banner.hide()
        rows.addWidget(self.notice_banner)
        rows.addWidget(self.stack, 1)

        self.chest.connect(self.record_chest)
        self.attempt.connect(self._on_attempt)
        self.pause_pressed.connect(self.toggle_pause)
        self.new_match_pressed.connect(lambda: self.finish_match("key"))
        self.match_ended.connect(lambda: self.finish_match("recap"))
        self.engine_state.connect(self.set_state)
        self.match_score.connect(self.setup.show_score)
        self.delivery.connect(self._on_delivery)
        self.bot_status.connect(self._on_bot_status)
        self.update_checked.connect(self._on_update_checked)
        self.update_progress.connect(self._on_update_progress)
        self.update_ready.connect(self._on_update_ready)
        self.update_failed.connect(self._on_update_failed)
        self.found_update = None
        self.installing = False
        self._closing = threading.Event()
        self.content_refreshed.connect(lambda: (self.treasures_page.refresh(), self._update_hour()))
        self.notices_changed.connect(self._refresh_notice)
        self.hour_timer = QTimer(self)
        self.hour_timer.timeout.connect(self._update_hour)
        self.hour_timer.start(30_000)
        self.notice_feed = notices.NoticeFeed()
        self.replay_misses = 0  # matches in a row whose replay couldn't be read
        self.miss_reason = "unreadable"
        self._waiting_for_replays: list[tuple[datetime, dict | None]] = []
        self._watched_replays = replays.ReplayFolder(self._replay_folder(), self.matches.started or datetime.now())
        self._reading_replay: tuple[replays.ReplayFolder, replays.ReplayFile] | None = None
        self._latest_replay: replays.ReplayCount | None = None
        self._replay_may_be_incomplete = bool(self.matches.history
                                             and self.matches.history[-1].get("vehicle_loot_unexplained", 0) >= 3)
        self.health_dismissed = False
        self._shown_notice: str | None = None
        QTimer.singleShot(20_000, self.run_auto_backup)
        self.backup_timer = QTimer(self)
        self.backup_timer.timeout.connect(self.run_auto_backup)
        self.backup_timer.start(6 * 3600 * 1000)
        QTimer.singleShot(45_000, self.share_fortnite_stats)
        self.fortnite_timer = QTimer(self)
        self.fortnite_timer.timeout.connect(self.share_fortnite_stats)
        self.fortnite_timer.start(6 * 3600 * 1000)
        self.fortnite_lines.connect(self._post_fortnite_lines)
        QTimer.singleShot(6000, self.refresh_content)
        self.content_timer = QTimer(self)
        self.content_timer.timeout.connect(self.refresh_content)
        self.content_timer.start(2 * 3600 * 1000)
        self.replay_read.connect(self._on_replay_read)
        self.replay_timer = QTimer(self)
        self.replay_timer.timeout.connect(self._poll_replays)
        self.replay_timer.start(replays.POLL_INTERVAL_MS)
        QTimer.singleShot(0, self._poll_replays)

        self.sender = Sender(
            self.settings["webhook_url"], self.settings["player_name"],
            folder / "pending.json", self.delivery.emit,
        )
        threading.Thread(target=self.sender.run_forever, daemon=True).start()
        self.poster = MatchPoster(
            self.settings["match_webhook_url"], self.settings["player_name"],
            folder / "pending_matches.json", self.delivery.emit,
        )
        threading.Thread(target=self.poster.run_forever, daemon=True).start()
        if self.poster.queue:
            self.poster.wake.set()
        self.stats_poster = StatsPoster(
            self.settings["webhook_url"], self.settings["player_name"],
            folder / "pending_stats.json", self.delivery.emit,
        )
        threading.Thread(target=self.stats_poster.run_forever, daemon=True).start()
        if self.stats_poster.queue:
            self.stats_poster.wake.set()
        if self.sender.pending:
            self.sender.wake.set()

        self._build_tray(icon)
        self._show_stats()
        self.tracker.stage.set_count(self.stats.total)
        self.restart_engine()
        if self.settings["run_bot"] and self.bot_ready():
            self.toggle_bot()

        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(self._refresh)
        self.refresh_timer.start(5000)
        self.overlay_timer = QTimer(self)
        self.overlay_timer.timeout.connect(self._sync_overlay)
        self.overlay_timer.start(200)
        self.map_found.connect(self._on_map_found)
        self.map_timer = QTimer(self)
        self.map_timer.timeout.connect(self._sync_map)
        self.map_timer.start(120)
        self._refresh()
        self._sync_overlay()
        self.update_timer = QTimer(self)
        self.update_timer.timeout.connect(lambda: self.check_for_updates(manual=False))
        self.auto_timer = QTimer(self)
        self.auto_timer.timeout.connect(self._try_auto_install)
        self.schedule_update_checks()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        dark_title_bar(self)

    def _build_tray(self, icon: QIcon) -> None:
        self.tray = QSystemTrayIcon(icon, self)
        menu = QMenu()
        show = QAction("Open Chest Tracker", menu)
        show.triggered.connect(self.bring_to_front)
        menu.addAction(show)
        self.tray_pause = QAction("Pause", menu)
        self.tray_pause.triggered.connect(self.toggle_pause)
        menu.addAction(self.tray_pause)
        menu.addSeparator()
        leave = QAction("Quit", menu)
        leave.triggered.connect(self.quit_app)
        menu.addAction(leave)
        self.tray_menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda reason: self.bring_to_front()
            if reason == QSystemTrayIcon.ActivationReason.Trigger else None
        )
        self.tray.show()

    # --- updates ---

    def schedule_update_checks(self) -> None:
        """Checks soon after start and then every few hours, unless the person turned checking off."""
        self.update_timer.stop()
        if self.settings["update_mode"] == "off":
            return
        self.update_timer.start(UPDATE_CHECK_HOURS * 3600 * 1000)
        QTimer.singleShot(8000, self._first_update_check)

    def _first_update_check(self) -> None:
        if self.settings["update_mode"] != "off":
            self.check_for_updates(manual=False)

    def check_for_updates(self, manual: bool) -> None:
        if self.installing:
            return
        if manual:
            self.setup.update_check.setEnabled(False)
            self.setup.show_update_status("Checking\u2026")
        threading.Thread(
            target=lambda: self.update_checked.emit(updater.check_latest(), manual), daemon=True, name="update-check"
        ).start()

    def _on_update_checked(self, result, manual: bool) -> None:
        self.setup.update_check.setEnabled(True)
        if result.status == "error":
            log.info("Update check failed: %s", result.message)
            if manual:
                self.setup.show_update_status(result.message, problem=True)
            return
        if result.status == "current":
            if manual:
                self.setup.show_update_status(f"You're up to date (version {VERSION}).")
            return
        release = result.release
        self.found_update = release
        self.setup.show_update_status(f"Version {release.version} is available.")
        log.info("Update available: %s", release.version)
        self.banner_text.setText(f"<b>Version {release.version}</b> is available. You have {VERSION}.")
        self.banner_install.setEnabled(True)
        self.banner_install.setText("Install and restart")
        self.banner.show()
        if self.settings["update_mode"] == "auto" and not self.auto_timer.isActive():
            self.auto_timer.start(30_000)
            self._try_auto_install()

    def show_update_notes(self) -> None:
        release = self.found_update
        if release:
            QMessageBox.information(self, f"What's new in {release.version}", release.notes or "No notes for this release.")

    def update_is_safe(self) -> bool:
        """An automatic install waits for a quiet moment: no match with chests, and Fortnite not in front."""
        return (self.matches.current == 0 and not self._waiting_for_replays and self._reading_replay is None
                and not fortnite_focused() and not self.installing)

    def _try_auto_install(self) -> None:
        if self.settings["update_mode"] != "auto" or self.found_update is None or updater.running_exe() is None:
            self.auto_timer.stop()  # not automatic, or running from source: nothing to replace
            return
        if self.update_is_safe():
            self.auto_timer.stop()
            self.install_update()

    def install_update(self) -> None:
        release = self.found_update
        if release is None or self.installing:
            return
        exe = updater.running_exe()
        if exe is None:
            QDesktopServices.openUrl(QUrl(release.page))  # from source: the release page is the way
            return
        self.installing = True
        self.banner_install.setEnabled(False)
        self.banner_text.setText(f"Downloading version {release.version}\u2026")
        self.banner.show()
        target = exe.with_name(exe.name + ".new")

        def work() -> None:
            try:
                updater.download_update(release, target, on_progress=self.update_progress.emit)
            except updater.UpdateError as error:
                self.update_failed.emit(str(error))
                return
            except Exception as error:  # nothing unexpected should leave the banner stuck
                log.warning("Update download failed: %s", error)
                self.update_failed.emit("The update couldn't be downloaded.")
                return
            self.update_ready.emit(release, target)

        threading.Thread(target=work, daemon=True, name="update-download").start()

    def _on_update_progress(self, fraction: float) -> None:
        if self.installing and self.found_update:
            self.banner_text.setText(f"Downloading version {self.found_update.version}\u2026 {round(fraction * 100)}%")

    def _on_update_failed(self, message: str) -> None:
        self.installing = False
        log.warning("Update failed: %s", message)
        self.banner_install.setEnabled(True)
        self.banner_install.setText("Try again")
        self.banner_text.setText(f"<span style='color:{EMBER}'>{message}</span>")
        self.banner.show()
        self.setup.show_update_status(message, problem=True)

    def _on_update_ready(self, release, downloaded) -> None:
        exe = updater.running_exe()
        try:
            updater.install_update(exe, downloaded)
        except updater.UpdateError as error:
            self._on_update_failed(str(error))
            return
        log.info("Updated to %s, restarting", release.version)
        try:
            updater.relaunch(exe)
        except OSError as error:
            log.error("Couldn't start the new version: %s", error)
        self.quit_app()

    def finish_match(self, how: str) -> None:
        """Close the current match (end screen seen, new-match key or button) and start the next."""
        ended = datetime.now()
        record = self.matches.finish(ended) if self.matches.current else None
        self.overlay.set_match(0)
        self._show_stats()
        if record is not None:
            log.info("Match finished (%s): %d live chests", how, record["chests"])
            self.tracker.log(f"Match finished with {record['chests']} live openings", GOLD)

        scanner = self._replay_scanner()
        if scanner is None:
            if record is not None:
                self._post_match(record["chests"])
                self._share_match(record)
            elif how != "recap":
                self.tracker.log("This match had no live openings", ASH)
            return
        if record is None and (self._waiting_for_replays or (
            self._latest_replay is not None and abs(self._latest_replay.end - ended) <= replays.SLACK
        )):
            return
        self._waiting_for_replays.append((ended, record))
        self._poll_replays()
        self._show_replay_status()

    def _poll_replays(self, now: datetime | None = None) -> None:
        """Look for a finished recording even if Fortnite is minimized or skipped the recap screen."""
        scanner = self._replay_scanner()
        if self._closing.is_set() or self.paused or scanner is None:
            return
        now = now or datetime.now()
        watch = self._watched_replays
        if watch.path != self._replay_folder():
            watch = self._watched_replays = replays.ReplayFolder(self._replay_folder(), now)
        if self._reading_replay is not None:
            return
        replay = watch.next_file()
        if replay is None:
            waiting = []
            for ended, record in self._waiting_for_replays:
                if now - ended >= replays.GIVE_UP_AFTER:
                    reason = "folder" if not watch.path.is_dir() else "unreadable" if watch.unreadable or watch.writing else "none"
                    self._on_replay_counted(record, replays.Miss(reason))
                else:
                    waiting.append((ended, record))
            self._waiting_for_replays = waiting
            self._show_replay_status()
            return

        request = self._reading_replay = (watch, replay)
        self._show_replay_status()

        def work() -> None:
            found = None
            try:
                found = next(iter(replays.run_scan(scanner, [replay.path])), None)
            except Exception:
                log.exception("Reading the replay failed")
            if not self._closing.is_set():
                self.replay_read.emit(request, found)

        threading.Thread(target=work, daemon=True, name="replay-read").start()

    @Slot(object, object)
    def _on_replay_read(self, request: tuple[replays.ReplayFolder, replays.ReplayFile], found: replays.ReplayCount | None) -> None:
        if self._reading_replay != request:
            return
        self._reading_replay = None
        watch, replay = request
        watch.finish(replay, found is not None)
        if (found is not None and watch is self._watched_replays and self.settings["replay_count"]
                and (found.end + replays.SLACK).timestamp() >= watch.since):
            self._waiting_for_replays = [
                (ended, record) for ended, record in self._waiting_for_replays
                if not (abs(ended - found.end) <= replays.SLACK and (
                    record is None or found.start <= datetime.fromisoformat(record["start"]) <= found.end
                ))
            ]
            self._on_replay_counted(None, found)
        self._show_replay_status()

    def _post_match(self, chests: int) -> None:
        if chests < 1:
            return
        if self.settings["match_post"] and self.settings["match_webhook_url"] and self.settings["player_name"]:
            code = self.settings["party_code"]
            # A hand-edited code the bot couldn't read would turn the post into a plain line.
            self.poster.add(chests, "" if party_problem(code) else normalize_party(code))

    def _stats_line(self, record: dict) -> str | None:
        try:
            start = int(datetime.fromisoformat(record["start"]).timestamp())
            chests = int(record["chests"])
        except (KeyError, TypeError, ValueError):
            return None
        if chests < 1 or chests > protocol.MAX_MATCH_CHESTS:
            return None
        broken = min(chests, max(0, int(record.get("broken") or 0)))
        opened = min(chests, int(record["opened"])) if record.get("opened") is not None else chests - broken
        return protocol.format_match_stats(start, chests, opened, broken, min(50, len(record.get("treasures") or [])))

    def _share_match(self, record: dict) -> None:
        """Send a finished match's numbers to the group's bot, for the leaderboards."""
        if self.settings["webhook_url"] and self.settings["player_name"]:
            line = self._stats_line(record)
            if line:
                self.stats_poster.add_text(line)
        self._share_spots(record)

    def _share_spots(self, record: dict) -> None:
        """If sharing is on, send where a replay-counted match's chests were searched, for the group map."""
        s = self.settings
        if not (s["share_map"] and s["webhook_url"] and s["player_name"] and record.get("chest_spots")):
            return
        try:
            start = int(datetime.fromisoformat(record["start"]).timestamp())
        except (KeyError, ValueError):
            return
        for line in protocol.format_spots(start, record["chest_spots"]):
            self.stats_poster.add_text(line)

    def share_map_history(self) -> int:
        """Send the chest positions of this season's matches (the newest few) to the group. Returns the matches sent."""
        if not (self.settings["webhook_url"] and self.settings["player_name"]):
            return 0
        since = boards.period_start("season", datetime.now(), self.settings["season_start"])
        sent = 0
        for record in self.matches.history[-40:]:
            try:
                if since is not None and datetime.fromisoformat(record["start"]).timestamp() < since:
                    continue
            except (KeyError, ValueError):
                continue
            if record.get("chest_spots"):
                self._share_spots(record)
                sent += 1
        return sent

    def share_match_history(self) -> int:
        """Send the matches since the season began (the newest few hundred). Returns how many were queued."""
        if not (self.settings["webhook_url"] and self.settings["player_name"]):
            return 0
        since = boards.period_start("season", datetime.now(), self.settings["season_start"])
        lines = []
        for record in self.matches.history:
            try:
                if since is not None and datetime.fromisoformat(record["start"]).timestamp() < since:
                    continue
            except (KeyError, ValueError):
                continue
            line = self._stats_line(record)
            if line:
                lines.append(line)
        for line in lines[-StatsPoster.MAX_QUEUE:]:
            self.stats_poster.add_text(line)
        return len(lines[-StatsPoster.MAX_QUEUE:])

    def share_fortnite_stats(self) -> None:
        """If sharing is on, look up your own stats and send the ones that changed to the group."""
        s = self.settings
        if not (s["share_fortnite"] and s["fortnite_api_key"] and s["fortnite_account_name"]
                and s["webhook_url"] and s["player_name"]):
            return
        key, name, kind = s["fortnite_api_key"], s["fortnite_account_name"], s["fortnite_account_type"]

        def work() -> None:
            lines = {}
            for window in ("lifetime", "season"):
                try:
                    overall = fetch_stats(key, name, kind, window)["stats"]["overall"]
                except FortniteStatsError as error:
                    log.info("Couldn't look up %s stats to share: %s", window, error)
                    continue
                except Exception as error:
                    log.warning("Sharing Fortnite stats failed: %s", error.__class__.__name__)
                    continue
                if overall:
                    lines[window] = protocol.format_fortnite_stats(window, overall)
            if lines and not self._closing.is_set():
                self.fortnite_lines.emit(lines)

        threading.Thread(target=work, daemon=True, name="fortnite-share").start()

    def _post_fortnite_lines(self, lines: dict) -> None:
        posted = dict(self.settings["fortnite_posted"])
        sent = 0
        for window, line in lines.items():
            if posted.get(window) != line:  # only when your numbers have changed
                self.stats_poster.add_text(line)
                posted[window] = line
                sent += 1
        if sent:
            self.settings.set(fortnite_posted=posted)
            self.fortnite_stats.status.setText("Shared your stats with the group.")

    def _post_treasures(self, finds: list) -> None:
        """One line per treasure to the match channel, after the match's own post."""
        s = self.settings
        if finds and s["treasure_post"] and s["match_post"] and s["match_webhook_url"] and s["player_name"]:
            for treasure in finds[:5]:
                self.poster.add_text(format_treasure(treasure["name"]))

    def _on_replay_counted(self, record: dict | None, found: replays.ReplayCount | replays.Miss | None) -> None:
        if found is None or isinstance(found, replays.Miss):
            reason = found.reason if found else "unreadable"
            log.info("No readable match replay (%s); keeping the screen count", reason)
            self.tracker.log("Replay unavailable. Live openings kept.", ASH)
            self._replay_missed(reason)
            self._show_replay_status()
            if record is not None:
                self._post_match(record["chests"])
                self._share_match(record)
            return
        self._replay_worked()
        result = self.matches.apply_replay(record, found)
        if result is None:
            return
        updated, change = result
        if self._latest_replay is None or found.end >= self._latest_replay.end:
            self._latest_replay = found
            self._replay_may_be_incomplete = found.vehicle_loot_unexplained >= 3
        if found.note:
            log.info("Replay %s: %s", found.file, found.note)
        log.info("Replay %s: %d chests (%d opened, %d broken), adjustment %+d",
                 found.file, found.chests, found.opened, found.broken, change)
        changed = self.stats.add(change) if change else 0
        if changed:
            self.overlay.set_count(self.stats.total)
            if self.settings["webhook_url"] and self.settings["player_name"]:
                self.sender.add(changed)
            self.tracker.stage.set_count(self.stats.total)
        self.overlay.set_match(self.matches.current)
        self._show_stats()
        self.tracker.log(f"Replay counted {found.opened} opened and {found.broken} broken", GOLD)
        if found.vehicle_loot_unexplained >= 3:
            self.tracker.log("Fortnite's replay may have missed some vehicle breaks", EMBER)
        for treasure in found.treasures:
            self.tracker.log(f"Treasure found: {treasure['name']}", GOLD)
        self._post_match(found.chests)
        self._post_treasures(found.treasures)
        self._share_match(updated)

    def export_match_history(self) -> None:
        name, _ = QFileDialog.getSaveFileName(
            self, "Export match history", str(Path.home() / "chest-tracker-matches.csv"), "CSV file (*.csv)"
        )
        if not name:
            return
        try:
            written = self.matches.export_csv(Path(name))
        except OSError as error:
            QMessageBox.warning(self, "Couldn't save the file", str(error))
            return
        self.tracker.log(f"Exported {written} matches", MINT)

    def set_overlay_match(self, shown: bool) -> None:
        self.settings.set(overlay_show_match=shown)
        self.overlay.set_match_visible(shown)

    def set_overlay_hour(self, shown: bool) -> None:
        self.settings.set(overlay_show_hour=shown)
        self.overlay.set_hour_visible(shown)
        self._update_hour()

    def _update_hour(self) -> None:
        """Keep the overlay's Treasure Hour line current (it only has text during the hunt, near an hour)."""
        text = treasures.hour_status(self.content_store.content, datetime.now(timezone.utc))
        self.overlay.set_hour(text if self.settings["overlay_show_hour"] else "")

    def set_overlay_last(self, shown: bool) -> None:
        self.settings.set(overlay_show_last=shown)
        self.overlay.set_last_visible(shown)

    def share_change(self, amount: int) -> None:
        """Tell the group about a change to the total that didn't come from opening a chest."""
        if amount and self.settings["webhook_url"] and self.settings["player_name"]:
            self.sender.add(amount)

    def group_gap(self) -> int | None:
        """How far your total is from yours on the leaderboard, if this app is the one running the bot."""
        rows = self.leaderboard_seen[0] if self.leaderboard_seen else []
        me = self.settings["player_name"].strip().lower()
        if not me or self.sender.pending:  # nothing to compare, or a post is still on its way
            return None
        mine = next((count for name, count in rows if name.lower() == me), None)
        return None if mine is None else self.stats.total - mine

    def sync_group_total(self) -> int:
        """Post the difference between your total and the leaderboard's. Returns it."""
        gap = self.group_gap() or 0
        self.share_change(gap)
        return gap

    def set_total(self, new_total: int) -> int:
        """Make the lifetime total this number. Returns how much it changed. The change is kept so it can be undone."""
        changed = self.stats.adjust_total(new_total - self.stats.total)
        if changed:
            self.adjustments.add(changed, "hand", f"Total set to {self.stats.total:,}")
            log.info("Total changed by hand by %+d", changed)
            self.share_change(changed)
        self._refresh_total()
        return changed

    def undo_adjustment(self, entry_id: str) -> None:
        entry = self.adjustments.remove(entry_id)
        if entry is None:
            return
        undone = self.stats.adjust_total(-entry["chests"])
        self.share_change(undone)
        if entry["kind"] in ("import", "replay"):
            self.matches.remove_batch(entry["id"])
        if entry["kind"] == "replay":
            self.matches.restore(entry.get("undo", {}).get("restore", []))
        log.info("Undid a total change of %+d", entry["chests"])
        self._refresh_total()

    def apply_import(self, offer) -> int:
        """Add another tracker's total and matches. Returns how many matches were added."""
        entry = self.adjustments.add(offer.chests, "import", offer.note)
        if entry is None:
            return 0
        added = self.matches.add_imported(entry["id"], offer.matches)
        self.share_change(self.stats.adjust_total(offer.chests))
        self.share_match_history()
        log.info("Imported %d chests and %d matches from %s", offer.chests, added, offer.source)
        self._refresh_total()
        return added

    def apply_backfill(self, plan) -> int:
        """Apply a plan from counting past replays. Returns how much the total changed."""
        batch = uuid.uuid4().hex[:12]
        undo = self.matches.apply_backfill(batch, plan.new, plan.replaced)
        changed = self.stats.adjust_total(plan.total_change)
        self.share_change(changed)
        self.share_match_history()
        note = (f"Counted past replays since {plan.since.date().isoformat()}: "
                f"{len(plan.new)} added, {len(plan.replaced) - plan.refreshed} corrected, {plan.refreshed} filled in")
        self.adjustments.add(changed, "replay", note, undo=undo, entry_id=batch)
        log.info("%s; total changed by %+d", note, changed)
        self._refresh_total()
        return changed

    def _refresh_total(self) -> None:
        self.overlay.set_count(self.stats.total)
        self.tracker.stage.set_count(self.stats.total)
        self._show_stats()
        self.group.update_sync()

    # --- notices and replay health ---

    HEALTH_AFTER = 3  # matches in a row without a readable replay before the app says something

    def _replay_missed(self, reason: str) -> None:
        self.replay_misses += 1
        self.miss_reason = reason
        self._refresh_notice()

    def _replay_worked(self) -> None:
        self.replay_misses = 0
        self.health_dismissed = False
        self._refresh_notice()

    def _notice_items(self) -> list[tuple[str, str]]:
        """What could be shown, most important first: (id, html)."""
        items = []
        if self.replay_misses >= self.HEALTH_AFTER and not self.health_dismissed:
            items.append(("health", f"<b>Replay counting hasn't worked for the last {self.replay_misses} matches.</b> "
                                    f"{replays.MISS_TEXT.get(self.miss_reason, '')} The screen count is being used."))
        if self.settings["show_notices"]:
            for n in self.notice_feed.current(list(self.settings["dismissed_notices"])):
                items.append((f"notice:{n.id}", n.html()))
        return items

    def _refresh_notice(self) -> None:
        items = self._notice_items()
        if not items:
            self._shown_notice = None
            self.notice_banner.hide()
            return
        self._shown_notice = items[0][0]
        self.notice_text.setText(items[0][1])
        self.notice_banner.show()

    def dismiss_notice(self) -> None:
        shown = self._shown_notice
        if shown == "health":
            self.health_dismissed = True
        elif shown and shown.startswith("notice:"):
            kept = [i for i in self.settings["dismissed_notices"] if isinstance(i, str)] + [shown[len("notice:"):]]
            self.settings.set(dismissed_notices=kept[-100:])
        self._refresh_notice()

    # --- backups ---

    def run_auto_backup(self) -> None:
        if self.settings["auto_backup"] and not self._closing.is_set():
            backup.auto_backup(self.folder)

    def restore_backup(self, path: Path) -> str | None:
        """Replace the total, match history and change list with a backup's. Returns a problem, or None if it worked."""
        try:
            data = backup.read(path)
            stats, matches, adjustments, marks = backup.load(data)
        except backup.BadBackup as error:
            return str(error)
        backup.safety_backup(self.folder)
        self.stats.total, self.stats.today, self.stats.day = stats.total, stats.today, stats.day
        self.stats.roll_over()
        self.stats.save()
        self.matches.history = matches.history
        self.matches.save()
        self.adjustments.entries = adjustments.entries
        self.adjustments.save()
        self.treasure_marks.found = marks.found
        self.treasure_marks.set("", False)  # writes the restored ticks to disk
        log.info("Restored a backup: total %d, %d matches", stats.total, len(matches.history))
        self._refresh_total()
        return None

    def _page_shown(self, index: int) -> None:
        page = self.stack.widget(index)
        if page is self.report or page is self.treasures_page or page is self.map_page:
            page.refresh()

    def refresh_content(self) -> None:
        """Look for newer treasure hunt data in the background."""
        def work() -> None:
            changed = notices_changed = False
            try:
                changed = self.content_store.refresh()
            except Exception:
                log.exception("Refreshing the treasure data failed")
            try:
                notices_changed = self.notice_feed.refresh()
            except Exception:
                log.exception("Refreshing the notices failed")
            if self._closing.is_set():
                return
            if changed:
                self.content_refreshed.emit()
            if notices_changed:
                self.notices_changed.emit()

        threading.Thread(target=work, daemon=True, name="treasure-data").start()

    def open_share_card(self) -> None:
        ShareCardDialog(self).exec()

    def open_report(self) -> None:
        """Save the report as a web page next to the app's data and open it."""
        data = report.build(self.matches.history, self.stats.total, self.stats.session)
        path = self.folder / "report.html"
        path.write_text(report.render_html(data, self.settings["clock_format"]), encoding="utf-8")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "brand"):
            self.brand.setVisible(event.size().width() >= 1080)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if (event.type() == event.Type.WindowStateChange and self.isMinimized() and self.settings["minimize_to_tray"]
                and QSystemTrayIcon.isSystemTrayAvailable()):
            QTimer.singleShot(0, self.hide)  # once Windows has finished minimizing

    def open_total_dialog(self) -> None:
        TotalDialog(self).exec()

    def _show_stats(self) -> None:
        self.overlay.set_last(self.matches.last_chests(), self.stats.session, self.matches.session_matches)
        self.tracker.show_matches(self.matches, self._latest_replay)
        self._show_replay_status()
        if self.stack.currentWidget() in (self.report, self.treasures_page):
            self.stack.currentWidget().refresh()
        self.tracker.show_stats(self.stats)
        self._show_goals()
        self.tray.setToolTip(f"Chest Tracker: {self.stats.total:,} chests")

    def _show_goals(self) -> None:
        day_goal = goals.clean_goal(self.settings["daily_goal"])
        match_goal = goals.clean_goal(self.settings["match_goal"])
        streak = 0
        if day_goal:
            streak = goals.streak(goals.per_day(self.matches.history), day_goal, date.today(), self.stats.today)
        self.tracker.show_goals(day_goal, self.stats.today, streak, match_goal, self.matches.current)
        self.overlay.set_goals(
            goals.fraction(self.stats.today, day_goal) if day_goal else None,
            goals.fraction(self.matches.current, match_goal) if match_goal else None,
        )

    def _celebrate_goals(self, before_day: int, before_match: int) -> None:
        """A line in the activity list and a sound when this chest took you to a goal."""
        hit = []
        if goals.crossed(before_day, self.stats.today, goals.clean_goal(self.settings["daily_goal"])):
            hit.append(f"Daily goal reached: {self.stats.today:,} chests today")
        if goals.crossed(before_match, self.matches.current, goals.clean_goal(self.settings["match_goal"])):
            hit.append(f"Match goal reached: {self.matches.current:,} chests")
        for line in hit:
            self.tracker.log(line, MINT)
        if hit and self.settings["goal_sound"]:
            self.play_chime()
            QTimer.singleShot(260, self.play_chime)  # twice, so it's different from a normal chest

    def go_to(self, index: int) -> None:
        self.nav.button(index).setChecked(True)
        self.stack.setCurrentIndex(index)

    def bring_to_front(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def missing_setup(self) -> list[str]:
        missing = []
        if not list(self.templates_dir.glob("*.png")):
            missing.append("the chest prompt")
        return missing

    def _replay_folder(self) -> Path:
        return Path(self.settings["replay_folder"]) if self.settings["replay_folder"] else replays.default_replay_folder()

    def _replay_scanner(self) -> Path | None:
        return replays.find_scanner() if self.settings["replay_count"] else None

    def set_replay_counting(self, enabled: bool) -> None:
        self.settings.set(replay_count=enabled)
        if enabled:
            self._watched_replays = replays.ReplayFolder(self._replay_folder(), datetime.now())
            self._replay_worked()
            self._poll_replays()
        else:
            for _, record in self._waiting_for_replays:
                if record is not None:
                    self._post_match(record["chests"])
                    self._share_match(record)
            self._waiting_for_replays.clear()
        self.restart_engine()
        self._show_stats()

    def open_replay_setup(self) -> None:
        if not self.settings["replay_count"]:
            self.setup.replay_count.setChecked(True)
        elif not self._replay_folder().is_dir():
            self.settings_page.browse()
        else:
            self.go_to(1)

    def open_live_setup(self) -> None:
        if not self.setup.prompt_step.is_open:
            self.setup._open_step(self.setup.prompt_step)
        self.go_to(1)

    def _show_replay_status(self) -> None:
        scanner = self._replay_scanner()
        folder = self._replay_folder()
        watch = self._watched_replays
        self.tracker.new_match.setEnabled(self.matches.current > 0)
        action = "Replay setup"
        if not self.settings["replay_count"]:
            color, status = ASH, "Replay counts off"
            detail = "Turn on replay counts to include broken chests in your total."
            action = "Enable replay counts"
        elif self.paused:
            color, status = ASH, "Replay tracking paused"
            detail = "Resume tracking to pick up new match replays."
        elif scanner is None:
            color, status = EMBER, "Replay reader missing"
            detail = "Use the Windows build with its bundled replay reader."
        elif not folder.is_dir():
            color, status = GOLD, "Replay folder missing"
            detail = "Turn on Record Replays in Fortnite and finish a match to create the folder."
            action = "Choose folder..."
        elif self._reading_replay is not None:
            color, status = MINT, "Reading replay"
            detail = "Counting your opened and broken chests from the saved file."
        elif self._waiting_for_replays or watch.writing:
            color, status = GOLD, "Waiting for the replay"
            detail = "Fortnite is finishing the file. The tracker will count it automatically."
        elif watch.recording:
            color, status = MINT, "Fortnite is recording"
            detail = "Broken chests will appear in the match result after Fortnite saves the replay."
        elif watch.unreadable or self.replay_misses:
            color, status = GOLD, "Replay could not be counted"
            reason = "unreadable" if watch.unreadable else self.miss_reason
            detail = replays.MISS_TEXT[reason]
        elif self._replay_may_be_incomplete:
            color, status = GOLD, "Replay may be incomplete"
            detail = "Loot along your drive suggests Fortnite may have omitted some vehicle breaks."
        elif not watch.has_files and self._latest_replay is None:
            color, status = GOLD, "Waiting for your first replay"
            detail = "Turn on Record Replays in Fortnite and finish a match."
        else:
            color, status = MINT, "Watching for saved replays"
            detail = "Broken chests count automatically after each match, even if you leave the results screen."
        banner = self.tracker.replay_status
        if banner.accessibleName() != status:
            banner.setText(f"●  {status}")
            banner.setAccessibleName(status)
            banner.setStyleSheet(f"color: {color};")
        self.tracker.replay_detail.setText(detail)
        self.tracker.replay_action.setText(action)
        self.setup.replay_feedback.setText(f"{status}. {detail}")
        self.setup.replay_path.setText(str(folder))

    def restart_engine(self) -> None:
        if self.engine:
            self.engine.stop()
            self.engine.join(2)
            self.engine = None
        self._update_notice()
        threshold = min(0.99, max(0.5, float(self.settings["match_threshold"])))  # the meter's range
        matcher = PromptMatcher.from_folder(self.templates_dir, threshold)
        matcher = matcher if matcher.templates else None
        replay_enabled = self._replay_scanner() is not None
        if matcher is None and not replay_enabled:
            self.set_state("setup")
            return
        try:
            remove_code = key_code(self.settings["remove_key"])
        except ValueError as error:
            log.error("Undo key problem: %s. Using F10.", error)
            self.settings.set(remove_key="F10")
            self.setup.remove_capture.set_key("F10")
            self.setup.refresh_steps()
            remove_code = VK_F10
        try:
            pause_code = key_code(self.settings["pause_key"])
        except ValueError as error:
            log.error("Pause key problem: %s. Using F9.", error)
            self.settings.set(pause_key="F9")
            self.setup.pause_capture.set_key("F9")
            self.setup.refresh_steps()
            pause_code = VK_F9
        try:
            match_code = key_code(self.settings["match_key"])
        except ValueError as error:
            log.error("New-match key problem: %s. Using F8.", error)
            self.settings.set(match_key="F8")
            self.setup.match_capture.set_key("F8")
            self.setup.refresh_steps()
            match_code = VK_F8
        interact = None
        if matcher is not None:
            try:
                interact = interact_check(self.settings["interact_keys"])
            except (ValueError, RuntimeError) as error:
                log.error("Interact key problem: %s", error)
                self.tracker.log(f"Interact key problem: {error}", EMBER)
                if not replay_enabled:
                    self.set_state("setup")
                    return
                matcher = None
        self.engine = WatchEngine(
            matcher, interact or (lambda: False), self.settings["search_area"],
            self.chest.emit, self.engine_state.emit, self.match_score.emit, self.attempt.emit,
            remove_hotkey=remove_code, pause_hotkey=pause_code, on_pause=self.pause_pressed.emit,
            box_filter=self.box_filter,
            match_hotkey=match_code, on_new_match=self.new_match_pressed.emit,
            recap=self.recap, match_open=lambda: self.matches.current > 0,
            on_match_end=self.match_ended.emit,
        )
        if self.paused:
            self.engine.paused.set()  # stays paused through a settings change
            self.set_state("off")
        self.engine.start()

    def apply_identity(self) -> None:
        self.sender.url = self.settings["webhook_url"]
        self.sender.player = self.settings["player_name"]
        self.sender.wake.set()
        self.poster.url = self.settings["match_webhook_url"]
        self.poster.player = self.settings["player_name"]
        self.poster.wake.set()
        self.stats_poster.url = self.settings["webhook_url"]
        self.stats_poster.player = self.settings["player_name"]
        self.stats_poster.wake.set()
        self.restart_engine()

    def _update_notice(self) -> None:
        missing = bool(self.missing_setup())
        self.tracker.live_setup.setVisible(missing)
        self.tracker.live_detail.setText("Counted after replay" if missing else "Live openings")

    def set_state(self, state: str) -> None:
        self.current_state = state
        color, text = STATES[state]
        self.pill.show_state(color, text)
        if state == "black":
            self.tracker.log("The game looks blank to the app. Set Fortnite to Windowed Fullscreen, and try turning HDR off.", EMBER)
        if state != "watching":
            self.setup.clear_score("Not in game" if state == "waiting" else text)

    def _on_attempt(self, event: str) -> None:
        if event == PENDING:
            self.tracker.stage.show_pending()
        elif event == CANCELLED:
            self.tracker.stage.show_cancelled()
            self.tracker.log("Search cancelled, not counted", ASH)

    def record_chest(self, amount: int, source: str) -> None:
        before_day, before_match = self.stats.today, self.matches.current
        changed = self.stats.add(amount)  # 0 when there was nothing left to take off
        if source == "detected" and changed > 0 and self.settings["chime_enabled"]:
            self.play_chime()
        if changed:
            self.matches.add(changed)
        self.overlay.set_count(self.stats.total, celebrate=source == "detected" and changed > 0)
        self.overlay.set_match(self.matches.current)
        # Only share what really changed, and only if Discord sharing is set up. Sending a
        # -1 for a chest that was never counted would push the group total below the truth.
        if changed and self.settings["webhook_url"] and self.settings["player_name"]:
            self.sender.add(changed)
        self._show_stats()
        if source == "detected":
            self.tracker.stage.show_opened(self.stats.total)
            self.tracker.log("Chest opened", GOLD)
        elif changed:
            self.tracker.stage.set_count(self.stats.total)
            self.tracker.log("Removed a chest", ASH)
        else:
            self.tracker.log("Nothing to remove, the count is already 0", ASH)
        if changed > 0:
            self._celebrate_goals(before_day, before_match)

    def play_chime(self, volume: float | None = None) -> None:
        self.chime.play(self.settings["chime_volume"] if volume is None else volume)

    def toggle_pause(self) -> None:
        self.paused = not self.paused
        text = "Resume tracking" if self.paused else "Pause tracking"
        self.tracker.pause.setText(text)
        self.tray_pause.setText("Resume" if self.paused else "Pause")
        self.overlay.set_paused(self.paused)
        if self.engine:
            # The engine keeps running so it can hear the pause key again, but counts nothing.
            if self.paused:
                self.engine.paused.set()
            else:
                self.engine.paused.clear()
        if self.paused:
            self.set_state("off")
            self.tracker.log("Paused. Nothing is counted until you resume.", ASH)
        else:
            self._watched_replays = replays.ReplayFolder(self._replay_folder(), datetime.now())
            self.tracker.log("Resumed", MINT)
            if self.engine is None:
                self.restart_engine()
        self._show_replay_status()

    def set_overlay_scale(self, scale: float, save: bool = True) -> None:
        self.overlay.set_scale(scale)
        if save:
            self.settings.set(overlay_scale=self.overlay.scale)
        if self._overlay_screen is not None:
            self._place_overlay(self._overlay_screen)  # keep the badge on screen at the new size

    def set_overlay_opacity(self, opacity: float, save: bool = True) -> None:
        self.overlay.set_opacity(opacity)
        if save:
            self.settings.set(overlay_opacity=self.overlay.opacity)

    def set_overlay_enabled(self, enabled: bool) -> None:
        self.settings.set(overlay_enabled=enabled)
        if not enabled and self._overlay_positioning:
            self.toggle_overlay_positioning()
        self._sync_overlay()

    def toggle_overlay_positioning(self) -> None:
        self._overlay_positioning = not self._overlay_positioning
        self.overlay.positioning = self._overlay_positioning
        if self._overlay_positioning:
            self._overlay_screen = self.screen() or QGuiApplication.primaryScreen()
            self._place_overlay(self._overlay_screen)
            self.overlay.set_click_through(False)
            self.overlay.show()
            self.overlay.raise_()
        else:
            self._sync_overlay()

    def _place_overlay(self, screen) -> None:
        if screen is None:
            return
        self._overlay_screen = screen
        bounds = screen.geometry()
        max_x = max(0, bounds.width() - self.overlay.width())
        max_y = max(0, bounds.height() - self.overlay.height())
        position = self.settings["overlay_position"]
        x = bounds.left() + round(max_x * min(1.0, max(0.0, position[0])))
        y = bounds.top() + round(max_y * min(1.0, max(0.0, position[1])))
        self.overlay.move(x, y)

    def _save_overlay_position(self, point: QPoint) -> None:
        screen = QGuiApplication.screenAt(self.overlay.frameGeometry().center())
        screen = screen or self._overlay_screen or self.overlay.screen()
        if screen is None:
            return
        self._overlay_screen = screen
        bounds = screen.geometry()
        max_x = max(1, bounds.width() - self.overlay.width())
        max_y = max(1, bounds.height() - self.overlay.height())
        left = min(bounds.left() + max_x, max(bounds.left(), point.x()))
        top = min(bounds.top() + max_y, max(bounds.top(), point.y()))
        self.overlay.move(left, top)
        x = (left - bounds.left()) / max_x
        y = (top - bounds.top()) / max_y
        self.settings.set(overlay_position=[x, y])

    def _sync_overlay(self) -> None:
        if self._overlay_positioning:
            self.overlay.set_click_through(False)
            if not self.overlay.isVisible():
                self.overlay.show()
            return
        if not self.settings["overlay_enabled"] or not fortnite_focused():
            self.overlay.set_click_through(False)
            self.overlay.hide()
            return

        bounds = foreground_window_bounds()
        center = QPoint((bounds[0] + bounds[2]) // 2, (bounds[1] + bounds[3]) // 2)
        screen = QGuiApplication.screenAt(center) or self.screen() or QGuiApplication.primaryScreen()
        if screen is not self._overlay_screen:
            self._place_overlay(screen)
        self.overlay.set_click_through(True)
        if not self.overlay.isVisible():
            self.overlay.show()

    # ----- the chest map overlay -----

    def set_map_overlay(self, on: bool) -> None:
        self.settings.set(map_overlay=on)
        if not on:
            self._map_on = False
            self._hide_map()

    def set_map_overlay_key(self, name: str) -> None:
        capture = self.setup.map_overlay_capture
        try:
            key_code(name)
        except ValueError:
            capture.set_key(self.settings["map_overlay_key"])
            return
        taken = {str(self.settings[k]).upper() for k in ("remove_key", "pause_key", "match_key")}
        taken.update(part.strip().upper() for part in str(self.settings["interact_keys"]).split(","))
        if name.upper() in taken:
            capture.set_key(self.settings["map_overlay_key"])
            QMessageBox.warning(self, "Keys must be different", "Choose a key that isn't already used for counting.")
            return
        self.settings.set(map_overlay_key=name)
        self._map_edge = None

    def _hide_map(self) -> None:
        self._map_found = None
        if self.map_layer.isVisible():
            self.map_layer.set_click_through(False)
            self.map_layer.hide()

    def map_dots(self) -> list[tuple[int, int, str | None]]:
        """The chest positions to draw: (x, y, colour). Coloured by chest type when the map page is set to that."""
        found = heatmap.details(self.matches.history, self.settings["map_overlay_period"], datetime.now(),
                                self.settings["season_start"])[:2500]
        by_type = self.settings["map_colour"] == "type"
        return [(x, y, heatmap.kind_colour(kind) if by_type else GOLD) for x, y, kind, _broken in found]

    def _sync_map(self) -> None:
        if not self.settings["map_overlay"]:
            if self._map_on:
                self._map_on = False
            self._hide_map()
            return
        if self._map_edge is None:
            try:
                self._map_edge = KeyEdge(key_code(self.settings["map_overlay_key"]))
            except ValueError:
                self._map_edge = KeyEdge(0x76)  # F7
        pressed = self._map_edge.pressed()
        focused = fortnite_focused()
        if pressed and focused:
            self._map_on = not self._map_on
        if not self._map_on or not focused:
            self._hide_map()
            return
        now = time.monotonic()
        if self._map_found is not None and now - self._map_seen > 2.5:
            self._hide_map()  # the map has not been seen for a moment: it was closed or zoomed in
        if self._map_busy or now - self._map_asked < 0.5:
            return
        self._map_busy = True
        self._map_asked = now
        bounds = foreground_window_bounds()
        center = QPoint((bounds[0] + bounds[2]) // 2, (bounds[1] + bounds[3]) // 2)
        screen = QGuiApplication.screenAt(center) or self.screen() or QGuiApplication.primaryScreen()

        def look() -> None:
            result = None
            try:
                result = self._map_locator.locate(capture_focused_screen())
            except Exception:  # a screen grab can fail while a game changes mode; try again next time
                log.debug("Map overlay could not look at the screen", exc_info=True)
            self.map_found.emit((result, screen))

        threading.Thread(target=look, daemon=True).start()

    @Slot(object)
    def _on_map_found(self, outcome) -> None:
        self._map_busy = False
        result, screen = outcome
        if result is None or not self._map_on or not self.settings["map_overlay"]:
            if result is None and self._map_found is None:
                self._hide_map()
            return
        matrix, factor = result
        ratio = screen.devicePixelRatio() or 1.0
        geometry = screen.geometry()
        dots = []
        for x, y, colour in self.map_dots():
            sx, sy = ingame.to_screen((x, y), matrix, factor)
            dots.append((sx / ratio, sy / ratio, colour))
        self._map_found = (matrix, factor, screen)
        self._map_seen = time.monotonic()
        self.map_layer.setGeometry(geometry)
        self.map_layer.set_dots(dots, MapOverlay.DOT * factor / ratio)
        self.map_layer.set_click_through(True)
        if not self.map_layer.isVisible():
            self.map_layer.show()

    def _on_delivery(self, ok: bool, message: str) -> None:
        if ok != self.delivery_ok:
            if ok:
                self.tracker.log("Back online. Your chests were sent.", MINT)
            else:
                self.tracker.log(message, EMBER)
        self.delivery_ok = ok

    def bot_ready(self) -> bool:
        return bool(self.settings["bot_token"]) and self.settings["channel_id"].isdigit()

    def toggle_bot(self) -> None:
        self.group._save()
        if self.bot:
            self.group.toggle.setEnabled(False)
            threading.Thread(target=self.bot.stop, daemon=True).start()
            return
        if not self.bot_ready():
            self._on_bot_status("error", "Enter the bot token and a numeric channel ID first.")
            return
        self.bot = BotRunner(
            self.settings["bot_token"], int(self.settings["channel_id"]),
            self.folder / "chests.db", self.bot_status.emit,
            int(self.settings["match_channel_id"]) if self.settings["match_channel_id"].isdigit() else None,
            self.settings["season_start"],
        )
        self.group.toggle.setText("Stop bot")
        self.bot.start()

    def _on_bot_status(self, status: str, message: str) -> None:
        page = self.group
        color = {"running": MINT, "starting": GOLD, "problem": EMBER, "error": EMBER}.get(status, ASH)
        text = {"running": "Bot online", "starting": "Bot connecting", "problem": "Bot problem", "error": "Bot problem"}.get(status, "Bot off")
        page.pill.show_state(color, text)
        page.message.setText(message)
        if status in ("stopped", "error"):  # the bot's thread has finished
            self.bot = None
        if status in ("problem", "error"):
            page._show_connection(True)
        page.toggle.setEnabled(True)
        page.toggle.setText("Stop bot" if self.bot else "Start bot")
        self._refresh()

    def _refresh(self) -> None:
        self.stats.roll_over()
        self._show_stats()
        path = self.folder / "chests.db"
        rows, total, data, fortnite, group_spots = [], 0, {}, {}, []
        if path.exists():
            store = Store.read_only(path)
            try:
                rows, total = store.leaderboard(), store.total()
                group_spots = store.spot_points()
                now = datetime.now()
                for key, _ in boards.PERIODS:
                    since = boards.period_start(key, now, self.settings["season_start"])
                    data[key] = store.player_stats(None if key == "all" else (since or 0))
                fortnite = {w: store.fortnite_stats(w) for w in ("lifetime", "season")}
            except sqlite3.Error:  # the bot is creating the database right now
                data, fortnite = {}, {}
            finally:
                store.db.close()
        seen = (rows, total, data, fortnite, group_spots)
        if seen != self._board_state:  # rebuild only when something changed
            self._board_state = seen
            self.map_page.set_group(group_spots)
            self.leaderboard_seen = (rows, total)
            self.group.show_board(data, total, fortnite)

    def closeEvent(self, event) -> None:
        if self._overlay_positioning:
            self.toggle_overlay_positioning()
            self.setup.overlay_position.setText("Set overlay position")
        if not QSystemTrayIcon.isSystemTrayAvailable():
            event.accept()
            self.quit_app()
            return
        event.ignore()
        self.hide()
        if not self.settings["tray_notice_shown"]:
            self.settings.set(tray_notice_shown=True)
            self.tray.showMessage(
                "Chest Tracker is still counting",
                "It's in the system tray. Right-click the icon and select Quit to exit.",
                self.windowIcon(), 5000,
            )

    def quit_app(self) -> None:
        self._shut_down()
        QApplication.quit()

    def _shut_down(self) -> None:
        self._closing.set()
        self.replay_timer.stop()
        self.content_timer.stop()
        self.backup_timer.stop()
        self.hour_timer.stop()
        self.refresh_timer.stop()
        self.overlay_timer.stop()
        self.map_timer.stop()
        self.overlay.close()
        self.map_layer.close()
        if self.engine:
            self.engine.stop()
            self.engine.join(2)
        if self.bot:
            self.bot.stop()
        self.tray.hide()
        deadline = time.monotonic() + 2
        while (self.sender.pending or self.poster.queue or self.stats_poster.queue) and time.monotonic() < deadline:
            time.sleep(0.1)
