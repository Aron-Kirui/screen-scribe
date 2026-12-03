import signal
import sys
from datetime import datetime

from PySide6.QtCore import QPoint, QRect, QSettings, QTimer
from PySide6.QtGui import QCursor, QGuiApplication, QScreen
from PySide6.QtWidgets import QApplication, QMessageBox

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
from screen_scribe.toolbar import CAPTURED, CAPTURED_MS, FAILED, READING, READY, Toolbar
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
# Where the toolbar was dragged to. QSettings = a small preferences file
# (~/Library/Preferences on macOS); it holds only this position.
POSITION_KEY = "toolbar/position"


def settings() -> QSettings:
    return QSettings("screenscribe.dev", "Screen Scribe")


class MainWindow(Toolbar):
    """The floating toolbar plus the app's logic (capture, OCR, session).

    toolbar.py draws the bar; this class decides what its buttons do and
    which status it shows. Shows on the current Space, even over full-screen apps.
    """

    def __init__(self) -> None:
        super().__init__()
        show_on_every_space(self)

        self.overlay: RegionSelector | None = None
        self.pending_rect: QRect | None = None
        self.pending_screen: QScreen | None = None
        # Restore the panel after a capture only if it was showing before
        # (a capture started from the menu-bar icon keeps it hidden).
        self.restore_panel = True
        self.restore_session = False  # same for the session window

        self.capture_failed = False  # the last screenshot couldn't be saved
        self.just_captured = False  # show "Captured" for a moment after OCR
        self.captured_timer = QTimer(self)
        self.captured_timer.setSingleShot(True)
        self.captured_timer.setInterval(CAPTURED_MS)
        self.captured_timer.timeout.connect(self.end_captured)

        self.capture_clicked.connect(self.on_capture_clicked)
        self.session_clicked.connect(self.show_session)
        self.moved.connect(self.save_position)

        # The current session starts with its first capture; it ends when the
        # session window saves or discards it.
        self.session: Session | None = None
        self.session_window = SessionWindow()
        self.session_window.session_ended.connect(self.end_session)
        self.session_window.captures_changed.connect(self.refresh_status)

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
        self.refresh_status()

    def refresh_status(self) -> None:
        """Badge = captures in the session; status = the most important state."""
        captures = self.session.captures if self.session else []
        self.set_count(len(captures))
        if self.capture_failed:
            self.set_status(FAILED, "Save failed")  # the screenshot couldn't be written
        elif any(capture.error for capture in captures):
            self.set_status(FAILED)  # "OCR failed": the session shows which one
        elif self.ocr_service.pending:
            self.set_status(READING)
        elif self.just_captured:
            self.set_status(CAPTURED)
        else:
            self.set_status(READY)

    def end_captured(self) -> None:
        self.just_captured = False
        self.refresh_status()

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
        """Put the toolbar on the screen the mouse is on: where you last
        dragged it if that spot is on this screen, otherwise top-right."""
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        if self.screen() is screen and self.isVisible():
            return  # already there: leave it where the user dragged it
        area = screen.availableGeometry()
        saved = settings().value(POSITION_KEY)
        if isinstance(saved, QPoint) and area.contains(QRect(saved, self.size())):
            self.move(saved)
        else:
            self.move(area.right() - self.width() - 24, area.top() + 24)

    def save_position(self, position: QPoint) -> None:
        settings().setValue(POSITION_KEY, position)

    def on_capture_clicked(self) -> None:
        self.capture_failed = False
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
            print(f"Saved {path.name} ({size.width()}×{size.height()} px)")
        else:
            print(f"Failed to save {path.name}")
            self.capture_failed = True
        self.restore_windows()
        if saved:
            scale = 1.0 if screen.devicePixelRatio() >= 2 else OCR_SCALE_NON_RETINA
            # Hand the job to the OCR thread and return at once: the UI keeps
            # running (drag the panel, start another capture) while it works.
            job = self.ocr_service.submit(path, scale)
            capture = Capture(job.job_id, path, datetime.now())
            session.add(capture)
            self.session_window.add_capture(capture)
        self.refresh_status()

    def restore_windows(self) -> None:
        """Bring back what was showing before the capture."""
        if self.restore_panel:
            self.fade_in()
        if self.restore_session:
            self.session_window.show()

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
        if not self.ocr_service.pending:  # the last one queued: say so briefly
            self.just_captured = True
            self.captured_timer.start()
        self.show_result(capture)
        self.refresh_status()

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
        capture = self.session.find(job.job_id) if self.session else None
        if capture is not None:
            capture.error = message
            self.show_result(capture)
        self.refresh_status()

    def on_selection_cancelled(self) -> None:
        print("Selection cancelled")
        self.restore_windows()
        self.refresh_status()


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
