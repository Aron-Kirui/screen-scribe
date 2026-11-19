import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QRect, QStandardPaths, Qt, QTimer
from PySide6.QtGui import QCursor, QGuiApplication, QScreen
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from screen_scribe import ocr
from screen_scribe.macos import activate_app, make_accessory_app, show_on_every_space
from screen_scribe.overlay import RegionSelector
from screen_scribe.tray import create_tray

# Absolute path: a .app launched from Finder has cwd "/", so a relative
# "captures/" folder would not be writable there.
CAPTURE_DIR = (
    Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation))
    / "Screen Scribe"
)
# Give macOS time to remove the overlay from the screen before grabbing.
GRAB_DELAY_MS = 150
# Enlarge non-Retina captures before Tesseract OCR (text is too small at 1×).
# Apple Vision ignores this.
OCR_SCALE_NON_RETINA = 2.0


class MainWindow(QWidget):
    """Small floating panel. Shows on the current Space, even over full-screen apps."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Screen Scribe")
        # Tool = a small utility panel (NSPanel on macOS) that stays on top.
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        # Tool windows hide when the app loses focus by default; keep the panel
        # visible while the user reads/scrolls in another app.
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.resize(280, 120)
        show_on_every_space(self)

        self.overlay: RegionSelector | None = None
        self.pending_rect: QRect | None = None
        self.pending_screen: QScreen | None = None
        # Restore the panel after a capture only if it was showing before
        # (a capture started from the menu-bar icon keeps it hidden).
        self.restore_panel = True

        self.status_label = QLabel("Ready")
        self.status_label.setWordWrap(True)
        self.capture_button = QPushButton("Capture")

        layout = QVBoxLayout(self)
        layout.addWidget(self.status_label)
        layout.addWidget(self.capture_button)

        self.capture_button.clicked.connect(self.on_capture_clicked)

    def show_panel(self) -> None:
        """Show the panel on the current Space (menu bar → Show Panel)."""
        if self.overlay is not None and self.overlay.isVisible():
            return  # mid-capture: keep the panel hidden
        if self.pending_rect is not None:
            return  # waiting to grab: keep the panel hidden
        self.move_to_mouse_screen()
        activate_app()
        self.show()
        self.raise_()
        self.activateWindow()

    def move_to_mouse_screen(self) -> None:
        """Put the panel near the top-right of the screen the mouse is on."""
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        if self.screen() is screen and self.isVisible():
            return  # already there: leave it where the user dragged it
        area = screen.availableGeometry()
        self.move(area.right() - self.width() - 24, area.top() + 24)

    def on_capture_clicked(self) -> None:
        self.restore_panel = self.isVisible()
        self.hide()
        # Keep a reference, otherwise Python garbage-collects the overlay.
        self.overlay = RegionSelector()
        self.overlay.region_selected.connect(self.on_region_selected)
        self.overlay.cancelled.connect(self.on_selection_cancelled)
        activate_app()  # from the menu-bar menu, the browser is still active
        self.overlay.show()
        self.overlay.raise_()
        self.overlay.activateWindow()

    def on_region_selected(self, rect: QRect) -> None:
        screen = self.overlay.screen()
        dpr = screen.devicePixelRatio()
        print(f"Logical  (points): x={rect.x()} y={rect.y()} w={rect.width()} h={rect.height()}")
        print(f"Device pixel ratio: {dpr}")
        print(
            f"Physical (pixels): x={round(rect.x() * dpr)} y={round(rect.y() * dpr)} "
            f"w={round(rect.width() * dpr)} h={round(rect.height() * dpr)}"
        )
        # Main window stays hidden until after the grab so it can't appear in the shot.
        self.pending_rect = rect
        self.pending_screen = screen
        QTimer.singleShot(GRAB_DELAY_MS, self.grab_region)

    def grab_region(self) -> None:
        rect, screen = self.pending_rect, self.pending_screen
        self.pending_rect = self.pending_screen = None
        # grabWindow wants coordinates relative to the screen (logical points);
        # Qt scales to physical pixels itself.
        local = rect.translated(-screen.geometry().topLeft())
        pixmap = screen.grabWindow(0, local.x(), local.y(), local.width(), local.height())

        CAPTURE_DIR.mkdir(parents=True, exist_ok=True)
        path = CAPTURE_DIR / f"capture-{datetime.now():%Y%m%d-%H%M%S}.png"
        size = pixmap.size()
        saved = pixmap.save(str(path))
        if saved:
            print(f"Saved {path} ({size.width()}×{size.height()} px)")
            self.status_label.setText(f"Saved {path.name} — reading text…")
        else:
            print(f"Failed to save {path}")
            self.status_label.setText("Save failed")
        if self.restore_panel:
            self.show()
        if saved:
            scale = 1.0 if screen.devicePixelRatio() >= 2 else OCR_SCALE_NON_RETINA
            self.run_ocr(path, scale)

    def run_ocr(self, path: Path, scale: float) -> None:
        # Runs on the UI thread for now, so the app freezes while OCR works.
        # Sprint 6 moves this to a background thread.
        QApplication.processEvents()  # paint "reading text…" before blocking
        try:
            result = ocr.ocr_image(path, scale=scale)  # Vision, else Tesseract
        except ocr.OcrError as error:  # no engine worked (e.g. Tesseract missing)
            print(f"OCR failed: {error}")
            self.status_label.setText(f"OCR failed: {error}")
            return
        # Dev only: the recognised text may be private; later it is shown in
        # the app, never written to logs.
        print(f"----- OCR text ({path.name}, {result.engine}) -----")
        print(result.text)
        print("-----")
        conf = (
            f" · {result.mean_confidence:.0f}% conf" if result.mean_confidence is not None else ""
        )
        self.status_label.setText(
            f"{path.name}\nOCR ({result.engine}): {result.word_count} words"
            f"{conf} · {result.seconds:.1f}s"
        )

    def on_selection_cancelled(self) -> None:
        print("Selection cancelled")
        self.status_label.setText("Cancelled")
        if self.restore_panel:
            self.show()


def run() -> int:
    app = QApplication(sys.argv)
    # No Dock icon: a Dock ("regular") app can't show windows over other apps'
    # full-screen Spaces. The app lives in the menu bar instead.
    make_accessory_app()
    # Closing the panel keeps the app running; the menu-bar icon brings it back.
    app.setQuitOnLastWindowClosed(False)
    window = MainWindow()
    window.tray = create_tray(window)  # keep a reference
    window.show()
    return app.exec()
