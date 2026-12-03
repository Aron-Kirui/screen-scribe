"""Menu-bar icon (QSystemTrayIcon = an NSStatusItem on macOS)."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon


def _menu_bar_icon() -> QIcon:
    """A selection-frame glyph with text lines, drawn in code (no image file).

    Drawn black on transparent and marked as a mask ("template image"), so
    macOS recolours it for light/dark menu bars.
    """
    icon = QIcon()
    for scale in (1, 2):  # normal + Retina
        size = 18 * scale
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        p = QPainter(pixmap)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(scale, scale)
        pen = QPen(QColor("black"), 1.5)
        pen.setDashPattern([2, 1.5])
        p.setPen(pen)
        p.drawRoundedRect(QRectF(2, 2, 14, 14), 2, 2)  # dashed selection frame
        p.setPen(QPen(QColor("black"), 1.5))
        for y, w in ((6.5, 8), (9.5, 8), (12.5, 5)):  # "text" lines
            p.drawLine(5, int(y), 5 + w, int(y))
        p.end()
        icon.addPixmap(pixmap)
    icon.setIsMask(True)
    return icon


def create_tray(window) -> QSystemTrayIcon:
    """Menu-bar icon with Show Panel / Capture Region / Show Session / Quit."""
    tray = QSystemTrayIcon(_menu_bar_icon(), window)
    tray.setToolTip("Screen Scribe")

    menu = QMenu(window)
    show_action = QAction("Show Panel", menu)
    show_action.triggered.connect(window.show_panel)
    capture_action = QAction("Capture Region", menu)
    capture_action.triggered.connect(window.on_capture_clicked)
    session_action = QAction("Show Session", menu)
    session_action.triggered.connect(window.show_session)
    quit_action = QAction("Quit Screen Scribe", menu)
    quit_action.setShortcut("Ctrl+Q")  # shown as ⌘Q on macOS
    quit_action.triggered.connect(window.confirm_quit)  # asks if the session is unsaved

    menu.addAction(show_action)
    menu.addAction(capture_action)
    menu.addAction(session_action)
    menu.addSeparator()
    menu.addAction(quit_action)
    tray.setContextMenu(menu)  # on macOS, clicking the icon opens this menu
    tray.show()
    return tray
