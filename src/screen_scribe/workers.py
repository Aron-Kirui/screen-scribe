"""Background OCR so the UI never freezes.

Threading model (one worker, message passing, no shared mutable state):

    main thread (UI)                         OCR thread
    ----------------                         ----------
    OcrService.submit(path) ─ job_requested ─▶ OcrWorker.run(job)
                                               ocr.ocr_image(...)
    OcrService._on_finished ◀── finished ────── (new OcrResult)

- Cross-thread signals are queued: Qt puts the call into the receiving
  thread's event queue (a mutex/condition-variable protected queue inside Qt),
  i.e. a producer–consumer queue. Jobs run one at a time, in order.
- What crosses threads is immutable (OcrJob is frozen) or handed over and
  never touched again by the sender (the OcrResult).
- Only the main thread touches widgets; the worker only touches its locals.
  So there is nothing to race on and our code needs no locks.
- One worker is enough: OCR (~0.2 s) is much faster than captures arrive,
  and Apple Vision already uses several cores/the Neural Engine internally.
  Order comes from job_id, not from which thread finished first, so adding
  workers later wouldn't break ordering.
- Shutdown is a "join", never a "detach": quit the thread's event loop and
  wait() for it, so it can't run while Python tears objects down.
"""

import tempfile
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, QThread, Signal, Slot
from PySide6.QtGui import QColor, QImage

from screen_scribe import ocr


@dataclass(frozen=True)
class OcrJob:
    job_id: int  # increasing; defines order regardless of finish order
    path: Path
    scale: float


class OcrWorker(QObject):
    """Lives in the OCR thread. Its slots run there, one at a time."""

    finished = Signal(object, object)  # (OcrJob, ocr.OcrResult)
    failed = Signal(object, str)  # (OcrJob, message)

    @Slot()
    def warm_up(self) -> None:
        """Run OCR once on a tiny blank image.

        The first Apple Vision call in a process takes a few seconds (loading
        its models). Doing it here, at startup, keeps that delay off the
        user's first capture. QImage (unlike QPixmap) is safe off the main thread.
        """
        with tempfile.TemporaryDirectory() as tmp:  # per-user temp folder
            path = Path(tmp) / "warm-up.png"
            image = QImage(64, 32, QImage.Format.Format_RGB32)
            image.fill(QColor("white"))
            image.save(str(path))
            try:
                ocr.ocr_image(path)
            except ocr.OcrError:
                pass  # the real job will report the problem

    @Slot(object)
    def run(self, job: OcrJob) -> None:
        try:
            result = ocr.ocr_image(job.path, scale=job.scale)
        except Exception as error:  # never let an exception kill the thread
            self.failed.emit(job, str(error))
            return
        self.finished.emit(job, result)


class OcrService(QObject):
    """Lives in the main thread. Owns the OCR thread and talks to the worker."""

    job_requested = Signal(object)  # → OcrWorker.run (queued, other thread)
    finished = Signal(object, object)  # re-emitted in the main thread
    failed = Signal(object, str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._next_id = 1
        self._pending = 0  # only touched in the main thread

        self._thread = QThread()
        self._thread.setObjectName("ocr")
        self._worker = OcrWorker()  # no parent: it must be movable
        self._worker.moveToThread(self._thread)

        # Receiver lives in the OCR thread → Qt queues these calls there.
        self.job_requested.connect(self._worker.run)
        self._thread.started.connect(self._worker.warm_up)
        # Results come back queued into the main thread.
        self._worker.finished.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)
        # Delete the worker inside its own thread once the loop has stopped.
        self._thread.finished.connect(self._worker.deleteLater)

        self._thread.start()

    @property
    def pending(self) -> int:
        """Jobs submitted but not finished yet."""
        return self._pending

    def submit(self, path: Path, scale: float = 1.0) -> OcrJob:
        job = OcrJob(self._next_id, Path(path), scale)
        self._next_id += 1
        self._pending += 1
        self.job_requested.emit(job)
        return job

    @Slot(object, object)
    def _on_finished(self, job: OcrJob, result: object) -> None:
        self._pending -= 1
        self.finished.emit(job, result)

    @Slot(object, str)
    def _on_failed(self, job: OcrJob, message: str) -> None:
        self._pending -= 1
        self.failed.emit(job, message)

    def shutdown(self) -> None:
        """Stop the thread and wait for it (the "join").

        quit() ends the thread's event loop after the job it is running now;
        jobs still queued are dropped. wait() blocks until it has stopped.
        """
        if self._thread.isRunning():
            self._thread.quit()
            self._thread.wait()
