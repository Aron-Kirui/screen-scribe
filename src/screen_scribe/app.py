import sys

from PySide6.QtCore import QRect
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from screen_scribe.overlay import RegionSelector


class MainWindow(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Screen Scribe")
        self.resize(480, 280)

        self.overlay: RegionSelector | None = None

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
        dpr = self.overlay.screen().devicePixelRatio()
        print(f"Logical  (points): x={rect.x()} y={rect.y()} w={rect.width()} h={rect.height()}")
        print(f"Device pixel ratio: {dpr}")
        print(
            f"Physical (pixels): x={round(rect.x() * dpr)} y={round(rect.y() * dpr)} "
            f"w={round(rect.width() * dpr)} h={round(rect.height() * dpr)}"
        )
        self.status_label.setText(f"Selected {rect.width()}×{rect.height()} pt (DPR {dpr})")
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
