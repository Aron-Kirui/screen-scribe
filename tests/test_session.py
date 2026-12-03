"""Sessions, temporary image files and atomic saves. Uses pytest's tmp_path,
so nothing touches your real temp folder or Documents."""

import stat
from datetime import datetime

from screen_scribe.ocr import Line, OcrResult
from screen_scribe.review import save_text_atomically
from screen_scribe.session import Capture, Session, make_private_dir, remove_leftovers


def mode_of(path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def add_image(session: Session, job_id: int) -> Capture:
    path = session.new_image_path()
    path.write_bytes(b"png")
    capture = Capture(job_id, path, datetime.now())
    session.add(capture)
    return capture


def fake_result(text: str) -> OcrResult:
    lines = [Line(t, 0, i * 0.03, len(t) * 0.01, 0.02, None) for i, t in enumerate(text.splitlines())]
    return OcrResult(text, lines, "test", len(text.split()), None, 0.1)


def test_session_folders_are_owner_only(tmp_path):
    root = tmp_path / "screen-scribe"
    session = Session.start(root)
    assert mode_of(root) == 0o700
    assert mode_of(session.folder) == 0o700
    assert session.folder.parent == root


def test_private_dir_is_tightened_even_if_it_existed(tmp_path):
    folder = tmp_path / "open"
    folder.mkdir(mode=0o755)
    make_private_dir(folder)
    assert mode_of(folder) == 0o700


def test_image_names_are_unique_within_one_second(tmp_path):
    session = Session.start(tmp_path)
    assert len({session.new_image_path() for _ in range(50)}) == 50


def test_two_sessions_never_share_a_folder(tmp_path):
    assert Session.start(tmp_path).folder != Session.start(tmp_path).folder


def test_removing_a_capture_deletes_its_image(tmp_path):
    session = Session.start(tmp_path)
    first, second = add_image(session, 1), add_image(session, 2)
    session.remove(first)
    assert not first.path.exists()
    assert second.path.exists()
    assert session.captures == [second]


def test_ending_a_session_deletes_its_images_and_folder(tmp_path):
    session = Session.start(tmp_path)
    paths = [add_image(session, i).path for i in range(3)]
    session.delete_files()
    assert not any(path.exists() for path in paths)
    assert not session.folder.exists()
    assert session.captures == []


def test_files_we_did_not_create_are_never_deleted(tmp_path):
    session = Session.start(tmp_path)
    add_image(session, 1)
    yours = session.folder / "notes.txt"
    yours.write_text("keep me")
    session.delete_files()
    assert yours.read_text() == "keep me"


def test_leftovers_from_a_crash_are_removed(tmp_path):
    crashed = tmp_path / "session-20260101-120000-abc"
    crashed.mkdir()
    (crashed / "capture-1.png").write_bytes(b"png")
    (crashed / "capture-2.png").write_bytes(b"png")
    other = tmp_path / "unrelated"
    other.mkdir()
    (other / "capture-3.png").write_bytes(b"png")  # not a session folder

    assert remove_leftovers(tmp_path) == 2
    assert not crashed.exists()
    assert (other / "capture-3.png").exists()


def test_leftover_cleanup_without_a_folder_does_nothing(tmp_path):
    assert remove_leftovers(tmp_path / "missing") == 0


def test_capture_renders_its_markdown_and_drops_edits(tmp_path):
    capture = Capture(1, tmp_path / "x.png", datetime.now())
    assert capture.reading
    capture.result = fake_result("import sys\nsys.exit(0)")
    capture.render("code")
    assert capture.text == "```\nimport sys\nsys.exit(0)\n```\n"
    capture.text, capture.edited = "my edit", True
    capture.render("text")
    assert capture.mode == "text" and not capture.edited
    assert "```" not in capture.text


def test_unsaved_work_tracking(tmp_path):
    session = Session.start(tmp_path)
    assert not session.has_unsaved_work  # nothing captured yet
    capture = add_image(session, 1)
    assert session.has_unsaved_work
    session.saved = True
    assert not session.has_unsaved_work
    session.remove(capture)
    assert not session.has_unsaved_work  # empty again


def test_session_markdown_uses_each_captures_current_text(tmp_path):
    session = Session.start(tmp_path)
    first, second = add_image(session, 1), add_image(session, 2)
    first.text, second.text = "Edited first.", "Second."
    out = session.to_markdown()
    assert out.index("Edited first.") < out.index("Second.")
    assert session.find(2) is second and session.find(99) is None


def test_atomic_save_round_trips_utf8(tmp_path):
    path = tmp_path / "notes.md"
    text = "# Notes\n\n• → ✓ café 漢字\n"
    assert save_text_atomically(path, text) is None
    assert path.read_text(encoding="utf-8") == text
    assert [p.name for p in tmp_path.iterdir()] == ["notes.md"]  # no temp file left


def test_atomic_save_into_a_missing_folder_reports_an_error(tmp_path):
    error = save_text_atomically(tmp_path / "missing" / "notes.md", "x")
    assert error
