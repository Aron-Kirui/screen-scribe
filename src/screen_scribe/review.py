"""Review window: check and edit the OCR'd Markdown, then copy or save it."""

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QIODevice, QSaveFile, QStandardPaths, Qt
from PySide6.QtGui import QFontDatabase, QGuiApplication, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from screen_scribe import markdown
from screen_scribe.macos import activate_app, show_on_active_space
from screen_scribe.ocr import OcrResult, lines_to_text

PREVIEW_MAX_HEIGHT = 180
FORMAT_LABELS = {"auto": "Auto", "text": "Text", "code": "Code"}
FORMAT_TIPS = {
    "auto": "Detect code blocks, lists and paragraphs",
    "text": "Paragraphs and lists only, no code blocks",
    "code": "Everything in one code block, exactly as laid out on screen",
}


def save_text_atomically(path: Path, text: str) -> str | None:
    """Write UTF-8 text so the file is either fully written or untouched.

    QSaveFile writes to a temporary file next to `path` and only replaces
    `path` on commit(); a crash or full disk never leaves half a file.
    Returns None on success, otherwise an error message.
    """
    file = QSaveFile(str(path))
    if not file.open(QIODevice.OpenModeFlag.WriteOnly):
        return file.errorString()
    data = text.encode("utf-8")
    if file.write(data) != len(data):
        error = file.errorString()
        file.cancelWriting()
        return error
    if not file.commit():
        return file.errorString()
    return None


class ReviewWindow(QWidget):
    """One capture: image preview, editable Markdown, Copy / Save As / Discard."""

    def __init__(self, image_path: Path, result: OcrResult) -> None:
        super().__init__()
        self.image_path = image_path
        self.setWindowTitle(f"Screen Scribe — {image_path.name}")
        # Tool window (NSPanel on macOS) like the panel, so it can sit over a
        # full-screen app; keep it visible when the app isn't active.
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.resize(720, 640)
        show_on_active_space(self)

        self.result = result
        self.captured_at = datetime.fromtimestamp(image_path.stat().st_mtime)
        self.mode = "auto"

        preview = QLabel()
        pixmap = QPixmap(str(image_path))
        if not pixmap.isNull():
            preview.setPixmap(
                pixmap.scaledToHeight(
                    min(PREVIEW_MAX_HEIGHT, pixmap.height()),
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        preview.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.editor = QPlainTextEdit(self.render(self.mode))
        # Monospace keeps code indentation lined up while editing.
        self.editor.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.editor.document().setModified(False)

        # Format switch: Auto / Text / Code.
        format_row = QHBoxLayout()
        format_row.addWidget(QLabel("Format:"))
        self.format_group = QButtonGroup(self)
        for mode, label in FORMAT_LABELS.items():
            button = QRadioButton(label)
            button.setToolTip(FORMAT_TIPS[mode])
            button.setChecked(mode == self.mode)
            self.format_group.addButton(button)
            button.setProperty("mode", mode)
            format_row.addWidget(button)
        format_row.addStretch(1)
        self.format_group.buttonClicked.connect(
            lambda button: self.set_mode(button.property("mode"))
        )

        self.status = QLabel(
            f"OCR ({result.engine}): {result.word_count} words · {result.seconds:.1f}s"
        )
        copy_button = QPushButton("Copy Markdown")
        save_button = QPushButton("Save As…")
        save_button.setDefault(True)
        discard_button = QPushButton("Discard")
        copy_button.clicked.connect(self.copy_markdown)
        save_button.clicked.connect(self.save_as)
        discard_button.clicked.connect(self.close)

        buttons = QHBoxLayout()
        buttons.addWidget(self.status, 1)
        buttons.addWidget(discard_button)
        buttons.addWidget(copy_button)
        buttons.addWidget(save_button)

        layout = QVBoxLayout(self)
        layout.addWidget(preview)
        layout.addLayout(format_row)
        layout.addWidget(self.editor, 1)
        layout.addLayout(buttons)

    def render(self, mode: str) -> str:
        if mode == "code":
            # Rebuild from the line positions, keeping every blank line.
            text = lines_to_text(self.result.lines, keep_blank_lines=True)
        else:
            text = self.result.text
        return markdown.ocr_to_markdown(text, self.captured_at, mode)

    def set_mode(self, mode: str) -> None:
        """Re-render in another format; ask first if that would drop edits."""
        if mode == self.mode:
            return
        if self.editor.document().isModified():
            answer = QMessageBox.question(
                self,
                "Replace your edits?",
                f"Switching to {FORMAT_LABELS[mode]} re-creates the text from the "
                "capture and replaces your edits.",
                QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Discard:
                self.check_mode_button(self.mode)  # undo the radio click
                return
        self.mode = mode
        self.editor.setPlainText(self.render(mode))
        self.editor.document().setModified(False)

    def check_mode_button(self, mode: str) -> None:
        for button in self.format_group.buttons():
            button.setChecked(button.property("mode") == mode)

    def present(self) -> None:
        activate_app()  # so the editor gets keyboard focus
        self.show()
        self.raise_()
        self.activateWindow()
        self.editor.setFocus()

    def copy_markdown(self) -> None:
        QGuiApplication.clipboard().setText(self.editor.toPlainText())
        self.editor.document().setModified(False)
        self.status.setText("Copied to clipboard")

    def save_as(self) -> None:
        documents = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DocumentsLocation
        )
        suggested = Path(documents) / f"{self.image_path.stem}.md"
        filename, _ = QFileDialog.getSaveFileName(
            self, "Save Markdown", str(suggested), "Markdown (*.md)"
        )
        if not filename:
            return  # cancelled
        path = Path(filename)
        if path.suffix.lower() != ".md":
            path = path.with_suffix(".md")
        error = save_text_atomically(path, self.editor.toPlainText())
        if error:
            QMessageBox.warning(self, "Save failed", f"Couldn't save {path.name}:\n{error}")
            return
        self.editor.document().setModified(False)
        self.close()  # done with this capture; nothing unsaved, so no prompt

    def closeEvent(self, event) -> None:
        """Ask before throwing away edits that weren't saved or copied."""
        if self.editor.document().isModified():
            answer = QMessageBox.question(
                self,
                "Discard changes?",
                "Your edits haven't been saved or copied. Discard them?",
                QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Discard:
                event.ignore()
                return
        event.accept()
