"""The Screen Scribe glyph: four corner brackets (a screen selection) around
lines of text. Drawn in code so there are no image files to keep in sync.

Used by the menu-bar icon (tray.py, 2 bold lines) and the app icon
(packaging/make_icon.py, 3 lines on an indigo-to-violet background).
"""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen

# App icon background, sampled from the chosen design (top → bottom).
APP_TOP = QColor("#7666F3")
APP_MIDDLE = QColor("#5D4AEB")
APP_BOTTOM = QColor("#3A2BB0")

# Text lines as (left, right) fractions of the glyph width.
APP_LINES = ((0.27, 0.66), (0.27, 0.75), (0.27, 0.58))
MENU_BAR_LINES = ((0.27, 0.73), (0.27, 0.73))


def draw_glyph(
    painter: QPainter,
    box: QRectF,
    color: QColor,
    lines: tuple[tuple[float, float], ...],
    stroke: float,
    arm: float = 0.3,
    line_stroke: float | None = None,
) -> None:
    """Draw the glyph inside the square `box`.

    stroke: bracket line width as a fraction of the box size.
    arm: how far each bracket reaches along an edge (fraction of the box).
    line_stroke: text-line width (fraction); defaults to a bit thicker than
    the brackets so the text reads as the content.
    """
    size = box.width()
    width = stroke * size
    inset = width / 2  # keep the whole stroke inside the box
    left, top = box.left() + inset, box.top() + inset
    right, bottom = box.right() - inset, box.bottom() - inset
    reach = arm * size
    radius = min(reach * 0.45, size * 0.12)

    pen = QPen(color, width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    # One rounded L per corner: (corner x, corner y, x direction, y direction).
    for cx, cy, dx, dy in (
        (left, top, 1, 1),
        (right, top, -1, 1),
        (left, bottom, 1, -1),
        (right, bottom, -1, -1),
    ):
        path = QPainterPath(QPointF(cx, cy + dy * reach))
        path.lineTo(cx, cy + dy * radius)
        path.quadTo(cx, cy, cx + dx * radius, cy)
        path.lineTo(cx + dx * reach, cy)
        painter.drawPath(path)

    # Text lines, vertically centred.
    thickness = (line_stroke if line_stroke is not None else stroke * 1.15) * size
    gap = thickness * 0.75
    block = len(lines) * thickness + (len(lines) - 1) * gap
    y = box.center().y() - block / 2 + thickness / 2
    text_pen = QPen(color, thickness)
    text_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(text_pen)
    for start, end in lines:
        painter.drawLine(
            QPointF(box.left() + start * size + thickness / 2, y),
            QPointF(box.left() + end * size - thickness / 2, y),
        )
        y += thickness + gap


def draw_session_glyph(painter: QPainter, box: QRectF, color: QColor, stroke: float = 0.12) -> None:
    """A rounded card with two lines: "the session's text" (toolbar button)."""
    size = box.width()
    width = stroke * size
    pen = QPen(color, width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    card = box.adjusted(width / 2, size * 0.14, -width / 2, -size * 0.14)
    painter.drawRoundedRect(card, size * 0.2, size * 0.2)
    for y in (0.42, 0.6):
        painter.drawLine(
            QPointF(box.left() + size * 0.3, box.top() + size * y),
            QPointF(box.left() + size * 0.7, box.top() + size * y),
        )


def draw_app_icon(painter: QPainter, size: float) -> None:
    """Full app icon on a `size`×`size` canvas (macOS grid: ~10% margin)."""
    scale = size / 1024
    painter.save()
    painter.scale(scale, scale)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    tile = QRectF(100, 100, 824, 824)
    background = QLinearGradient(tile.topLeft(), tile.bottomRight())
    background.setColorAt(0.0, APP_TOP)
    background.setColorAt(0.5, APP_MIDDLE)
    background.setColorAt(1.0, APP_BOTTOM)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(background)
    painter.drawRoundedRect(tile, 185, 185)

    glyph = 360  # ~44% of the tile, as in the design
    box = QRectF(512 - glyph / 2, 512 - glyph / 2, glyph, glyph)
    draw_glyph(painter, box, QColor("white"), APP_LINES, stroke=0.1, line_stroke=0.1)
    painter.restore()


def draw_menu_bar_glyph(painter: QPainter, size: float) -> None:
    """Menu-bar version: bolder, 2 lines, black (macOS recolours it)."""
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    margin = size * 0.06
    box = QRectF(margin, margin, size - 2 * margin, size - 2 * margin)
    draw_glyph(painter, box, QColor("black"), MENU_BAR_LINES, stroke=0.13, line_stroke=0.13)
