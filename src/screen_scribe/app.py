import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QRect, QStandardPaths, QTimer
from PySide6.QtGui import QScreen
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from screen_scribe.overlay import RegionSelector

# Absolute path: a .app launched from Finder has cwd "/", so a relative
# "captures/" folder would not be writable there.
CAPTURE_DIR = (
    Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation))
    / "Screen Scribe"
)
# Give macOS time to remove the overlay from the screen before grabbing.
GRAB_DELAY_MS = 150


class MainWindow(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Screen Scribe")
        self.resize(480, 280)

        self.overlay: RegionSelector | None = None
        self.pending_rect: QRect | None = None
        self.pending_screen: QScreen | None = None

        self.status_label = QLabel("Ready")
        self.capture_button = QPushButton("Capture")

        layout = QVBoxLayout(self)
        layout.addWidget(self.status_label)
        layout.addWidget(self.capture_button)

        self.capture_button.clicked.connect(self.on_capture_clicked)

    def on_capture_clicked(self) -> None:
        self.hide()
        # Keep a reference, otherwise Python garbage-collects the overlay.
        self.overlay = RegionSelector()
        self.overlay.region_selected.connect(self.on_region_selected)
        self.overlay.cancelled.connect(self.on_selection_cancelled)
        self.overlay.show()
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
        # grabWindow wants coordinates relative to the screen (logical points);
        # Qt scales to physical pixels itself.
        local = rect.translated(-screen.geometry().topLeft())
        pixmap = screen.grabWindow(0, local.x(), local.y(), local.width(), local.height())

        CAPTURE_DIR.mkdir(parents=True, exist_ok=True)
        path = CAPTURE_DIR / f"capture-{datetime.now():%Y%m%d-%H%M%S}.png"
        size = pixmap.size()
        if pixmap.save(str(path)):
            print(f"Saved {path} ({size.width()}×{size.height()} px)")
            self.status_label.setText(f"Saved {path.name} ({size.width()}×{size.height()})")
        else:
            print(f"Failed to save {path}")
            self.status_label.setText("Save failed")
        self.show()

    def on_selection_cancelled(self) -> None:
        print("Selection cancelled")
        self.status_label.setText("Cancelled")
        self.show()


def run() -> int:
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()
