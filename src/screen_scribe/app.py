import signal
import sys
from datetime import datetime

from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import QCursor, QGuiApplication, QScreen
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from screen_scribe import ocr
from screen_scribe.macos import (
    activate_app,
    make_accessory_app,
    show_on_every_space,
    take_keyboard_focus,
)
from screen_scribe.overlay import RegionSelector
from screen_scribe.review import SessionWindow
from screen_scribe.session import TEMP_ROOT, Capture, Session, remove_leftovers
from screen_scribe.tray import create_tray
from screen_scribe.workers import OcrJob, OcrService

# Capture images are temporary (deleted when the session ends): per-user temp
# folder, one owner-only subfolder per session. See session.py.
CAPTURE_DIR = TEMP_ROOT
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
        self.restore_session = False  # same for the session window

        self.status_label = QLabel("Ready")
        self.status_label.setWordWrap(True)
        self.capture_button = QPushButton("Capture")

        layout = QVBoxLayout(self)
        layout.addWidget(self.status_label)
        layout.addWidget(self.capture_button)

        self.capture_button.clicked.connect(self.on_capture_clicked)

        # The current session starts with its first capture; it ends when the
        # session window saves or discards it.
        self.session: Session | None = None
        self.session_window = SessionWindow()
        self.session_window.session_ended.connect(self.end_session)

        # OCR runs on its own thread (see workers.py); results come back as
        # signals delivered in this (main) thread.
        self.ocr_service = OcrService(self)
        self.ocr_service.finished.connect(self.on_ocr_finished)
        self.ocr_service.failed.connect(self.on_ocr_failed)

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

    def show_session(self) -> None:
        """Menu bar → Show Session (also works with no captures yet)."""
        if self.overlay is not None and self.overlay.isVisible():
            return
        self.session_window.present()

    def current_session(self) -> Session:
        if self.session is None:
            self.session = Session.start(CAPTURE_DIR)
            self.session_window.set_session(self.session)
        return self.session

    def delete_session_files(self) -> None:
        if self.session is not None:
            self.session.delete_files()

    def end_session(self) -> None:
        self.session = None
        self.session_window.set_session(None)
        self.status_label.setText("Session ended. The next capture starts a new one.")

    def confirm_quit(self) -> None:
        """Menu bar → Quit: ask first if the session has unsaved work."""
        if self.session is not None and self.session.has_unsaved_work:
            activate_app()
            answer = QMessageBox.question(
                None,
                "Quit Screen Scribe?",
                "This session hasn't been saved or copied. Its captures and text "
                "will be deleted.",
                QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Discard:
                return
        QApplication.quit()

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
        # The session window must not end up in the screenshot either.
        self.restore_session = self.session_window.isVisible()
        self.session_window.hide()
        # Keep a reference, otherwise Python garbage-collects the overlay.
        self.overlay = RegionSelector()
        self.overlay.region_selected.connect(self.on_region_selected)
        self.overlay.cancelled.connect(self.on_selection_cancelled)
        activate_app()  # from the menu-bar menu, the browser is still active
        self.overlay.show()
        self.overlay.raise_()
        self.overlay.activateWindow()
        take_keyboard_focus(self.overlay)  # Esc works even if macOS doesn't activate us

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

        session = self.current_session()
        path = session.new_image_path()
        size = pixmap.size()
        saved = pixmap.save(str(path))
        if saved:
            print(f"Saved {path} ({size.width()}×{size.height()} px)")
            self.status_label.setText(f"Saved {path.name} — reading text…")
        else:
            print(f"Failed to save {path}")
            self.status_label.setText("Save failed")
        self.restore_windows()
        if saved:
            scale = 1.0 if screen.devicePixelRatio() >= 2 else OCR_SCALE_NON_RETINA
            # Hand the job to the OCR thread and return at once: the UI keeps
            # running (drag the panel, start another capture) while it works.
            job = self.ocr_service.submit(path, scale)
            capture = Capture(job.job_id, path, datetime.now())
            session.add(capture)
            self.session_window.add_capture(capture)
            self.status_label.setText(f"{path.name}\nReading text…{self.queued_note()}")

    def restore_windows(self) -> None:
        """Bring back what was showing before the capture."""
        if self.restore_panel:
            self.show()
        if self.restore_session:
            self.session_window.show()

    def queued_note(self) -> str:
        waiting = self.ocr_service.pending - 1  # minus the one being read now
        return f" ({waiting} more waiting)" if waiting > 0 else ""

    # These two run in the main thread (queued back from the OCR thread),
    # so touching widgets here is safe.

    def on_ocr_finished(self, job: OcrJob, result: ocr.OcrResult) -> None:
        # The text itself is shown only in the session window, never printed
        # or logged: captures may contain private content.
        print(f"OCR #{job.job_id} done ({job.path.name}, {result.engine}, {result.word_count} words)")
        capture = self.session.find(job.job_id) if self.session else None
        if capture is None:
            return  # deleted or discarded while it was being read
        capture.result = result
        capture.render()
        self.show_result(capture)
        conf = (
            f" · {result.mean_confidence:.0f}% conf" if result.mean_confidence is not None else ""
        )
        self.status_label.setText(
            f"{job.path.name}\nOCR ({result.engine}): {result.word_count} words"
            f"{conf} · {result.seconds:.1f}s{self.queued_note_after()}"
        )

    def show_result(self, capture: Capture) -> None:
        self.session_window.update_capture(capture)
        mid_capture = (self.overlay is not None and self.overlay.isVisible()) or (
            self.pending_rect is not None
        )
        if mid_capture:
            # Don't pop up over the overlay or into the screenshot; show it
            # when this capture is done.
            self.restore_session = True
            return
        self.session_window.select_capture(capture)
        self.session_window.present()

    def on_ocr_failed(self, job: OcrJob, message: str) -> None:
        print(f"OCR #{job.job_id} failed: {message}")
        self.status_label.setText(f"{job.path.name}\nOCR failed: {message}")
        capture = self.session.find(job.job_id) if self.session else None
        if capture is not None:
            capture.error = message
            self.show_result(capture)

    def queued_note_after(self) -> str:
        waiting = self.ocr_service.pending
        return f"\n{waiting} more reading…" if waiting > 0 else ""

    def on_selection_cancelled(self) -> None:
        print("Selection cancelled")
        self.status_label.setText("Cancelled")
        self.restore_windows()


def run() -> int:
    app = QApplication(sys.argv)
    # No Dock icon: a Dock ("regular") app can't show windows over other apps'
    # full-screen Spaces. The app lives in the menu bar instead.
    make_accessory_app()
    # Closing the panel keeps the app running; the menu-bar icon brings it back.
    app.setQuitOnLastWindowClosed(False)
    # Images from a previous run that crashed or was force-quit.
    removed = remove_leftovers(CAPTURE_DIR)
    if removed:
        print(f"Deleted {removed} leftover capture image(s) from a previous run")
    window = MainWindow()
    window.tray = create_tray(window)  # keep a reference
    # "Join" the OCR thread before Python tears objects down.
    app.aboutToQuit.connect(window.ocr_service.shutdown)
    # Then delete the session's images (after the join: OCR may be reading one).
    app.aboutToQuit.connect(window.delete_session_files)
    quit_on_terminal_signals(app)
    window.show()
    return app.exec()


def quit_on_terminal_signals(app: QApplication) -> None:
    """Make Ctrl+C (SIGINT) and `kill` (SIGTERM) quit cleanly.

    Python only runs signal handlers when the interpreter gets control, and
    while Qt's event loop sits in native code it never does, so Ctrl+C would
    be ignored. A timer that fires every 200 ms gives Python that chance.
    app.quit() then goes through aboutToQuit, so the OCR thread is joined.
    """
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: app.quit())
    timer = QTimer(app)  # parented to app: lives as long as the app
    timer.timeout.connect(lambda: None)
    timer.start(200)
