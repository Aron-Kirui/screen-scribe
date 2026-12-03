"""Local OCR. No UI code here.

Engines, tried in order:
  1. Apple Vision (macOS): built in, on-device, best on code and symbols.
  2. Tesseract (any platform): fallback, needs `brew install tesseract`.
More engines (e.g. Windows OCR, or an opt-in LLM) can be added later: any
object with `name` and `recognize(path, scale) -> list[Line]` works.

Try it on any PNG:
    uv run python -m screen_scribe.ocr path/to/capture.png [--engine vision|tesseract] [--scale 2]
"""

import os
import shutil
import statistics
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass
class Line:
    """One line of recognised text. Box is normalised (0–1), origin top-left."""

    text: str
    x: float
    y: float
    width: float
    height: float
    confidence: float | None  # 0–1; None if the engine has no useful score


@dataclass
class OcrResult:
    text: str
    lines: list[Line]
    engine: str
    word_count: int
    mean_confidence: float | None  # 0–100; None if the engine gives no useful score
    seconds: float


class OcrError(RuntimeError):
    pass


class OcrEngine(Protocol):
    name: str

    def recognize(self, path: Path, scale: float) -> list[Line]: ...


# Apple Vision


class VisionEngine:
    """Apple's on-device text recognition (the engine behind Live Text)."""

    name = "vision"

    def recognize(self, path: Path, scale: float) -> list[Line]:
        # Imported here so other platforms never try to load it.
        # `scale` is ignored: Vision reads 1× screen captures fine.
        try:
            import objc
            import Vision
            from Foundation import NSURL
        except ImportError as error:
            raise OcrError("Apple Vision is not available") from error

        # Autorelease pool: frees the Objective-C objects created here
        # promptly, which matters once OCR runs in a worker thread (Sprint 6).
        with objc.autorelease_pool():
            url = NSURL.fileURLWithPath_(str(path))
            handler = Vision.VNImageRequestHandler.alloc().initWithURL_options_(url, None)
            request = Vision.VNRecognizeTextRequest.alloc().init()
            request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
            # Off: language correction "fixes" code into words (tested on
            # captures: code 98.2% → 99.2% without it; prose unchanged).
            request.setUsesLanguageCorrection_(False)
            ok, error = handler.performRequests_error_([request], None)
            if not ok:
                raise OcrError(f"Vision failed: {error}")

            lines = []
            for observation in request.results() or []:
                candidate = observation.topCandidates_(1)[0]
                box = observation.boundingBox()  # normalised, origin bottom-left
                lines.append(
                    Line(
                        text=str(candidate.string()),
                        x=box.origin.x,
                        y=1.0 - box.origin.y - box.size.height,  # → origin top-left
                        width=box.size.width,
                        height=box.size.height,
                        # Vision reports 1.0 for almost everything: not useful.
                        confidence=None,
                    )
                )
        return lines


# Tesseract

# A .app opened from Finder doesn't get Homebrew's folders on PATH, so also
# look in the usual install locations.
TESSERACT_LOCATIONS = ("/opt/homebrew/bin/tesseract", "/usr/local/bin/tesseract")
WORD_LEVEL = 5  # image_to_data rows with level 5 are words


def find_tesseract() -> str:
    found = shutil.which("tesseract")
    if found:
        return found
    for candidate in TESSERACT_LOCATIONS:
        if Path(candidate).is_file():
            return candidate
    raise OcrError("Tesseract not found. Install it with: brew install tesseract")


def tesseract_data_to_lines(data: dict, image_width: int, image_height: int) -> list[Line]:
    """Group image_to_data word rows into Lines (pure function, testable)."""
    groups: dict[tuple, list[int]] = {}
    for i, word in enumerate(data["text"]):
        if data["level"][i] == WORD_LEVEL and word.strip():
            key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
            groups.setdefault(key, []).append(i)

    lines = []
    for indices in groups.values():
        left = min(data["left"][i] for i in indices)
        top = min(data["top"][i] for i in indices)
        right = max(data["left"][i] + data["width"][i] for i in indices)
        bottom = max(data["top"][i] + data["height"][i] for i in indices)
        confs = [float(data["conf"][i]) for i in indices if float(data["conf"][i]) >= 0]
        lines.append(
            Line(
                text=" ".join(data["text"][i].strip() for i in indices),
                x=left / image_width,
                y=top / image_height,
                width=(right - left) / image_width,
                height=(bottom - top) / image_height,
                confidence=sum(confs) / len(confs) / 100 if confs else None,
            )
        )
    return lines


class TesseractEngine:
    name = "tesseract"

    def recognize(self, path: Path, scale: float) -> list[Line]:
        try:
            import pytesseract
            from PIL import Image
        except ImportError as error:
            raise OcrError("pytesseract is not installed") from error
        pytesseract.pytesseract.tesseract_cmd = find_tesseract()

        with Image.open(path) as image:
            width, height = image.size
            if scale != 1:
                # Tesseract does best with text ~20–30 px tall; 1× captures are
                # smaller. pytesseract writes the enlarged copy to a temp file
                # in the per-user temp folder and deletes it afterwards.
                source = image.resize(
                    (round(width * scale), round(height * scale)), Image.Resampling.LANCZOS
                )
                width, height = source.size
            else:
                source = str(path)  # Tesseract reads the file; no extra copy
            data = pytesseract.image_to_data(source, output_type=pytesseract.Output.DICT)
        return tesseract_data_to_lines(data, width, height)


# Lines → text


def group_rows(lines: list[Line]) -> list[Line]:
    """Merge pieces of the same screen line into one Line (pure, testable).

    Vision sometimes returns one visual line as several pieces (e.g. a
    keyword or a comment in another colour). Pieces whose vertical centres
    are within half a line height belong to the same row; they're joined left
    to right, with as many spaces as the horizontal gap is wide.
    """
    if not lines:
        return []
    line_height = statistics.median(line.height for line in lines)
    char_width = statistics.median(line.width / len(line.text) for line in lines if line.text)

    rows: list[list[Line]] = []
    for line in sorted(lines, key=lambda line: line.y + line.height / 2):
        center = line.y + line.height / 2
        if rows:
            row = rows[-1]
            row_center = statistics.mean(piece.y + piece.height / 2 for piece in row)
            if abs(center - row_center) < line_height / 2:
                row.append(line)
                continue
        rows.append([line])

    merged = []
    for row in rows:
        row.sort(key=lambda piece: piece.x)
        text = row[0].text
        for left, right in zip(row, row[1:]):
            gap = right.x - (left.x + left.width)
            spaces = max(1, round(gap / char_width)) if char_width else 1
            text += " " * spaces + right.text
        top = min(piece.y for piece in row)
        bottom = max(piece.y + piece.height for piece in row)
        right_edge = max(piece.x + piece.width for piece in row)
        confs = [piece.confidence for piece in row if piece.confidence is not None]
        merged.append(
            Line(
                text=text,
                x=row[0].x,
                y=top,
                width=right_edge - row[0].x,
                height=bottom - top,
                confidence=sum(confs) / len(confs) if confs else None,
            )
        )
    return merged


def lines_to_text(lines: list[Line], keep_blank_lines: bool = False) -> str:
    """Rebuild text from positioned lines (pure function, testable).

    - Pieces on the same screen row are joined into one line (group_rows).
    - Rows top to bottom.
    - Blank lines where the vertical gap is clearly bigger than normal:
      keep_blank_lines=False → at most one (paragraph break);
      keep_blank_lines=True  → as many as fit in the gap (for code, e.g. the
      two blank lines between Python functions).
    - Indentation from each row's left edge, in character widths, so code
      keeps its structure. Tiny offsets (< 2 characters) are ignored.
    """
    if not lines:
        return ""
    line_height = statistics.median(line.height for line in lines)
    char_width = statistics.median(line.width / len(line.text) for line in lines if line.text)
    rows = group_rows(lines)
    left_edge = min(row.x for row in rows)

    gaps = [b.y - (a.y + a.height) for a, b in zip(rows, rows[1:])]
    # Normal line spacing: only gaps smaller than a line can be "no blank
    # line". With few rows, big gaps would otherwise drag the median up.
    normal = [gap for gap in gaps if 0 < gap < line_height]
    normal_gap = statistics.median(normal) if normal else 0.0
    pitch = line_height + normal_gap  # distance from one line to the next

    out: list[str] = []
    previous_bottom = None
    for row in rows:
        if previous_bottom is not None:
            gap = row.y - previous_bottom
            if keep_blank_lines:
                blanks = round((gap - normal_gap) / pitch) if pitch else 0
                out.extend([""] * max(0, min(blanks, 3)))
            elif gap > 0.9 * line_height:
                out.append("")
        indent = round((row.x - left_edge) / char_width) if char_width else 0
        out.append(" " * indent if indent >= 2 else "")
        out[-1] += row.text
        previous_bottom = row.y + row.height
    return "\n".join(out)


# Public API


def default_engines() -> list[OcrEngine]:
    """Vision then Tesseract on macOS; Tesseract elsewhere.

    SCREEN_SCRIBE_OCR_ENGINE=vision|tesseract forces one engine (handy for
    testing, e.g. the slower Tesseract to see the UI stay responsive).
    """
    forced = os.environ.get("SCREEN_SCRIBE_OCR_ENGINE", "").strip().lower()
    if forced == "tesseract":
        return [TesseractEngine()]
    if forced == "vision":
        return [VisionEngine()]
    if sys.platform == "darwin":
        return [VisionEngine(), TesseractEngine()]
    return [TesseractEngine()]


def ocr_image(
    path: Path | str, scale: float = 1.0, engines: list[OcrEngine] | None = None
) -> OcrResult:
    """OCR one image file with the first engine that works.

    scale only affects Tesseract (enlarge non-Retina captures).
    """
    path = Path(path)
    errors = []
    for engine in engines or default_engines():
        start = time.perf_counter()
        try:
            lines = engine.recognize(path, scale)
        except Exception as error:  # try the next engine
            errors.append(f"{engine.name}: {error}")
            continue
        text = lines_to_text(lines)
        confs = [line.confidence for line in lines if line.confidence is not None]
        return OcrResult(
            text=text,
            lines=lines,
            engine=engine.name,
            word_count=len(text.split()),
            mean_confidence=100 * sum(confs) / len(confs) if confs else None,
            seconds=time.perf_counter() - start,
        )
    raise OcrError("No OCR engine worked. " + "; ".join(errors))


ENGINES = {"vision": VisionEngine, "tesseract": TesseractEngine}


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    args = list(argv)
    scale, engines = 1.0, None
    if "--scale" in args:
        i = args.index("--scale")
        scale = float(args[i + 1])
        del args[i : i + 2]
    if "--engine" in args:
        i = args.index("--engine")
        engines = [ENGINES[args[i + 1]]()]
        del args[i : i + 2]
    result = ocr_image(args[0], scale=scale, engines=engines)
    print(result.text)
    conf = f"{result.mean_confidence:.0f}% conf · " if result.mean_confidence is not None else ""
    print(
        f"\n--- {result.engine}: {result.word_count} words · {conf}{result.seconds:.2f}s",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
