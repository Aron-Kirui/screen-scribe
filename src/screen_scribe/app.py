import sys

from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

class MainWindow(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Screen Scribe")
        self.resize(480, 280)

        self.click_count = 0

        self.status_label = QLabel("Ready")
        self.capture_button = QPushButton("Capture")

        layout = QVBoxLayout(self)
        layout.addWidget(self.status_label)
        layout.addWidget(self.capture_button)

        self.capture_button.clicked.connect(self.on_capture_clicked)

    def on_capture_clicked(self) -> None:
        self.click_count += 1
        print("Capture clicked")
        self.status_label.setText(f"Clicked {self.click_count} times")

def run() -> int:
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()
