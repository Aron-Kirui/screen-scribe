"""Generate packaging/icon.icns (the app icon), drawn in code (screen_scribe/icons.py).

Run from the repo root:  uv run python packaging/make_icon.py
Needs macOS `iconutil`. The result is committed, so this only needs re-running
when the design changes.
"""

import subprocess
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QPainter, QPixmap

from screen_scribe.icons import draw_app_icon

HERE = Path(__file__).resolve().parent
OUT = HERE / "icon.icns"


def draw(size: int) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    draw_app_icon(painter, size)  # shared with the menu-bar glyph (icons.py)
    painter.end()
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
