"""OCR text → Markdown (markdown.py). Inputs are what lines_to_text produces:
one screen line per line, blank lines for big gaps, leading spaces for indentation."""

from datetime import datetime

import pytest

from screen_scribe.markdown import combine_session, demote_headings, fence, join_wrapped, ocr_to_markdown

PYTHON = """\
import sys

def show_on_every_space(widget):
    if sys.platform != "darwin":
        return
    window = widget.window()"""


def md(text: str, mode: str = "auto") -> str:
    """Markdown without the date header."""
    return ocr_to_markdown(text, None, mode)


def test_header_has_the_capture_time():
    out = ocr_to_markdown("Hello.", datetime(2026, 12, 3, 9, 5))
    assert out.startswith("# Capture 2026-12-03 09:05\n\n")


def test_unknown_mode_is_an_error():
    with pytest.raises(ValueError):
        md("text", mode="fancy")


# Prose


def test_screen_wrapped_lines_become_one_paragraph():
    text = "Threads share the memory of their process,\nso two of them can change the same data."
    assert md(text) == "Threads share the memory of their process, so two of them can change the same data.\n"


def test_short_first_line_without_full_stop_is_a_heading():
    text = "Threads\nA thread is a sequence of instructions that the scheduler runs."
    assert md(text) == "## Threads\n\nA thread is a sequence of instructions that the scheduler runs.\n"


def test_hyphen_at_a_line_break_is_kept_and_the_word_rejoined():
    assert join_wrapped(["the synch-", "ronization step"]) == "the synch-ronization step"
    assert join_wrapped(["see Part-", "Two"]) == "see Part- Two"  # capital: not a split word


def test_paragraph_split_mid_sentence_is_merged():
    text = (
        "Threads share the memory of their process, which is why a big gap on the\n"
        "screen\n\ncan split one sentence into two blocks."
    )
    assert md(text) == (
        "Threads share the memory of their process, which is why a big gap on the "
        "screen can split one sentence into two blocks.\n"
    )


def test_a_heading_followed_by_a_lowercase_command_stays_a_heading():
    # Real case (README capture): merging these glued the heading to the command.
    assert md("Development setup\n\nbrew install uv") == "## Development setup\n\nbrew install uv\n"


def test_prose_starting_with_hash_is_escaped():
    assert md("#hashtags are popular these days.") == "\\#hashtags are popular these days.\n"


# Lists


def test_bullets_become_list_items_with_wrapped_lines_joined():
    text = "• Capture a region of the screen\n  and read it\n• Save it as Markdown"
    assert md(text) == "- Capture a region of the screen and read it\n- Save it as Markdown\n"


def test_numbered_items_keep_their_numbers():
    assert md("1. Install\n2) Run") == "1. Install\n2. Run\n"


def test_nested_bullets_are_indented():
    text = "- Sprint 8\n   - thumbnails\n   - delete"
    assert md(text) == "- Sprint 8\n  - thumbnails\n  - delete\n"


def test_a_list_with_code_like_items_is_not_fenced():
    text = "- `build.sh` signs the app;\n- run `uv sync` first;\n- then x = 1"
    assert "```" not in md(text)


# Code


def test_python_code_is_fenced_with_its_indentation():
    # Regression (Sprint 7): Python only had C-style hints, so this became prose.
    out = md(PYTHON)
    assert out == f"```\n{PYTHON}\n```\n"


def test_c_code_is_fenced():
    text = "int main() {\n    return 0;\n}"
    assert md(text) == f"```\n{text}\n```\n"


def test_a_leading_docstring_joins_the_code_after_it():
    text = '"""Helpers for macOS."""\n\n' + PYTHON
    out = md(text)
    assert out.startswith('```\n"""Helpers for macOS."""\n\nimport sys')
    assert out.count("```") == 2  # one fence for everything


def test_prose_then_code_in_one_capture():
    text = "Run the app like this:\n\nimport sys\nsys.exit(main())"
    assert md(text) == "Run the app like this:\n\n```\nimport sys\nsys.exit(main())\n```\n"


def test_text_mode_never_fences():
    assert "```" not in md(PYTHON, mode="text")


def test_code_mode_fences_everything_as_laid_out():
    text = "Some prose\n\n  indented line\n- not a list here"
    assert md(text, mode="code") == f"```\n{text}\n```\n"


def test_fence_is_longer_than_backticks_inside_the_code():
    assert fence("print('```')") == "````\nprint('```')\n````"


def test_fence_removes_common_indentation():
    assert fence("    a = 1\n        b = 2") == "```\na = 1\n    b = 2\n```"


# Sessions


def test_session_has_one_section_per_capture_in_order():
    out = combine_session(
        datetime(2026, 12, 3, 14, 0),
        [
            (datetime(2026, 12, 3, 14, 2), "First capture."),
            (datetime(2026, 12, 3, 14, 5), "Second capture."),
        ],
    )
    assert out == (
        "# Session 2026-12-03 14:00\n\n"
        "## Capture 1 (14:02)\n\nFirst capture.\n\n"
        "## Capture 2 (14:05)\n\nSecond capture.\n"
    )


def test_empty_captures_are_left_out_and_numbering_follows():
    out = combine_session(
        datetime(2026, 12, 3, 14, 0),
        [(datetime(2026, 12, 3, 14, 1), "  \n"), (datetime(2026, 12, 3, 14, 2), "Kept.")],
    )
    assert "## Capture 1 (14:02)" in out
    assert "14:01" not in out and "Capture 2" not in out


def test_headings_in_a_capture_move_one_level_down():
    out = combine_session(datetime(2026, 12, 3), [(datetime(2026, 12, 3), "## Threads\n\nText.")])
    assert "### Threads" in out


def test_hash_lines_inside_code_fences_are_not_headings():
    text = "```\n# a Python comment\n```\n# Real heading"
    assert demote_headings(text) == "```\n# a Python comment\n```\n## Real heading"


def test_a_longer_fence_is_only_closed_by_a_long_enough_one():
    text = "````\n```\n# still code\n````\n# heading"
    assert demote_headings(text) == "````\n```\n# still code\n````\n## heading"


def test_hashtags_and_deepest_headings_are_left_alone():
    assert demote_headings("#hashtag\n###### six") == "#hashtag\n###### six"
