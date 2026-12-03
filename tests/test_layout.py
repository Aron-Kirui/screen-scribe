"""Rebuilding text layout from OCR line boxes (ocr.group_rows, ocr.lines_to_text).

The boxes are made up, as if from a monospace screen: every character is
CHAR wide, every line LINE_H tall, one row every PITCH. No OCR engine runs.
"""

from screen_scribe.ocr import Line, group_rows, lines_to_text, tesseract_data_to_lines

CHAR = 0.01  # character width (fraction of the image width)
LINE_H = 0.02  # line height
PITCH = 0.03  # top of one row to the top of the next (gap 0.01)


def piece(text: str, row: float, col: int = 0) -> Line:
    """`text` starting at character column `col` on screen row `row`."""
    return Line(text, x=col * CHAR, y=row * PITCH, width=len(text) * CHAR, height=LINE_H, confidence=None)


def test_no_lines_gives_empty_text():
    assert lines_to_text([]) == ""
    assert group_rows([]) == []


def test_rows_come_out_top_to_bottom_whatever_the_input_order():
    lines = [piece("third", 2), piece("first", 0), piece("second", 1)]
    assert lines_to_text(lines) == "first\nsecond\nthird"


def test_indentation_is_rebuilt_from_the_left_edge():
    lines = [
        piece("def run(job):", 0),
        piece("if job:", 1, col=4),
        piece("return job", 2, col=8),
    ]
    assert lines_to_text(lines) == "def run(job):\n    if job:\n        return job"


def test_offsets_under_two_characters_are_not_indentation():
    lines = [piece("Some prose", 0), piece("wobbles a bit", 1, col=1)]
    assert lines_to_text(lines) == "Some prose\nwobbles a bit"


def test_a_big_gap_becomes_one_blank_line_by_default():
    lines = [piece("Paragraph one.", 0), piece("Paragraph two.", 3)]  # rows 1-2 empty
    assert lines_to_text(lines) == "Paragraph one.\n\nParagraph two."


def test_keep_blank_lines_counts_the_missing_rows():
    lines = [piece("import os", 0), piece("x = 1", 1), piece("def f():", 4), piece("pass", 5, col=4)]
    assert lines_to_text(lines, keep_blank_lines=True) == "import os\nx = 1\n\n\ndef f():\n    pass"


def test_keep_blank_lines_is_capped_at_three():
    lines = [piece("a = 1", 0), piece("b = 2", 1), piece("c = 3", 12)]
    assert lines_to_text(lines, keep_blank_lines=True) == "a = 1\nb = 2\n\n\n\nc = 3"


def test_pieces_of_one_screen_line_are_joined():
    # Regression (Sprint 7): Vision returned "def" and the rest of the line
    # as two pieces, and each piece came out on its own line.
    lines = [
        piece("def", 0),
        Line("ocr_to_markdown(text):", x=4 * CHAR, y=0.002, width=22 * CHAR, height=LINE_H, confidence=None),
        piece("return text", 1, col=4),
    ]
    assert lines_to_text(lines) == "def ocr_to_markdown(text):\n    return text"


def test_spaces_between_pieces_follow_the_gap():
    # Two spaces before a comment survive (the comment is a separate piece).
    lines = [piece("x = 1", 0), piece("# note", 0, col=7)]
    rows = group_rows(lines)
    assert len(rows) == 1
    assert rows[0].text == "x = 1  # note"
    assert rows[0].width == 13 * CHAR


def test_tesseract_words_are_grouped_into_lines():
    level = 5  # Tesseract's "word" level
    data = {
        "level": [level, level, level, 4],
        "text": ["Hello", "world", "Again", ""],
        "block_num": [1, 1, 1, 1],
        "par_num": [1, 1, 1, 1],
        "line_num": [1, 1, 2, 2],
        "left": [10, 70, 10, 0],
        "top": [10, 12, 40, 0],
        "width": [50, 50, 50, 0],
        "height": [20, 18, 20, 0],
        "conf": ["90", "80", "-1", "-1"],
    }
    lines = tesseract_data_to_lines(data, image_width=200, image_height=100)
    assert [line.text for line in lines] == ["Hello world", "Again"]
    first = lines[0]
    assert (first.x, first.y, first.width, first.height) == (0.05, 0.1, 0.55, 0.2)
    assert abs(first.confidence - 0.85) < 1e-9
    assert lines[1].confidence is None  # Tesseract gave no score (-1)
