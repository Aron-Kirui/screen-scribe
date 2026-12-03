"""A capture session: the captures taken since it started, in capture order.

Plain Python (no widgets) so it is easy to test. Lives in the main thread
only; the OCR thread never sees these objects (it gets an immutable OcrJob
and hands back a new OcrResult), so nothing here needs a lock.

Kept in memory for now. Surviving a restart (SQLite) is Milestone 2.

Images are temporary: they exist only so OCR can read them and the window
can show a preview. They live in the per-user temp folder and are deleted
when the session ends (saved, discarded, or the app quits), when a capture
is deleted, and, for leftovers after a crash, at the next start.
"""

is that fine:App version: the app now reports version 0.1.0 instead of 1.0.  Swap in your GitHub noreply address if you'd rather keep it private. yes i want to keep it private. The download link only works for people who can see the repo. If the repo stays private, friends can't open the Releases page. Send them the .dmg another way, such as AirDrop or Google Drive. what if i make the repo public after all is done? yes i want to allow it. There's no license file. Without one, other people legally can't reuse the code. MIT is the usual choice if you want to allow that.

Also when i press esc button when in capture mode, it should cancel the capture, just like normal screenshots work. 


import os
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from screen_scribe import markdown
from screen_scribe.ocr import OcrResult, lines_to_text

OWNER_ONLY = 0o700  # rwx for you, nothing for other users
# $TMPDIR on macOS is a per-user folder (/var/folders/…/T) only you can open.
TEMP_ROOT = Path(tempfile.gettempdir()) / "screen-scribe"


@dataclass
class Capture:
    job_id: int  # from OcrService.submit; increasing = capture order
    path: Path
    captured_at: datetime
    result: OcrResult | None = None  # None while OCR is running
    error: str | None = None  # set if OCR failed
    mode: str = "auto"  # Format switch: auto / text / code
    text: str = ""  # the Markdown shown in the editor (with the user's edits)
    edited: bool = False  # True once the user typed in this capture

    @property
    def reading(self) -> bool:
        return self.result is None and self.error is None

    def render(self, mode: str | None = None) -> None:
        """(Re)create the Markdown from the OCR result, dropping edits."""
        if mode is not None:
            self.mode = mode
        if self.result is None:
            self.text = ""
        else:
            self.text = render_markdown(self.result, self.mode)
        self.edited = False


def render_markdown(result: OcrResult, mode: str) -> str:
    """One capture's Markdown, without a title (the session adds headings)."""
    if mode == "code":
        # Rebuild from the line positions, keeping every blank line.
        text = lines_to_text(result.lines, keep_blank_lines=True)
    else:
        text = result.text
    return markdown.ocr_to_markdown(text, None, mode)


def make_private_dir(path: Path) -> None:
    """Create `path` (and missing parents) readable only by you.

    mkdir's mode is filtered by the umask, so chmod afterwards to be sure.
    Screenshots can contain anything (messages, documents), so other user
    accounts on the Mac should not be able to list or open them.
    """
    path.mkdir(mode=OWNER_ONLY, parents=True, exist_ok=True)
    os.chmod(path, OWNER_ONLY)


@dataclass
class Session:
    folder: Path  # where this session's PNGs go
    started_at: datetime
    captures: list[Capture] = field(default_factory=list)
    saved: bool = False  # True after Save Session As / Copy All, until the next change

    @classmethod
    def start(cls, root: Path) -> "Session":
        """New session with its own owner-only folder under `root`."""
        started_at = datetime.now()
        make_private_dir(root)
        # mkdtemp picks a unique name and creates it owner-only (0700).
        folder = Path(tempfile.mkdtemp(prefix=f"session-{started_at:%Y%m%d-%H%M%S}-", dir=root))
        return cls(folder, started_at)

    @property
    def name(self) -> str:
        return f"session-{self.started_at:%Y%m%d-%H%M%S}"

    def new_image_path(self) -> Path:
        return self.folder / f"capture-{datetime.now():%Y%m%d-%H%M%S-%f}.png"

    def add(self, capture: Capture) -> None:
        self.captures.append(capture)
        self.saved = False

    def find(self, job_id: int) -> Capture | None:
        return next((c for c in self.captures if c.job_id == job_id), None)

    def remove(self, capture: Capture) -> None:
        """Forget a capture and delete its image."""
        self.captures.remove(capture)
        capture.path.unlink(missing_ok=True)
        self.saved = False

    def delete_files(self) -> None:
        """Delete the images this session created, then its folder if empty.

        Only files we wrote are removed (never a recursive delete), so a
        file you put in the folder yourself is left alone.
        """
        for capture in self.captures:
            capture.path.unlink(missing_ok=True)
        self.captures.clear()
        _remove_dir_if_empty(self.folder)

    @property
    def reading_count(self) -> int:
        return sum(c.reading for c in self.captures)

    @property
    def has_unsaved_work(self) -> bool:
        return bool(self.captures) and not self.saved

    def to_markdown(self) -> str:
        sections = [(c.captured_at, c.text) for c in self.captures]
        return markdown.combine_session(self.started_at, sections)


def remove_leftovers(root: Path) -> int:
    """Delete capture images left behind by a crash or force-quit.

    Call at startup, before any session exists. Only our own files
    (session-*/capture-*.png) are removed. Returns how many were deleted.
    """
    count = 0
    for folder in root.glob("session-*"):
        for image in folder.glob("capture-*.png"):
            image.unlink(missing_ok=True)
            count += 1
        _remove_dir_if_empty(folder)
    return count


def _remove_dir_if_empty(folder: Path) -> None:
    try:
        folder.rmdir()  # fails if anything else is in it: fine
    except OSError:
        pass
