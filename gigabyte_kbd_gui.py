#!/usr/bin/env python3
"""Interface PyQt6 pour le rétroéclairage mono-zone (gigabyte-kbd)."""
import json
import logging
import math
import os
import signal
import subprocess
import sys
from pathlib import Path

from PyQt6.QtCore import (QEasingCurve, QLockFile, QPointF, QRectF,
                          QStandardPaths, Qt, QTimer, QVariantAnimation,
                          pyqtSignal)
from PyQt6.QtGui import (QAction, QBrush, QColor, QConicalGradient, QFont,
                         QIcon, QLinearGradient, QPainter, QPainterPath,
                         QPalette, QPen, QPixmap, QRadialGradient, QTransform)
from PyQt6.QtWidgets import (
    QAbstractButton, QApplication, QColorDialog, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QSlider,
    QSystemTrayIcon, QVBoxLayout, QWidget)

from lamparray import LampArray, VENDOR_ID

CLI = "/usr/local/bin/gigabyte-kbd"
CONFIG = Path.home() / ".config/gigabyte-kbd-gui/config.json"
PRESETS = {"Blanc": "#ffffff", "Cyan": "#00ffff", "Bleu": "#0000ff",
           "Vert": "#00ff00", "Rouge": "#ff0000", "Orange": "#ff8000",
           "Violet": "#8000ff"}
DEFAULTS = {"color": "#00aaff", "intensity": 200, "speed": 30, "on": True,
            "chameleon": False,
            "custom": []}
MAX_BUTTONS = 10
VERSION = "2.0"
log = logging.getLogger("gigabyte-kbd-gui")

# --- Thème -----------------------------------------------------------------
TEXT = "#e9ecf3"
MUTED = "#7b8398"
DIM = "#4a5163"
BORDER = "#1d2230"
OFF_COLOR = "#3a3f4b"
OK_COLOR = "#2fe08a"
ERR_COLOR = "#ff4d5e"
RAINBOW = ("#ff3b5c", "#ffb03b", "#3bff8a", "#3bb4ff", "#b03bff")


class Theme:
    """Couleur d'accent partagée, calquée sur la couleur du clavier."""
    accent = QColor("#00aaff")


def accent_of(color) -> QColor:
    """Version lumineuse d'une couleur, lisible sur fond sombre."""
    c = QColor(color)
    return QColor.fromHsvF(max(c.hsvHueF(), 0.0), c.hsvSaturationF(),
                           max(c.valueF(), 0.92))


def alpha(color, value: float) -> QColor:
    c = QColor(color)
    c.setAlphaF(max(0.0, min(1.0, value)))
    return c


def mix(a, b, t: float) -> QColor:
    a, b = QColor(a), QColor(b)
    return QColor.fromRgbF(a.redF() + (b.redF() - a.redF()) * t,
                           a.greenF() + (b.greenF() - a.greenF()) * t,
                           a.blueF() + (b.blueF() - a.blueF()) * t)


def on_color(color) -> str:
    """Texte noir ou blanc selon la luminance du fond."""
    c = QColor(color)
    lum = 0.2126 * c.redF() + 0.7152 * c.greenF() + 0.0722 * c.blueF()
    return "#0a0b10" if lum > 0.55 else "#ffffff"


def styled_font(size: float, weight=QFont.Weight.Normal, spacing=0.0,
                mono=False) -> QFont:
    font = QFont()
    if mono:
        font.setFamilies(["JetBrains Mono", "Hack", "DejaVu Sans Mono",
                          "monospace"])
    font.setPointSizeF(size)
    font.setWeight(weight)
    if spacing:
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    return font


def heading(text: str, color=MUTED) -> QLabel:
    label = QLabel(text.upper())
    label.setFont(styled_font(8, QFont.Weight.Bold, 1.8))
    label.setStyleSheet(f"color: {color}; background: transparent;")
    return label


def big_label(text="", size=20, weight=QFont.Weight.Bold, color=TEXT,
              mono=False) -> QLabel:
    label = QLabel(text)
    label.setFont(styled_font(size, weight, mono=mono))
    label.setStyleSheet(f"color: {color}; background: transparent;")
    return label


def build_qss(accent: QColor) -> str:
    a = accent.name()
    soft = alpha(accent, 0.18)
    soft = f"rgba({soft.red()},{soft.green()},{soft.blue()},46)"
    stops = ", ".join(f"stop:{i / (len(RAINBOW) - 1):.2f} {c}"
                      for i, c in enumerate(RAINBOW))
    return f"""
    QWidget {{ color: {TEXT}; }}
    QFrame#card {{
        background: rgba(17, 20, 28, 235);
        border: 1px solid {BORDER};
        border-radius: 14px;
    }}
    QFrame#bar {{ background: {a}; border-radius: 2px; }}
    QFrame#sep {{ background: {BORDER}; }}
    QLineEdit {{
        background: #0a0c11; border: 1px solid #262c3a; border-radius: 9px;
        padding: 7px 10px; selection-background-color: {a};
        selection-color: {on_color(a)};
    }}
    QLineEdit:focus {{ border: 1px solid {a}; }}
    QPushButton {{
        background: #171b24; border: 1px solid #262c3a; border-radius: 9px;
        padding: 9px 14px; font-weight: 600;
    }}
    QPushButton:hover {{ border: 1px solid {a}; background: #1c212c; }}
    QPushButton:pressed {{ background: #12151c; }}
    QPushButton:disabled {{ color: {DIM}; border: 1px solid {BORDER}; }}
    QPushButton#seg, QPushButton#cham {{
        padding: 11px 8px; font-weight: 800; letter-spacing: 1px;
        border-radius: 10px; background: #12151c; color: {MUTED};
    }}
    QPushButton#seg:hover, QPushButton#cham:hover {{ color: {TEXT}; }}
    QPushButton#seg:checked {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 {accent.lighter(115).name()},
                    stop:1 {accent.darker(135).name()});
        border: 1px solid {a}; color: {on_color(a)};
    }}
    QPushButton#cham:checked {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, {stops});
        border: 1px solid #ffffff; color: #0a0b10;
    }}
    QPushButton#cham:disabled {{ color: {DIM}; background: #101218; }}
    QPushButton#ghost {{
        background: transparent; color: {MUTED}; text-align: left;
    }}
    QPushButton#ghost:hover {{ color: {TEXT}; background: {soft}; }}
    QPushButton#tb, QPushButton#close {{
        background: transparent; border: none; border-radius: 8px;
        padding: 0; color: {MUTED}; font-size: 15px;
    }}
    QPushButton#tb:hover {{ background: #1f2430; color: {TEXT}; }}
    QPushButton#close:hover {{ background: #e5484d; color: white; }}
    QToolTip {{
        background: #12151d; color: {TEXT}; border: 1px solid {a};
        padding: 6px 8px; border-radius: 6px;
    }}
    QMenu {{
        background: #10131a; border: 1px solid #262c3a; padding: 6px;
    }}
    QMenu::item {{ padding: 7px 26px 7px 12px; border-radius: 6px; }}
    QMenu::item:selected {{ background: {soft}; color: {TEXT}; }}
    QMenu::item:disabled {{ color: {DIM}; }}
    QMenu::separator {{ height: 1px; background: #262c3a; margin: 5px 8px; }}
    QColorDialog {{ background: #0e1016; }}
    """


def dark_palette() -> QPalette:
    pal = QPalette()
    roles = {
        QPalette.ColorRole.Window: "#0e1016",
        QPalette.ColorRole.WindowText: TEXT,
        QPalette.ColorRole.Base: "#0a0c11",
        QPalette.ColorRole.AlternateBase: "#151822",
        QPalette.ColorRole.Text: TEXT,
        QPalette.ColorRole.Button: "#171b24",
        QPalette.ColorRole.ButtonText: TEXT,
        QPalette.ColorRole.ToolTipBase: "#12151d",
        QPalette.ColorRole.ToolTipText: TEXT,
        QPalette.ColorRole.Highlight: "#00aaff",
        QPalette.ColorRole.HighlightedText: "#0a0b10",
        QPalette.ColorRole.PlaceholderText: DIM,
    }
    for role, color in roles.items():
        pal.setColor(role, QColor(color))
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text,
                 QPalette.ColorRole.ButtonText):
        pal.setColor(QPalette.ColorGroup.Disabled, role, QColor(DIM))
    return pal


# --- Icônes ----------------------------------------------------------------
def _icon_pixmap(color: QColor, size: int) -> QPixmap:
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 64, size / 64)
    grad = QLinearGradient(0, 0, 0, 64)
    grad.setColorAt(0, QColor("#1f2433"))
    grad.setColorAt(1, QColor("#090b10"))
    p.setPen(QPen(color, 3.5))
    p.setBrush(grad)
    p.drawRoundedRect(QRectF(3, 3, 58, 58), 15, 15)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color)
    for y in (18, 28):
        for i in range(4):
            p.drawRoundedRect(QRectF(13 + i * 10, y, 8, 7), 2, 2)
    for x, w in ((13, 8), (23, 18), (43, 8)):
        p.drawRoundedRect(QRectF(x, 38, w, 7), 2, 2)
    p.end()
    return pix


def app_icon(color) -> QIcon:
    icon = QIcon()
    for size in (16, 22, 24, 32, 48, 64, 128):
        icon.addPixmap(_icon_pixmap(QColor(color), size))
    return icon


# --- Widgets personnalisés -------------------------------------------------
class Toggle(QAbstractButton):
    """Interrupteur animé."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(64, 34)
        self._pos = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(200)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._set_pos)
        self.toggled.connect(self._animate)

    def _set_pos(self, value):
        self._pos = float(value)
        self.update()

    def _animate(self, on):
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pos, accent = self._pos, Theme.accent
        track = QRectF(1, 1, self.width() - 2, self.height() - 2)
        radius = track.height() / 2
        p.setPen(QPen(mix("#2e3445", accent, pos), 1))
        p.setBrush(mix("#1a1e28", accent.darker(160), pos))
        p.drawRoundedRect(track, radius, radius)
        knob = track.height() - 8
        x = track.left() + 4 + pos * (track.width() - knob - 8)
        center = QPointF(x + knob / 2, track.center().y())
        if pos > 0:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(alpha(accent, 0.45 * pos))
            p.drawEllipse(center, knob / 2 + 3, knob / 2 + 3)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(mix("#8a91a3", QColor("#ffffff"), pos))
        p.drawEllipse(center, knob / 2, knob / 2)


class GlowSlider(QSlider):
    """Curseur lumineux (dégradé d'accent ou arc-en-ciel)."""
    MARGIN = 12

    def __init__(self, low, high, value, rainbow=False):
        super().__init__(Qt.Orientation.Horizontal)
        self.setRange(low, high)
        self.setValue(value)
        self.rainbow = rainbow
        self.setFixedHeight(30)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def _ratio(self) -> float:
        span = self.maximum() - self.minimum()
        return (self.value() - self.minimum()) / span if span else 0.0

    def _value_at(self, x: float) -> int:
        width = self.width() - 2 * self.MARGIN
        t = min(max((x - self.MARGIN) / width, 0.0), 1.0)
        return round(self.minimum() + t * (self.maximum() - self.minimum()))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setSliderDown(True)
            self.setValue(self._value_at(event.position().x()))
            event.accept()

    def mouseMoveEvent(self, event):
        if self.isSliderDown():
            self.setValue(self._value_at(event.position().x()))

    def mouseReleaseEvent(self, event):
        if self.isSliderDown():
            self.setSliderDown(False)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        m, cy = self.MARGIN, self.height() / 2
        groove = QRectF(m, cy - 3, self.width() - 2 * m, 6)
        x = m + self._ratio() * groove.width()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#232835"))
        p.drawRoundedRect(groove, 3, 3)
        grad = QLinearGradient(groove.left(), 0, groove.right(), 0)
        if self.rainbow:
            for i in range(7):
                grad.setColorAt(i / 6, QColor.fromHsvF((i / 6) % 1.0, 0.85, 1))
            handle = QColor.fromHsvF(self._ratio() * 0.83, 0.85, 1)
        else:
            grad.setColorAt(0, Theme.accent.darker(300))
            grad.setColorAt(1, Theme.accent)
            handle = Theme.accent
        fill = QRectF(m, cy - 3, x - m, 6)
        p.setBrush(alpha(handle, 0.16))
        p.drawRoundedRect(fill.adjusted(-2, -3, 2, 3), 6, 6)
        p.setBrush(grad)
        p.drawRoundedRect(fill, 3, 3)
        center = QPointF(x, cy)
        p.setBrush(alpha(handle, 0.28 if self.isSliderDown() else 0.18))
        p.drawEllipse(center, 12, 12)
        p.setPen(QPen(handle, 3))
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(center, 7, 7)


class Swatch(QAbstractButton):
    """Pastille de couleur ronde ; sans couleur = bouton « ajouter »."""

    def __init__(self, color=None, parent=None):
        super().__init__(parent)
        self.color = color
        self.selected = False
        self.setFixedSize(38, 38)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QRectF(self.rect()).center()
        hover = self.underMouse()
        if self.color is None:
            col = Theme.accent if hover else QColor(DIM)
            p.setPen(QPen(col, 1.5, Qt.PenStyle.DashLine))
            p.setBrush(alpha(col, 0.08))
            p.drawEllipse(c, 14, 14)
            p.setPen(QPen(col, 2, cap=Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(c.x() - 5, c.y()), QPointF(c.x() + 5, c.y()))
            p.drawLine(QPointF(c.x(), c.y() - 5), QPointF(c.x(), c.y() + 5))
            return
        col = QColor(self.color)
        if self.selected:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(alpha(col, 0.25))
            p.drawEllipse(c, 19, 19)
            p.setPen(QPen(accent_of(col), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(c, 16.5, 16.5)
        radius = 13 if (hover or self.selected) else 12
        grad = QRadialGradient(c.x() - 4, c.y() - 5, radius * 1.6)
        grad.setColorAt(0, col.lighter(135))
        grad.setColorAt(1, col.darker(115))
        p.setPen(QPen(QColor(0, 0, 0, 90), 1))
        p.setBrush(grad)
        p.drawEllipse(c, radius, radius)


class ColorWheel(QWidget):
    """Roue teinte / saturation (la luminosité a son propre curseur)."""
    picked = pyqtSignal(str)
    committed = pyqtSignal(str)

    def __init__(self, size=200):
        super().__init__()
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.hue, self.sat = 0.55, 1.0
        self.dragging = False
        self._cache = None

    def _radius(self) -> float:
        return min(self.width(), self.height()) / 2 - 12

    def set_color(self, color):
        c = QColor(color)
        self.hue = max(c.hsvHueF(), 0.0)
        self.sat = c.hsvSaturationF() if c.hsvHueF() >= 0 else 0.0
        self.update()

    def current(self) -> str:
        return QColor.fromHsvF(self.hue, self.sat, 1.0).name()

    def _wheel(self) -> QPixmap:
        dpr = self.devicePixelRatioF()
        if self._cache is None or self._cache.devicePixelRatio() != dpr:
            pix = QPixmap(round(self.width() * dpr), round(self.height() * dpr))
            pix.setDevicePixelRatio(dpr)
            pix.fill(Qt.GlobalColor.transparent)
            p = QPainter(pix)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            center = QPointF(self.width() / 2, self.height() / 2)
            r = self._radius()
            conical = QConicalGradient(center, 0)
            for i in range(13):
                conical.setColorAt(i / 12, QColor.fromHsvF((i / 12) % 1.0, 1, 1))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(conical)
            p.drawEllipse(center, r, r)
            radial = QRadialGradient(center, r)
            radial.setColorAt(0, QColor(255, 255, 255, 255))
            radial.setColorAt(1, QColor(255, 255, 255, 0))
            p.setBrush(radial)
            p.drawEllipse(center, r, r)
            p.end()
            self._cache = pix
        return self._cache

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        center = QPointF(self.width() / 2, self.height() / 2)
        r = self._radius()
        glow = QRadialGradient(center, r + 12)
        glow.setColorAt(0.85, alpha(Theme.accent, 0.35))
        glow.setColorAt(1.0, alpha(Theme.accent, 0.0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(center, r + 12, r + 12)
        p.setBrush(QColor("#0a0c11"))
        p.setPen(QPen(QColor("#262c3a"), 1))
        p.drawEllipse(center, r + 4, r + 4)
        p.drawPixmap(0, 0, self._wheel())
        angle = self.hue * 2 * math.pi
        marker = QPointF(center.x() + math.cos(angle) * self.sat * r,
                         center.y() - math.sin(angle) * self.sat * r)
        p.setPen(QPen(QColor(0, 0, 0, 120), 5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(marker, 10, 10)
        p.setPen(QPen(QColor("#ffffff"), 3))
        p.setBrush(QColor(self.current()))
        p.drawEllipse(marker, 10, 10)

    def _pick(self, pos):
        dx = pos.x() - self.width() / 2
        dy = pos.y() - self.height() / 2
        self.hue = (math.atan2(-dy, dx) / (2 * math.pi)) % 1.0
        self.sat = min(math.hypot(dx, dy) / self._radius(), 1.0)
        self.update()
        self.picked.emit(self.current())

    def mousePressEvent(self, event):
        pos = event.position()
        if (event.button() == Qt.MouseButton.LeftButton and
                math.hypot(pos.x() - self.width() / 2,
                           pos.y() - self.height() / 2) <= self._radius() + 8):
            self.dragging = True
            self._pick(pos)

    def mouseMoveEvent(self, event):
        if self.dragging:
            self._pick(event.position())

    def mouseReleaseEvent(self, event):
        if self.dragging:
            self.dragging = False
            self.committed.emit(self.current())


def _keyboard_layout():
    """Touches AZERTY en unités (largeur 15) : (x, y, l, h, légende, petite)."""
    keys = []
    fn = ["Échap", *[f"F{i}" for i in range(1, 13)], "Suppr"]
    w = 15 / len(fn)
    keys += [(i * w, 0, w, 0.6, k, True) for i, k in enumerate(fn)]
    rows = [
        [("²", 1), ("&", 1), ("é", 1), ('"', 1), ("'", 1), ("(", 1),
         ("-", 1), ("è", 1), ("_", 1), ("ç", 1), ("à", 1), (")", 1),
         ("=", 1), ("⌫", 2)],
        [("⇥", 1.5), *[(k, 1) for k in "AZERTYUIOP^$"]],
        [("⇪", 1.75), *[(k, 1) for k in "QSDFGHJKLMÙ*"]],
        [("⇧", 1.25), ("<", 1), *[(k, 1) for k in "WXCVBN,;:!"],
         ("⇧", 2.75)],
        [("Ctrl", 1.25), ("Fn", 1), ("⊞", 1.25), ("Alt", 1.25), ("", 5),
         ("AltGr", 1), ("Ctrl", 1.25)],
    ]
    for r, row in enumerate(rows):
        x, y = 0.0, 0.7 + r
        for legend, width in row:
            keys.append((x, y, width, 1, legend, len(legend) > 1))
            x += width
    y = 4.7
    keys += [(12, y + 0.5, 1, 0.5, "◀", True), (13, y, 1, 0.5, "▲", True),
             (13, y + 0.5, 1, 0.5, "▼", True), (14, y + 0.5, 1, 0.5, "▶", True)]
    return keys


class KeyboardPreview(QWidget):
    """Aperçu du clavier rétroéclairé, animé."""
    KEYS = _keyboard_layout()
    UNITS_W, UNITS_H = 15, 5.7

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(220)
        self.live = False
        self._cur = [0.0, 0.67, 1.0, 0.0]  # r, g, b, niveau visuel
        self._from, self._to = list(self._cur), list(self._cur)
        self._grid = None
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(260)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._tick)

    def _tick(self, t):
        t = float(t)
        self._cur = [a + (b - a) * t for a, b in zip(self._from, self._to)]
        if self.live:
            self._cur[:3] = self._to[:3]
        self.update()

    def set_state(self, color, intensity: int, on: bool, live=False):
        c = QColor(color)
        level = 0.0 if not on or intensity == 0 else 0.3 + 0.7 * intensity / 255
        self.live = live
        rgb = self._cur[:3] if live else [c.redF(), c.greenF(), c.blueF()]
        target = [*rgb, level]
        if target == self._to:
            return
        self._from, self._to = list(self._cur), target
        self._anim.stop()
        self._anim.start()

    def set_live(self, color: QColor):
        self._to[:3] = [color.redF(), color.greenF(), color.blueF()]
        self._cur[:3] = self._to[:3]
        if self._anim.state() != QVariantAnimation.State.Running:
            self.update()

    def resizeEvent(self, event):
        self._grid = None
        super().resizeEvent(event)

    def _background(self) -> QPixmap:
        dpr = self.devicePixelRatioF()
        if self._grid is None or self._grid.devicePixelRatio() != dpr:
            pix = QPixmap(round(self.width() * dpr), round(self.height() * dpr))
            pix.setDevicePixelRatio(dpr)
            pix.fill(Qt.GlobalColor.transparent)
            p = QPainter(pix)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 14))
            for x in range(14, self.width(), 22):
                for y in range(10, self.height(), 22):
                    p.drawEllipse(QPointF(x, y), 1, 1)
            p.end()
            self._grid = pix
        return self._grid

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        W, H = self.width(), self.height()
        r, g, b, lvl = self._cur
        col = QColor.fromRgbF(r, g, b)
        p.drawPixmap(0, 0, self._background())

        u = min((W - 40) / (self.UNITS_W + 1), (H - 24) / (self.UNITS_H + 1))
        kw, kh = self.UNITS_W * u, self.UNITS_H * u
        ox, oy = (W - kw) / 2, (H - kh) / 2
        deck = QRectF(ox - 0.45 * u, oy - 0.45 * u, kw + 0.9 * u, kh + 0.9 * u)

        if lvl > 0:  # halo sous le clavier
            c = deck.center()
            glow = QRadialGradient(c, deck.width() * 0.62)
            glow.setColorAt(0.0, alpha(col, 0.42 * lvl))
            glow.setColorAt(0.55, alpha(col, 0.14 * lvl))
            glow.setColorAt(1.0, alpha(col, 0.0))
            brush = QBrush(glow)
            k = 0.55
            brush.setTransform(QTransform().translate(c.x(), c.y())
                               .scale(1, k).translate(-c.x(), -c.y()))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(brush)
            p.drawRect(QRectF(0, 0, W, H))

        grad = QLinearGradient(0, deck.top(), 0, deck.bottom())
        grad.setColorAt(0, QColor("#171b25"))
        grad.setColorAt(1, QColor("#0b0d12"))
        p.setPen(QPen(QColor("#262b38"), 1))
        p.setBrush(grad)
        p.drawRoundedRect(deck, 0.4 * u, 0.4 * u)
        if lvl > 0:
            p.setPen(QPen(alpha(col, 0.8 * lvl), 2))
            p.drawLine(QPointF(deck.left() + u, deck.bottom()),
                       QPointF(deck.right() - u, deck.bottom()))

        gap, rad = 0.1 * u, 0.12 * u
        border = alpha(col, 0.25 + 0.6 * lvl) if lvl else QColor("#262b36")
        halo = alpha(col, 0.2 * lvl)
        legend_col = (alpha(mix(col, "#ffffff", 0.35), 0.45 + 0.55 * lvl)
                      if lvl else QColor("#3d4352"))
        key_grad = QLinearGradient(0, 0, 0, u)
        key_grad.setColorAt(0, QColor("#1c202b"))
        key_grad.setColorAt(1, QColor("#12151c"))
        big = styled_font(1, QFont.Weight.DemiBold)
        big.setPixelSize(max(int(0.3 * u), 6))
        small = styled_font(1, QFont.Weight.DemiBold)
        small.setPixelSize(max(int(0.2 * u), 5))

        def key_path(x, y, w, h):
            path = QPainterPath()
            path.addRoundedRect(QRectF(ox + x * u + gap / 2, oy + y * u + gap / 2,
                                       w * u - gap, h * u - gap), rad, rad)
            return path

        shapes = [(key_path(x, y, w, h), legend, small_font)
                  for x, y, w, h, legend, small_font in self.KEYS]
        enter = key_path(13.5, 1.7, 1.5, 1).united(key_path(13.75, 2.2, 1.25, 1.5))
        shapes.append((enter.simplified(), "↵", False))

        for path, legend, small_font in shapes:
            rect = path.boundingRect()
            if lvl:
                p.setPen(QPen(halo, 3))
                p.setBrush(halo)
                p.drawPath(path)
            key_grad.setStart(0, rect.top())
            key_grad.setFinalStop(0, rect.bottom())
            p.setPen(QPen(border, 1))
            p.setBrush(key_grad)
            p.drawPath(path)
            if legend:
                p.setFont(small if small_font else big)
                p.setPen(legend_col)
                text_rect = rect if legend != "↵" else QRectF(
                    rect.left(), rect.top(), rect.width(), 0.9 * u)
                p.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, legend)

        # coins façon HUD
        p.setPen(QPen(alpha(Theme.accent, 0.55), 2))
        size = 14
        for x, y, sx, sy in ((6, 6, 1, 1), (W - 6, 6, -1, 1),
                             (6, H - 6, 1, -1), (W - 6, H - 6, -1, -1)):
            p.drawLine(QPointF(x, y), QPointF(x + sx * size, y))
            p.drawLine(QPointF(x, y), QPointF(x, y + sy * size))


class TitleBar(QWidget):
    """Barre de titre personnalisée (déplacement de la fenêtre)."""

    def __init__(self, window):
        super().__init__(window)
        self.setFixedHeight(58)
        self._drag = None
        row = QHBoxLayout(self)
        row.setContentsMargins(20, 10, 12, 4)
        row.setSpacing(12)
        self.logo = QLabel()
        self.logo.setFixedSize(32, 32)
        row.addWidget(self.logo)
        names = QVBoxLayout()
        names.setSpacing(0)
        title = QLabel("GIGABYTE")
        title.setFont(styled_font(12.5, QFont.Weight.Black, 3.5))
        names.addWidget(title)
        names.addWidget(heading("Keyboard RGB Center", MUTED))
        row.addLayout(names)
        row.addStretch()
        self.pill = QLabel()
        self.pill.setFont(styled_font(8, QFont.Weight.Bold, 1.2))
        self.pill.setFixedHeight(26)
        row.addWidget(self.pill, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addSpacing(8)
        self.minimize = self._tb("—", "tb", window.showMinimized, "Réduire")
        self.close_btn = self._tb("✕", "close", window.close,
                                  "Fermer (reste dans la zone de notification)")
        row.addWidget(self.minimize)
        row.addWidget(self.close_btn)

    def _tb(self, text, name, slot, tip):
        button = QPushButton(text)
        button.setObjectName(name)
        button.setFixedSize(36, 30)
        button.setToolTip(tip)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(lambda _=False: slot())
        return button

    def set_device(self, ok: bool, text: str):
        color = OK_COLOR if ok else ERR_COLOR
        c = QColor(color)
        self.pill.setText(f"●  {text.upper()}")
        self.pill.setStyleSheet(
            f"color: {color}; background: rgba({c.red()},{c.green()},"
            f"{c.blue()},28); border: 1px solid rgba({c.red()},{c.green()},"
            f"{c.blue()},90); border-radius: 11px; padding: 4px 12px;")

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        handle = self.window().windowHandle()
        if handle is None or not handle.startSystemMove():
            self._drag = (event.globalPosition().toPoint()
                          - self.window().frameGeometry().topLeft())

    def mouseMoveEvent(self, event):
        if self._drag is not None:
            self.window().move(event.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, event):
        self._drag = None


def card() -> QFrame:
    frame = QFrame()
    frame.setObjectName("card")
    return frame


def card_title(text: str) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(10)
    bar = QFrame()
    bar.setObjectName("bar")
    bar.setFixedSize(4, 16)
    row.addWidget(bar)
    label = QLabel(text.upper())
    label.setFont(styled_font(10, QFont.Weight.Black, 2.2))
    row.addWidget(label)
    row.addStretch()
    return row


def load_config() -> dict:
    cfg = dict(DEFAULTS)
    try:
        data = json.loads(CONFIG.read_text())
        if QColor(data.get("color", cfg["color"])).isValid():
            cfg.update({k: v for k, v in data.items()
                        if k in cfg and type(v) is type(cfg[k])})
    except FileNotFoundError:
        pass
    except (OSError, ValueError, TypeError, AttributeError) as err:
        log.warning("Configuration illisible, valeurs par défaut : %s", err)
    cfg["custom"] = [c for c in cfg["custom"]
                     if isinstance(c, str) and QColor(c).isValid()
                     ][:MAX_BUTTONS - len(PRESETS)]
    return cfg


class Window(QWidget):
    RADIUS = 16

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Clavier Gigabyte")
        self.setWindowFlags(Qt.WindowType.Window |
                            Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.cfg = load_config()
        Theme.accent = accent_of(self.cfg["color"])
        self._qss_accent = None
        self.hue = 0.0
        self.device = LampArray.find()
        self.debounce = QTimer(self, singleShot=True, interval=100)
        self.debounce.timeout.connect(self.apply)
        self.cycle = QTimer(self, interval=50)
        self.cycle.timeout.connect(self.step)
        self.theme_timer = QTimer(self, singleShot=True, interval=40)
        self.theme_timer.timeout.connect(self.apply_theme)
        self.status_timer = QTimer(self, singleShot=True, interval=4500)
        self.status_timer.timeout.connect(self._show_base_status)
        self.base_status = ("", True)
        self.swatches = []
        self._build_ui()
        self._build_tray()
        self.apply_theme()
        self._check()
        self.refresh()

    # --- construction ------------------------------------------------------
    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.titlebar = TitleBar(self)
        outer.addWidget(self.titlebar)
        body = QVBoxLayout()
        body.setContentsMargins(20, 10, 20, 8)
        body.setSpacing(14)
        outer.addLayout(body)

        # Héros : état + aperçu du clavier
        hero = card()
        hl = QVBoxLayout(hero)
        hl.setContentsMargins(20, 16, 20, 12)
        hl.setSpacing(6)
        top = QHBoxLayout()
        info = QVBoxLayout()
        info.setSpacing(2)
        info.addWidget(heading("Rétroéclairage · Gaming A16"))
        self.state_label = big_label(size=19, weight=QFont.Weight.Black)
        info.addWidget(self.state_label)
        top.addLayout(info)
        top.addStretch()
        self.power_label = big_label(size=11, weight=QFont.Weight.Black)
        top.addWidget(self.power_label)
        top.addSpacing(8)
        self.power = Toggle()
        self.power.setToolTip("Allumer / éteindre le rétroéclairage")
        self.power.clicked.connect(self.set_power)
        top.addWidget(self.power)
        hl.addLayout(top)
        self.preview = KeyboardPreview()
        hl.addWidget(self.preview, 1)
        body.addWidget(hero, 1)

        row = QHBoxLayout()
        row.setSpacing(14)
        body.addLayout(row)

        # Carte couleur
        color_card = card()
        cl = QVBoxLayout(color_card)
        cl.setContentsMargins(20, 16, 20, 18)
        cl.setSpacing(14)
        cl.addLayout(card_title("Couleur"))
        inner = QHBoxLayout()
        inner.setSpacing(22)
        cl.addLayout(inner)
        self.wheel = ColorWheel(196)
        self.wheel.setToolTip("Glisser pour choisir la teinte")
        self.wheel.picked.connect(lambda c: self.set_color(c, debounced=True))
        self.wheel.committed.connect(self.set_color)
        inner.addWidget(self.wheel, 0, Qt.AlignmentFlag.AlignTop)
        side = QVBoxLayout()
        side.setSpacing(8)
        inner.addLayout(side)
        side.addWidget(heading("Préréglages & favoris"))
        self.grid = QGridLayout()
        self.grid.setSpacing(6)
        self.grid.setContentsMargins(0, 0, 0, 0)
        side.addLayout(self.grid)
        side.addSpacing(6)
        side.addWidget(heading("Code hexadécimal"))
        hex_row = QHBoxLayout()
        hex_row.setSpacing(8)
        self.chip = QFrame()
        self.chip.setFixedSize(36, 36)
        hex_row.addWidget(self.chip)
        self.hex = QLineEdit(maxLength=7)
        self.hex.setFont(styled_font(11, QFont.Weight.Bold, 1.0, mono=True))
        self.hex.setFixedHeight(36)
        self.hex.editingFinished.connect(self.hex_edited)
        hex_row.addWidget(self.hex, 1)
        more = QPushButton("···")
        more.setFixedSize(44, 36)
        more.setToolTip("Sélecteur de couleur avancé")
        more.setCursor(Qt.CursorShape.PointingHandCursor)
        more.clicked.connect(lambda _=False: self.pick())
        hex_row.addWidget(more)
        side.addLayout(hex_row)
        side.addStretch()
        row.addWidget(color_card, 11)

        # Carte effets
        fx = card()
        fl = QVBoxLayout(fx)
        fl.setContentsMargins(20, 16, 20, 18)
        fl.setSpacing(10)
        fl.addLayout(card_title("Effets"))
        seg = QHBoxLayout()
        seg.setSpacing(8)
        self.mode_static = QPushButton("STATIQUE")
        self.mode_static.setObjectName("seg")
        self.mode_cham = QPushButton("CAMÉLÉON")
        self.mode_cham.setObjectName("cham")
        self.mode_cham.setToolTip("Cycle arc-en-ciel continu")
        for button, slot in ((self.mode_static, self.choose_static),
                             (self.mode_cham, self.choose_chameleon)):
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False, s=slot: s())
            seg.addWidget(button)
        fl.addLayout(seg)
        fl.addSpacing(4)

        head = QHBoxLayout()
        head.addWidget(heading("Luminosité"))
        head.addStretch()
        self.level_value = big_label(size=15, weight=QFont.Weight.Black)
        head.addWidget(self.level_value)
        fl.addLayout(head)
        self.level = GlowSlider(0, 255, self.cfg["intensity"])
        self.level.valueChanged.connect(self.set_intensity)
        fl.addWidget(self.level)

        head = QHBoxLayout()
        head.addWidget(heading("Vitesse du Caméléon"))
        head.addStretch()
        self.speed_value = big_label(size=15, weight=QFont.Weight.Black)
        head.addWidget(self.speed_value)
        fl.addLayout(head)
        self.speed = GlowSlider(1, 100, self.cfg["speed"], rainbow=True)
        self.speed.valueChanged.connect(self.set_speed)
        fl.addWidget(self.speed)
        fl.addStretch()
        sep = QFrame()
        sep.setObjectName("sep")
        sep.setFixedHeight(1)
        fl.addWidget(sep)
        startup = QPushButton("⟲   Appliquer la couleur de démarrage")
        startup.setObjectName("ghost")
        startup.setCursor(Qt.CursorShape.PointingHandCursor)
        startup.setToolTip("gigabyte-kbd startup")
        startup.clicked.connect(lambda _=False: self.startup())
        fl.addWidget(startup)
        row.addWidget(fx, 9)

        # Pied de page
        foot = QHBoxLayout()
        foot.setContentsMargins(24, 0, 24, 12)
        self.status_dot = QLabel("●")
        foot.setSpacing(8)
        foot.addWidget(self.status_dot)
        self.status = QLabel()
        self.status.setFont(styled_font(9))
        foot.addWidget(self.status, 1)
        version = QLabel(f"v{VERSION}  ·  gigabyte-kbd")
        version.setFont(styled_font(8.5))
        version.setStyleSheet(f"color: {DIM};")
        foot.addWidget(version)
        outer.addLayout(foot)
        self.setFixedSize(1000, 790)
        self.themed = [self.power, self.level, self.speed, self.wheel,
                       self.preview]

    def _build_tray(self):
        self.tray = QSystemTrayIcon(self)
        self.menu = QMenu()
        self.menu.addAction("Afficher la fenêtre", self.toggle_window)
        self.menu.addSeparator()
        self.menu.addAction("Allumer", lambda: self.set_power(True))
        self.menu.addAction("Éteindre", lambda: self.set_power(False))
        self.favorites = self.menu.addMenu("Favoris")
        self.chameleon_action = QAction(self.menu)
        self.chameleon_action.triggered.connect(lambda _: self.toggle_chameleon())
        self.menu.addAction(self.chameleon_action)
        self.menu.addSeparator()
        self.menu.addAction("Quitter", QApplication.quit)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self.tray_clicked)
        self.tray.setIcon(app_icon(accent_of(self.cfg["color"])))
        self.tray.show()
        self.fill_colors()

    # --- thème et état -----------------------------------------------------
    def apply_theme(self):
        name = Theme.accent.name()
        if name != self._qss_accent:
            self._qss_accent = name
            QApplication.instance().setStyleSheet(build_qss(Theme.accent))

    def set_accent(self, color, restyle=True):
        Theme.accent = accent_of(color)
        for widget in self.themed + self.swatches:
            widget.update()
        self.update()
        if restyle and Theme.accent.name() != self._qss_accent:
            self.theme_timer.start()

    def set_status(self, text: str, ok=True, transient=True):
        color = MUTED if ok else ERR_COLOR
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {color};")
        dot = OK_COLOR if ok else ERR_COLOR
        self.status_dot.setStyleSheet(f"color: {dot};")
        if transient:
            self.status_timer.start()

    def _show_base_status(self):
        self.set_status(*self.base_status, transient=False)

    def _check(self):
        problems = []
        if not os.access(CLI, os.X_OK):
            problems.append(f"{CLI} absent ou non exécutable")
        if self.device is None:
            problems.append("clavier LampArray 0414 (8104/8105) non détecté")
        elif not self.device.writable():
            problems.append(f"pas de droits sur {self.device.path}")
        for problem in problems:
            log.error(problem)
        if problems:
            self.base_status = ("Erreur : " + " ; ".join(problems), False)
        else:
            self.base_status = (f"Clavier détecté · {self.device.path}", True)
        self._show_base_status()
        usable = self.device is not None and self.device.writable()
        if self.device is None:
            self.titlebar.set_device(False, "Non détecté")
        elif not usable:
            self.titlebar.set_device(False, "Accès refusé")
        else:
            self.titlebar.set_device(True, "Connecté")
        self.mode_cham.setEnabled(usable)
        self.chameleon_action.setEnabled(usable)

    def run_cli(self, *args) -> bool:
        log.info("gigabyte-kbd %s", " ".join(args))
        env = dict(os.environ)
        if self.device is not None and self.device.pid is not None:
            # Force le PID détecté : un product_id obsolète dans
            # gigabyte-kbd.conf (ex. 8104 après une mise à jour du firmware
            # qui l'a passé à 8105) ferait échouer le CLI (« device not
            # found »). Le CLI réécrit alors ce PID dans sa config.
            env["GIGABYTE_KBD_VID"] = f"{VENDOR_ID:04x}"
            env["GIGABYTE_KBD_PID"] = f"{self.device.pid:04x}"
        try:
            subprocess.run([CLI, *args], check=True, capture_output=True,
                           text=True, timeout=5, env=env)
            return True
        except (OSError, subprocess.SubprocessError) as err:
            detail = getattr(err, "stderr", None) or err
            log.error("Échec : %s", detail)
            self.set_status(f"Erreur : {str(detail).strip()}", ok=False)
            return False

    def apply(self):
        """Applique l'état fixe (le CLI enregistre le dernier état)."""
        self.save()
        if self.cycle.isActive():
            return
        if self.cfg["on"]:
            self.run_cli("color", self.cfg["color"][1:],
                         "--intensity", str(self.cfg["intensity"]))
        else:
            self.run_cli("off")

    def refresh(self):
        on, color = self.cfg["on"], self.cfg["color"]
        active = self.cycle.isActive()
        self.power.setChecked(on)
        self.power_label.setText("ON" if on else "OFF")
        self.power_label.setStyleSheet(
            f"color: {accent_of(color).name() if on else DIM};")
        if not self.hex.hasFocus():
            self.hex.setText(color.upper())
        self.chip.setStyleSheet(
            f"background: {color}; border-radius: 9px;"
            f"border: 1px solid rgba(255,255,255,40);")
        if not self.wheel.dragging:
            self.wheel.set_color(color)
        for swatch in self.swatches:
            swatch.selected = swatch.color == color and not active
            swatch.update()
        pct = round(self.cfg["intensity"] * 100 / 255)
        self.level_value.setText(f"{pct} %")
        self.speed_value.setText(str(self.cfg["speed"]))
        self.mode_static.setChecked(not active)
        self.mode_cham.setChecked(active)
        if not on:
            state = "Éteint"
        elif active:
            state = "Caméléon  ·  arc-en-ciel"
        else:
            state = f"Statique  ·  {color.upper()}"
        self.state_label.setText(state)
        text = "Couper le mode Caméléon" if active else "Activer le mode Caméléon"
        self.chameleon_action.setText(text)
        self.tray.setIcon(app_icon(accent_of(color) if on else OFF_COLOR))
        tip = "Caméléon" if active else color if on else "éteint"
        self.tray.setToolTip(f"Clavier : {tip}")
        self.setWindowIcon(app_icon(accent_of(color)))
        self.titlebar.logo.setPixmap(
            app_icon(accent_of(color)).pixmap(32, 32))
        self.preview.set_state(color, self.cfg["intensity"], on, live=active)
        self.set_accent(color)

    # --- actions -----------------------------------------------------------
    def stop_chameleon(self):
        self.cycle.stop()
        if self.device:
            self.device.close()

    def set_power(self, on: bool):
        self.stop_chameleon()
        self.cfg["on"] = on
        if on and self.cfg["chameleon"] and self.mode_cham.isEnabled():
            self.save()
            self.start_chameleon()
            return
        self.apply()
        self.refresh()

    def set_color(self, color: str, debounced=False):
        self.stop_chameleon()
        self.cfg.update(color=color.lower(), on=True, chameleon=False)
        if debounced:
            self.debounce.start()
        else:
            self.debounce.stop()
            self.apply()
        self.refresh()

    def set_intensity(self, value: int):
        self.cfg["intensity"] = value
        self.refresh()
        self.debounce.start()

    def set_speed(self, value: int):
        self.cfg["speed"] = value
        self.speed_value.setText(str(value))
        self.debounce.start()

    def choose_static(self):
        if self.cycle.isActive():
            self.toggle_chameleon()
        else:
            self.refresh()

    def choose_chameleon(self):
        if not self.cycle.isActive():
            self.start_chameleon()
        self.refresh()

    def pick(self):
        color = QColorDialog.getColor(
            QColor(self.cfg["color"]), self, "Couleur personnalisée",
            QColorDialog.ColorDialogOption.DontUseNativeDialog)
        if color.isValid():
            self.set_color(color.name())

    def hex_edited(self):
        text = "#" + self.hex.text().strip().lstrip("#")
        if len(text) == 7 and QColor(text).isValid():
            if text.lower() != self.cfg["color"]:
                self.set_color(text)
                return
        self.hex.setText(self.cfg["color"].upper())

    def fill_colors(self):
        """Reconstruit les pastilles de couleur et le menu Favoris."""
        for swatch in self.swatches:
            self.grid.removeWidget(swatch)
            swatch.hide()
            swatch.deleteLater()
        self.swatches = []
        entries = [(name, color, False) for name, color in PRESETS.items()]
        entries += [(f"Favori {c.upper()}", c, True) for c in self.cfg["custom"]]
        for name, color, custom in entries:
            swatch = Swatch(color)
            swatch.setToolTip(f"{name}\nClic droit pour supprimer" if custom
                              else name)
            swatch.clicked.connect(lambda _=False, c=color: self.set_color(c))
            if custom:
                swatch.setContextMenuPolicy(
                    Qt.ContextMenuPolicy.CustomContextMenu)
                swatch.customContextMenuRequested.connect(
                    lambda _, c=color: self.remove_custom(c))
            self.swatches.append(swatch)
        if len(entries) < MAX_BUTTONS:
            add = Swatch(None)
            add.setToolTip("Ajouter la couleur actuelle aux favoris")
            add.clicked.connect(lambda _=False: self.add_custom())
            self.swatches.append(add)
        for i, swatch in enumerate(self.swatches):
            self.grid.addWidget(swatch, i // 6, i % 6)
        self.favorites.clear()
        favs = [(c.upper(), c) for c in self.cfg["custom"]]
        favs += PRESETS.items()
        for name, color in favs[:6]:
            self.favorites.addAction(app_icon(color), name,
                                     lambda _=False, c=color: self.set_color(c))
        if hasattr(self, "mode_static"):
            self.refresh()

    def add_custom(self):
        color, custom = self.cfg["color"], self.cfg["custom"]
        if color in custom or color in PRESETS.values():
            self.set_status("Cette couleur a déjà une pastille.")
        elif len(PRESETS) + len(custom) >= MAX_BUTTONS:
            self.set_status("10 couleurs maximum : clic droit sur un favori "
                            "pour le supprimer.")
        else:
            self.cfg["custom"] = [*custom, color]
            self.fill_colors()
            self.save()
            self.set_status(f"{color.upper()} ajoutée aux favoris.")

    def remove_custom(self, color):
        self.cfg["custom"] = [c for c in self.cfg["custom"] if c != color]
        self.fill_colors()
        self.save()
        self.set_status(f"{color.upper()} retirée des favoris.")

    def toggle_chameleon(self):
        if self.cycle.isActive():
            self.stop_chameleon()
            self.cfg["chameleon"] = False
            self.apply()
            self.refresh()
        else:
            self.start_chameleon()

    def start_chameleon(self):
        self.debounce.stop()
        try:
            self.device.open()
        except (OSError, AttributeError) as err:
            self.hid_error(err)
            return
        self.cfg.update(on=True, chameleon=True)
        self.save()
        self.hue = max(QColor(self.cfg["color"]).hsvHueF(), 0.0)
        self.cycle.start()
        self.refresh()

    def step(self):
        # vitesse 1 : ~100 s par cycle ; vitesse 100 : ~1 s
        self.hue = (self.hue + self.cfg["speed"] * 0.0005) % 1.0
        color = QColor.fromHsvF(self.hue, 1.0, 1.0)
        try:
            self.device.set_color(color.red(), color.green(), color.blue(),
                                  self.cfg["intensity"])
        except OSError as err:  # ex. retour de veille
            self.hid_error(err)
            return
        if self.isVisible():  # aucun rendu quand la fenêtre est cachée
            self.preview.set_live(color)
            self.set_accent(color, restyle=False)
            self.power_label.setStyleSheet(f"color: {color.name()};")

    def hid_error(self, err):
        log.error("Erreur HID : %s", err)
        self.stop_chameleon()
        self.device = LampArray.find()
        self._check()
        self.set_status(f"Erreur HID : {err}", ok=False)
        self.apply()
        self.refresh()

    def startup(self):
        self.stop_chameleon()
        self.debounce.stop()
        if self.run_cli("startup"):
            self.cfg.update(on=True, chameleon=False)
            self.save()
            self.set_status("Couleur de démarrage appliquée.")
        self.refresh()

    def save(self):
        try:
            CONFIG.parent.mkdir(parents=True, exist_ok=True)
            CONFIG.write_text(json.dumps(self.cfg, indent=2))
        except OSError as err:
            log.error("Sauvegarde impossible : %s", err)

    def shutdown(self):
        pending = self.debounce.isActive() or self.cycle.isActive()
        self.debounce.stop()
        self.stop_chameleon()
        if pending:
            self.apply()
        self.save()

    # --- fenêtre -----------------------------------------------------------
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        grad = QLinearGradient(0, 0, 0, self.height())
        grad.setColorAt(0, QColor("#0d0f15"))
        grad.setColorAt(1, QColor("#07080c"))
        p.setPen(QPen(QColor("#232836"), 1))
        p.setBrush(grad)
        p.drawRoundedRect(rect, self.RADIUS, self.RADIUS)
        # lueur d'accent en haut de la fenêtre
        path = QPainterPath()
        path.addRoundedRect(rect, self.RADIUS, self.RADIUS)
        p.setClipPath(path)
        glow = QRadialGradient(self.width() / 2, -40, self.width() * 0.6)
        glow.setColorAt(0, alpha(Theme.accent, 0.20))
        glow.setColorAt(1, alpha(Theme.accent, 0.0))
        brush = QBrush(glow)
        c = QPointF(self.width() / 2, -40)
        brush.setTransform(QTransform().translate(c.x(), c.y())
                           .scale(1, 0.45).translate(-c.x(), -c.y()))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(brush)
        p.drawRect(self.rect())
        line = QLinearGradient(0, 0, self.width(), 0)
        line.setColorAt(0, alpha(Theme.accent, 0))
        line.setColorAt(0.5, alpha(Theme.accent, 0.9))
        line.setColorAt(1, alpha(Theme.accent, 0))
        p.setPen(QPen(QBrush(line), 2))
        p.drawLine(QPointF(self.RADIUS, 1), QPointF(self.width() - self.RADIUS, 1))

    def toggle_window(self):
        if self.isVisible():
            self.hide()
        else:
            self.showNormal()
            self.raise_()
            self.activateWindow()

    def tray_clicked(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.toggle_window()

    def closeEvent(self, event):
        if QApplication.instance().isSavingSession() or not QSystemTrayIcon.isSystemTrayAvailable():
            event.accept()
            QApplication.quit()
        else:
            event.ignore()
            self.hide()


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    app = QApplication(sys.argv)
    app.setDesktopFileName("gigabyte-kbd-gui")
    app.setApplicationDisplayName("Clavier Gigabyte")
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    app.setPalette(dark_palette())
    font = QFont()
    font.setFamilies(["Inter", "Noto Sans", "Cantarell", "DejaVu Sans"])
    font.setPointSizeF(10)
    app.setFont(font)
    runtime = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.RuntimeLocation)
    lock = QLockFile(f"{runtime}/gigabyte-kbd-gui.lock")
    if not lock.tryLock():
        log.warning("L'application est déjà lancée (voir la zone de notification).")
        return 0
    window = Window()
    if CONFIG.exists():  # le clavier oublie sa couleur à l'arrêt
        window.set_power(window.cfg["on"])
    app.aboutToQuit.connect(window.shutdown)
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: app.quit())
    heartbeat = QTimer(interval=500)  # laisse Python traiter les signaux
    heartbeat.timeout.connect(lambda: None)
    heartbeat.start()
    if "--tray" not in sys.argv or not QSystemTrayIcon.isSystemTrayAvailable():
        window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
