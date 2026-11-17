"""Generate packaging/icon.icns (the app icon), drawn in code.

Run from the repo root:  uv run python packaging/make_icon.py
Needs macOS `iconutil`. The result is committed, so this only needs re-running
when the design changes.
"""

import subprocess
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QLinearGradient, QPainter, QPen, QPixmap

HERE = Path(__file__).resolve().parent
OUT = HERE / "icon.icns"


def draw(size: int) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 1024, size / 1024)  # draw on a 1024×1024 canvas

    # Background: macOS-style rounded square (with the standard ~10% margin).
    bg = QLinearGradient(QPointF(0, 100), QPointF(0, 924))
    bg.setColorAt(0, QColor("#3b82f6"))
    bg.setColorAt(1, QColor("#1e40af"))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(bg)
    p.drawRoundedRect(QRectF(100, 100, 824, 824), 185, 185)

    # Dashed selection frame.
    frame = QPen(QColor("white"), 36)
    frame.setDashPattern([2.2, 1.4])
    frame.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(frame)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(QRectF(250, 250, 524, 524), 60, 60)

    # "Text" lines inside the frame.
    lines = QPen(QColor("white"), 44)
    lines.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(lines)
    for y, w in ((400, 300), (512, 300), (624, 190)):
        p.drawLine(QPointF(362, y), QPointF(362 + w, y))
    p.end()
    return pixmap


def main() -> None:
    app = QGuiApplication(sys.argv)  # noqa: F841 (needed for QPixmap)
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / "icon.iconset"
        iconset.mkdir()
        for base in (16, 32, 128, 256, 512):
            draw(base).save(str(iconset / f"icon_{base}x{base}.png"))
            draw(base * 2).save(str(iconset / f"icon_{base}x{base}@2x.png"))
        subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(OUT)], check=True)
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
