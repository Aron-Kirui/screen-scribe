"""Session window: the session's captures on the left, the selected capture's
editable Markdown on the right; Copy All / Save Session As make one file."""

from pathlib import Path

from PySide6.QtCore import QIODevice, QSaveFile, QSize, QStandardPaths, Qt, Signal
from PySide6.QtGui import QFontDatabase, QGuiApplication, QIcon, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from screen_scribe.macos import activate_app, show_on_active_space
from screen_scribe.session import Capture, Session

PREVIEW_MAX_HEIGHT = 180
THUMB_SIZE = QSize(120, 72)
FORMAT_LABELS = {"auto": "Auto", "text": "Text", "code": "Code"}
FORMAT_TIPS = {
    "auto": "Detect code blocks, lists and paragraphs",
    "text": "Paragraphs and lists only, no code blocks",
    "code": "Everything in one code block, exactly as laid out on screen",
}
JOB_ID_ROLE = Qt.ItemDataRole.UserRole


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


class SessionWindow(QWidget):
    """One window for the whole session, reused for every capture.

    Closing it only hides it (no WA_DeleteOnClose): the session stays, and
    the menu-bar icon → Show Session brings it back. A session ends with
    Save Session As (after a successful save) or Discard Session.
    """

    session_ended = Signal()  # saved or discarded: the next capture starts a new session
    captures_changed = Signal()  # a capture was deleted (the toolbar badge updates)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Screen Scribe — Session")
        # Tool window (NSPanel on macOS) like the panel, so it can sit over a
        # full-screen app; keep it visible when the app isn't active.
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.resize(940, 660)
        show_on_active_space(self)

        self.session: Session | None = None
        self.current: Capture | None = None
        self._loading = False  # True while we fill the editor ourselves

        # Left: the captures, in capture order.
        self.capture_list = QListWidget()
        self.capture_list.setIconSize(THUMB_SIZE)
        self.capture_list.setSpacing(4)
        self.capture_list.setMinimumWidth(220)
        self.capture_list.currentItemChanged.connect(self.on_current_item_changed)

        # Right: the selected capture.
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(60)

        format_row = QHBoxLayout()
        format_row.addWidget(QLabel("Format:"))
        self.format_group = QButtonGroup(self)
        for mode, label in FORMAT_LABELS.items():
            button = QRadioButton(label)
            button.setToolTip(FORMAT_TIPS[mode])
            button.setProperty("mode", mode)
            self.format_group.addButton(button)
            format_row.addWidget(button)
        format_row.addStretch(1)
        self.delete_button = QPushButton("Delete Capture")
        self.delete_button.setToolTip("Remove this capture and its image from the session")
        self.delete_button.clicked.connect(self.delete_current)
        format_row.addWidget(self.delete_button)
        self.format_group.buttonClicked.connect(
            lambda button: self.set_mode(button.property("mode"))
        )

        self.editor = QPlainTextEdit()
        # Monospace keeps code indentation lined up while editing.
        self.editor.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.editor.textChanged.connect(self.on_text_changed)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.addWidget(self.preview)
        right_layout.addLayout(format_row)
        right_layout.addWidget(self.editor, 1)

        splitter = QSplitter()
        splitter.addWidget(self.capture_list)
        splitter.addWidget(right)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([240, 700])

        # Bottom: session-wide actions.
        self.status = QLabel()
        self.discard_button = QPushButton("Discard Session")
        self.copy_button = QPushButton("Copy All")
        self.save_button = QPushButton("Save Session As…")
        self.save_button.setDefault(True)
        self.discard_button.clicked.connect(self.discard_session)
        self.copy_button.clicked.connect(self.copy_all)
        self.save_button.clicked.connect(self.save_session)

        buttons = QHBoxLayout()
        buttons.addWidget(self.status, 1)
        buttons.addWidget(self.discard_button)
        buttons.addWidget(self.copy_button)
        buttons.addWidget(self.save_button)

        layout = QVBoxLayout(self)
        layout.addWidget(splitter, 1)
        layout.addLayout(buttons)

        self.set_session(None)

    # The app tells the window what changed in the session.

    def set_session(self, session: Session | None) -> None:
        self.session = session
        self.capture_list.clear()
        if session is not None:
            self.setWindowTitle(f"Screen Scribe — Session {session.started_at:%H:%M}")
            for capture in session.captures:
                self._add_item(capture)
        else:
            self.setWindowTitle("Screen Scribe — Session")
        self.load_capture(None)
        self.update_buttons()

    def add_capture(self, capture: Capture) -> None:
        item = self._add_item(capture)
        if self.current is None:
            self.capture_list.setCurrentItem(item)
        self.update_buttons()

    def update_capture(self, capture: Capture) -> None:
        """OCR finished or failed for this capture."""
        item = self._item_for(capture)
        if item is not None:
            item.setText(self._label(capture))
        if capture is self.current:
            self.load_capture(capture)
        self.update_buttons()

    def select_capture(self, capture: Capture) -> None:
        item = self._item_for(capture)
        if item is not None:
            self.capture_list.setCurrentItem(item)

    def present(self) -> None:
        activate_app()  # so the editor gets keyboard focus
        self.show()
        self.raise_()
        self.activateWindow()
        self.editor.setFocus()

    # List items

    def _add_item(self, capture: Capture) -> QListWidgetItem:
        pixmap = QPixmap(str(capture.path))
        icon = QIcon(
            pixmap.scaled(
                THUMB_SIZE,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        ) if not pixmap.isNull() else QIcon()
        item = QListWidgetItem(icon, self._label(capture))
        item.setData(JOB_ID_ROLE, capture.job_id)
        self.capture_list.addItem(item)
        return item

    def _label(self, capture: Capture) -> str:
        number = self.session.captures.index(capture) + 1 if self.session else 0
        if capture.reading:
            state = "Reading…"
        elif capture.error:
            state = "OCR failed"
        else:
            state = f"{capture.result.word_count} words"
        return f"{number} · {capture.captured_at:%H:%M:%S}\n{state}"

    def _item_for(self, capture: Capture) -> QListWidgetItem | None:
        for row in range(self.capture_list.count()):
            item = self.capture_list.item(row)
            if item.data(JOB_ID_ROLE) == capture.job_id:
                return item
        return None

    def _relabel_all(self) -> None:
        """Numbers shift after a delete."""
        for row in range(self.capture_list.count()):
            item = self.capture_list.item(row)
            capture = self.session.find(item.data(JOB_ID_ROLE)) if self.session else None
            if capture is not None:
                item.setText(self._label(capture))

    # The selected capture

    def on_current_item_changed(self, item: QListWidgetItem | None, _previous) -> None:
        capture = None
        if item is not None and self.session is not None:
            capture = self.session.find(item.data(JOB_ID_ROLE))
        self.load_capture(capture)

    def load_capture(self, capture: Capture | None) -> None:
        """Show one capture on the right. Its edits live in capture.text, so
        clicking between captures never loses anything."""
        self._loading = True
        self.current = capture
        self.preview.clear()
        if capture is None:
            self.editor.setPlainText("")
            self.editor.setReadOnly(True)
            self.editor.setPlaceholderText("Captures you take appear here.")
            self.status.setText(self._session_summary())
        else:
            pixmap = QPixmap(str(capture.path))
            if not pixmap.isNull():
                self.preview.setPixmap(
                    pixmap.scaledToHeight(
                        min(PREVIEW_MAX_HEIGHT, pixmap.height()),
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
            ready = capture.result is not None
            self.editor.setPlainText(capture.text if ready else "")
            self.editor.setReadOnly(not ready)
            if capture.reading:
                self.editor.setPlaceholderText("Reading text…")
            elif capture.error:
                self.editor.setPlaceholderText(f"OCR failed: {capture.error}")
            result = capture.result
            self.status.setText(
                f"OCR ({result.engine}): {result.word_count} words · {result.seconds:.1f}s"
                if result
                else self._session_summary()
            )
        self.check_mode_button(capture.mode if capture else None)
        for button in self.format_group.buttons():
            button.setEnabled(capture is not None and capture.result is not None)
        self.delete_button.setEnabled(capture is not None)
        self._loading = False

    def on_text_changed(self) -> None:
        if self._loading or self.current is None or self.editor.isReadOnly():
            return
        self.current.text = self.editor.toPlainText()
        self.current.edited = True
        if self.session is not None:
            self.session.saved = False

    def set_mode(self, mode: str) -> None:
        """Re-render the selected capture; ask first if that would drop edits."""
        capture = self.current
        if capture is None or capture.result is None or mode == capture.mode:
            return
        if capture.edited:
            answer = QMessageBox.question(
                self,
                "Replace your edits?",
                f"Switching to {FORMAT_LABELS[mode]} re-creates this capture's text "
                "and replaces your edits.",
                QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Discard:
                self.check_mode_button(capture.mode)  # undo the radio click
                return
        capture.render(mode)
        if self.session is not None:
            self.session.saved = False
        self.load_capture(capture)

    def check_mode_button(self, mode: str | None) -> None:
        # Exclusive groups can't show "nothing checked" unless we turn it off.
        self.format_group.setExclusive(False)
        for button in self.format_group.buttons():
            button.setChecked(button.property("mode") == mode)
        self.format_group.setExclusive(True)

    def delete_current(self) -> None:
        capture, session = self.current, self.session
        if capture is None or session is None:
            return
        number = session.captures.index(capture) + 1
        answer = QMessageBox.question(
            self,
            "Delete capture?",
            f"Delete capture {number}? Its image and text are removed.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        item = self._item_for(capture)
        session.remove(capture)  # a late OCR result for it is then ignored
        if item is not None:
            self.capture_list.takeItem(self.capture_list.row(item))
        self._relabel_all()
        if self.capture_list.count() == 0:
            self.load_capture(None)
        self.update_buttons()
        self.captures_changed.emit()

    # Whole session

    def _session_summary(self) -> str:
        if self.session is None or not self.session.captures:
            return "No captures yet"
        count = len(self.session.captures)
        reading = self.session.reading_count
        text = f"{count} capture{'s' if count != 1 else ''}"
        return text + (f" · {reading} reading…" if reading else "")

    def update_buttons(self) -> None:
        has_captures = self.session is not None and bool(self.session.captures)
        for button in (self.discard_button, self.copy_button, self.save_button):
            button.setEnabled(has_captures)
        if self.current is None:
            self.status.setText(self._session_summary())

    def _ready_to_export(self) -> bool:
        if self.session is None or not self.session.captures:
            return False
        if self.session.reading_count:
            QMessageBox.information(
                self,
                "Still reading",
                "Some captures are still being read. Try again in a moment.",
            )
            return False
        return True

    def copy_all(self) -> None:
        if not self._ready_to_export():
            return
        QGuiApplication.clipboard().setText(self.session.to_markdown())
        self.session.saved = True
        self.status.setText("Session copied to clipboard")

    def save_session(self) -> None:
        if not self._ready_to_export():
            return
        documents = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DocumentsLocation
        )
        suggested = Path(documents) / f"{self.session.name}.md"
        filename, _ = QFileDialog.getSaveFileName(
            self, "Save Session", str(suggested), "Markdown (*.md)"
        )
        if not filename:
            return  # cancelled
        path = Path(filename)
        if path.suffix.lower() != ".md":
            path = path.with_suffix(".md")
        error = save_text_atomically(path, self.session.to_markdown())
        if error:
            QMessageBox.warning(self, "Save failed", f"Couldn't save {path.name}:\n{error}")
            return
        # Done with this session: the text is in the file, so the images go.
        self.session.saved = True
        self.session.delete_files()
        self.hide()
        self.session_ended.emit()

    def discard_session(self) -> None:
        if self.session is None:
            return
        count = len(self.session.captures)
        answer = QMessageBox.question(
            self,
            "Discard session?",
            f"Delete all {count} capture{'s' if count != 1 else ''} in this session, "
            "with their images and text?",
            QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if answer != QMessageBox.StandardButton.Discard:
            return
        self.session.delete_files()
        self.hide()
        self.session_ended.emit()
