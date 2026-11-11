from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget


class RegionSelector(QWidget):
    """Translucent overlay over the primary screen; drag to select a rectangle."""

    region_selected = Signal(QRect)
    cancelled = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setCursor(Qt.CursorShape.CrossCursor)

        # Cover the primary screen. Not showFullScreen(): on macOS that opens a new Space.
        self.setGeometry(QGuiApplication.primaryScreen().geometry())

        self.start: QPoint | None = None
        self.end: QPoint | None = None

    def selection(self) -> QRect:
        if self.start is None or self.end is None:
            return QRect()
        # Build from min corner + size; QRect(p1, p2).normalized() is off by one
        # when dragging up/left because QRect's bottomRight is inclusive.
        x, y = min(self.start.x(), self.end.x()), min(self.start.y(), self.end.y())
        w, h = abs(self.end.x() - self.start.x()), abs(self.end.y() - self.start.y())
        return QRect(x, y, w, h)

    #  mouse events

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.start = event.position().toPoint()
            self.end = self.start
            self.update()

    def mouseMoveEvent(self, event) -> None:
        if self.start is not None:
            self.end = event.position().toPoint()
            self.update()  # schedules a paintEvent

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self.start is None:
            return
        self.end = event.position().toPoint()
        rect = self.selection()
        self.close()
        if rect.width() > 1 and rect.height() > 1:
            # Widget coords → global (screen) coords, in logical points.
            self.region_selected.emit(rect.translated(self.geometry().topLeft()))
        else:
            self.cancelled.emit()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.close()
            self.cancelled.emit()

    # drawing

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 100))  # dim everything

        rect = self.selection()
        if not rect.isNull():
            # Punch a clear hole where the selection is.
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            painter.fillRect(rect, Qt.GlobalColor.transparent)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            painter.setPen(QPen(QColor(0, 160, 255), 1))
            painter.drawRect(rect.adjusted(0, 0, -1, -1))
