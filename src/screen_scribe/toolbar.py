"""The floating toolbar: grip · Capture · Session (count) · status · ✕.

Only looks and input live here. What the buttons do and which status to
show is decided by app.MainWindow (a Toolbar subclass).

Everything is painted in code with the app's colours, so it matches the
icons and needs no image files.
"""

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QLabel, QWidget

from screen_scribe.icons import MENU_BAR_LINES, draw_glyph, draw_session_glyph

# Colour scheme (from the design).
VIOLET = QColor("#8b7bff")
INDIGO = QColor("#5b45f0")
DEEP_INDIGO = QColor("#3a2bc4")
INK = QColor("#1a1630")
TEXT = QColor("#f4f2ff")
MUTED = QColor("#aaa4cc")
MINT = QColor("#34d399")
ROSE = QColor("#ff6b81")

BAR_HEIGHT = 48
PILL_HEIGHT = 32
CAPTURED_MS = 1500  # how long "Captured" stays before going back to Ready

READY, READING, CAPTURED, FAILED = "ready", "reading", "captured", "failed"
STATUS_TEXT = {READY: "Ready", READING: "Reading…", CAPTURED: "Captured", FAILED: "OCR failed"}


def ui_font(size: float, weight: QFont.Weight = QFont.Weight.DemiBold) -> QFont:
    font = QFont()  # the system font (SF Pro on macOS)
    font.setPointSizeF(size)
    font.setWeight(weight)
    return font


def with_alpha(color: QColor, alpha: int) -> QColor:
    faded = QColor(color)
    faded.setAlpha(alpha)
    return faded


class CaptureButton(QAbstractButton):
    """The one bright element: violet-to-indigo pill, bracket glyph, "Capture"."""

    def __init__(self) -> None:
        super().__init__()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Capture a region of the screen (Esc cancels)")
        self.font_ = ui_font(13)
        text_width = QFontMetrics(self.font_).horizontalAdvance("Capture")
        self.setFixedSize(12 + 16 + 7 + text_width + 14, PILL_HEIGHT)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect())
        fill = QLinearGradient(rect.topLeft(), rect.bottomRight())
        if self.isDown():
            fill.setColorAt(0, INDIGO)
            fill.setColorAt(1, DEEP_INDIGO)
        elif self.underMouse():
            fill.setColorAt(0, VIOLET.lighter(108))
            fill.setColorAt(1, INDIGO.lighter(112))
        else:
            fill.setColorAt(0, VIOLET)
            fill.setColorAt(1, INDIGO)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(rect, PILL_HEIGHT / 2, PILL_HEIGHT / 2)

        glyph = QRectF(12, (PILL_HEIGHT - 16) / 2, 16, 16)
        draw_glyph(p, glyph, TEXT, MENU_BAR_LINES, stroke=0.13, line_stroke=0.13)
        p.setPen(TEXT)
        p.setFont(self.font_)
        p.drawText(rect.adjusted(12 + 16 + 7, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, "Capture")

    def enterEvent(self, event) -> None:
        self.update()

    def leaveEvent(self, event) -> None:
        self.update()


class SessionButton(QAbstractButton):
    """Dark pill: session glyph + white badge with the number of captures."""

    def __init__(self) -> None:
        super().__init__()
        self.count = 0
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.badge_font = ui_font(10.5, QFont.Weight.Bold)
        self.setFixedSize(66, PILL_HEIGHT)
        self.set_count(0)

    def set_count(self, count: int) -> None:
        self.count = count
        noun = "capture" if count == 1 else "captures"
        self.setToolTip(f"Open the session ({count} {noun})")
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect())
        base = QColor("#2b2648")
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(base.lighter(125) if self.underMouse() or self.isDown() else base)
        p.drawRoundedRect(rect, PILL_HEIGHT / 2, PILL_HEIGHT / 2)

        if self.count:
            icon = QRectF(13, (PILL_HEIGHT - 16) / 2, 16, 16)
        else:
            icon = QRectF((rect.width() - 16) / 2, (PILL_HEIGHT - 16) / 2, 16, 16)
        draw_session_glyph(p, icon, TEXT)
        if self.count:
            label = str(self.count) if self.count < 100 else "99+"
            diameter = 19
            width = max(diameter, QFontMetrics(self.badge_font).horizontalAdvance(label) + 9)
            badge = QRectF(rect.width() - 9 - width, (PILL_HEIGHT - diameter) / 2, width, diameter)
            p.setBrush(TEXT)
            p.drawRoundedRect(badge, diameter / 2, diameter / 2)
            p.setPen(DEEP_INDIGO)
            p.setFont(self.badge_font)
            p.drawText(badge, Qt.AlignmentFlag.AlignCenter, label)

    def enterEvent(self, event) -> None:
        self.update()

    def leaveEvent(self, event) -> None:
        self.update()


class CloseButton(QAbstractButton):
    """✕: hides the toolbar (menu bar → Show Panel brings it back)."""

    def __init__(self) -> None:
        super().__init__()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Hide the toolbar (menu bar → Show Panel brings it back)")
        self.setFixedSize(26, 26)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        hovered = self.underMouse() or self.isDown()
        if hovered:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(with_alpha(TEXT, 28))
            p.drawEllipse(QRectF(self.rect()))
        pen = QPen(TEXT if hovered else MUTED, 1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        c, r = QPointF(13, 13), 4.6
        p.drawLine(c + QPointF(-r, -r), c + QPointF(r, r))
        p.drawLine(c + QPointF(-r, r), c + QPointF(r, -r))

    def enterEvent(self, event) -> None:
        self.update()

    def leaveEvent(self, event) -> None:
        self.update()


class Grip(QWidget):
    """Six dots. Mouse events fall through to the toolbar, which does the dragging."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(12, 22)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setToolTip("Drag to move")

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(with_alpha(MUTED, 190))
        for col in (3.5, 8.5):
            for row in (5, 11, 17):
                p.drawEllipse(QPointF(col, row), 1.6, 1.6)

    def mousePressEvent(self, event) -> None:
        event.ignore()  # let the toolbar handle the drag

    def mouseMoveEvent(self, event) -> None:
        event.ignore()

    def mouseReleaseEvent(self, event) -> None:
        event.ignore()


class Divider(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(1, 20)

    def paintEvent(self, event) -> None:
        QPainter(self).fillRect(self.rect(), with_alpha(MUTED, 70))


class StatusIcon(QWidget):
    """Mint dot (ready), spinner (reading), check (captured), rose dot (failed)."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(14, 14)
        self.state = READY
        self.angle = 0
        self.spin = QTimer(self)
        self.spin.setInterval(40)
        self.spin.timeout.connect(self._turn)

    def set_state(self, state: str) -> None:
        self.state = state
        if state == READING:
            self.spin.start()
        else:
            self.spin.stop()
        self.update()

    def _turn(self) -> None:
        self.angle = (self.angle + 24) % 360
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QPointF(7, 7)
        if self.state in (READY, FAILED):
            p.setPen(Qt.PenStyle.NoPen)
            color = MINT if self.state == READY else ROSE
            p.setBrush(with_alpha(color, 60))  # soft halo
            p.drawEllipse(c, 6, 6)
            p.setBrush(color)
            p.drawEllipse(c, 3.8, 3.8)
        elif self.state == READING:
            ring = QRectF(1.5, 1.5, 11, 11)
            p.setPen(QPen(with_alpha(MUTED, 70), 1.8))
            p.drawEllipse(ring)
            arc = QPen(TEXT, 1.8)
            arc.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(arc)
            p.drawArc(ring, -self.angle * 16, 100 * 16)  # Qt angles are in 1/16°
        else:  # CAPTURED: check mark
            pen = QPen(MINT, 2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.drawPolyline([QPointF(2.5, 7.5), QPointF(5.8, 10.6), QPointF(11.5, 3.8)])


class Toolbar(QWidget):
    """Compact floating bar (~350 × 48), draggable anywhere, rounded, ink-coloured."""

    capture_clicked = Signal()
    session_clicked = Signal()
    moved = Signal(QPoint)  # after the user drags it somewhere

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Screen Scribe")
        # Frameless Tool window (NSPanel on macOS) that stays on top; the
        # rounded bar is painted, the rest of the window is transparent.
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        # Keep it visible while you read in another app.
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)

        self.grip = Grip()
        self.capture_button = CaptureButton()
        self.session_button = SessionButton()
        self.status_icon = StatusIcon()
        self.status_text = QLabel(STATUS_TEXT[READY])
        self.status_text.setFont(ui_font(12.5, QFont.Weight.Medium))
        self.status_text.setStyleSheet(f"color: {TEXT.name()}; background: transparent;")
        # Fixed width so the bar doesn't change size between states.
        metrics = QFontMetrics(self.status_text.font())
        self.status_text.setFixedWidth(
            max(metrics.horizontalAdvance(text) for text in [*STATUS_TEXT.values(), "Save failed"]) + 4
        )
        self.close_button = CloseButton()

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 8, 8, 8)
        layout.setSpacing(6)
        layout.addWidget(self.grip)
        layout.addWidget(self.capture_button)
        layout.addWidget(self.session_button)
        layout.addSpacing(2)
        layout.addWidget(Divider())
        layout.addSpacing(2)
        layout.addWidget(self.status_icon)
        layout.addWidget(self.status_text)
        layout.addStretch(1)
        layout.addWidget(self.close_button)
        self.setFixedSize(layout.sizeHint().width(), BAR_HEIGHT)

        self.capture_button.clicked.connect(self.capture_clicked)
        self.session_button.clicked.connect(self.session_clicked)
        self.close_button.clicked.connect(self.hide)

        self._drag_from: QPoint | None = None
        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(180)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)

    def sizeHint(self) -> QSize:
        return self.size()

    # State shown in the bar

    def set_status(self, state: str, text: str | None = None) -> None:
        self.status_icon.set_state(state)
        self.status_text.setText(text or STATUS_TEXT[state])

    def set_count(self, count: int) -> None:
        self.session_button.set_count(count)

    def fade_in(self) -> None:
        """Show again after a capture, fading in instead of popping."""
        self.setWindowOpacity(0.0)
        self.show()
        self._fade.stop()
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.start()

    # Painting and dragging

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        bar = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(with_alpha(TEXT, 30), 1))
        p.setBrush(with_alpha(INK, 245))
        p.drawRoundedRect(bar, bar.height() / 2, bar.height() / 2)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_from = event.globalPosition().toPoint() - self.pos()
            self.grip.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_from is not None:
            self.move(event.globalPosition().toPoint() - self._drag_from)

    def mouseReleaseEvent(self, event) -> None:
        if self._drag_from is not None:
            self._drag_from = None
            self.grip.setCursor(Qt.CursorShape.OpenHandCursor)
            self.moved.emit(self.pos())
