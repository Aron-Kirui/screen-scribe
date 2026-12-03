"""Turn OCR text into Markdown. Pure functions, no UI (easy to unit-test).

Input is the text from ocr.lines_to_text(): one screen line per line, blank
lines where the vertical gap was large, leading spaces for indentation.

These are cautious rules of thumb; the user fixes the rest in the editor.
- Code-looking blocks become fenced code blocks, indentation kept.
- Bullet / numbered lines become Markdown list items; wrapped continuation
  lines are joined onto their item.
- Other lines are prose: screen-wrapped lines are joined into one paragraph.
- A short first line without end punctuation becomes a heading.
"""

import re
import textwrap
from dataclasses import dataclass
from datetime import datetime

BULLET_RE = re.compile(r"^(\s*)[•◦▪▫‣∙·●○■□–\-*]\s+(.*)$")
NUMBERED_RE = re.compile(r"^(\s*)(\d{1,3})[.)]\s+(.*)$")
CODE_HINT_RE = re.compile(
    r"""(
      # C-like
        [{};]\s*$                                   # ends with { } or ;
      | ^\s*[{}]                                    # starts with a brace
      | ^\s*(//|/\*|\*/)                            # C-style comment
      | ^\s*\#\s*(include|define|if|ifdef|endif|pragma)\b
      | (==|!=|\+\+|::|&&|\|\|)                     # operators rare in prose
      | ^\s*(const|let|var|function)\b
      # Python
      | ^\s*(import\s+[\w.]+|from\s+[\w.]+\s+import\b)
      | ^\s*(async\s+)?(def|class|if|elif|else|for|while|try|except|finally|with|match|case)\b[^:]*:\s*(\#.*)?$
      | ^\s*(async\s+)?def\s+\w+\s*\(                 # def name(  (even if cut off)
      | ^\s*class\s+[A-Z]\w*\s*[(:]                   # class Name: / class Name(
      | ^\s*(return|raise|yield|pass|break|continue)\b
      | ^\s*@\w+                                    # decorator
      # any language
      | ^\s*[A-Za-z_][\w.]*(\[[^\]]*\])?\s*[+\-*/%|&]?=\s*[^=\s]   # NAME = value
      | ^\s*[\w.]+\(.*\)\s*$                       # call on its own line: foo.bar(x)
      | ^\s*[\w.]+,\s*$                             # item in a multi-line list
      | [(\[{]\s*$                                 # line ends with an opening bracket
      | ^\s*[)\]}]+[,;:]?\s*$                       # closing bracket on its own line
    )""",
    re.VERBOSE,
)
# Start of a docstring / block comment (OCR may garble the quotes: '\'\'\'\'\'').
DOC_OPEN_RE = re.compile(r"""^\s*([rRbBuU]?["'‘’“”]{3}|/\*)""")
SENTENCE_END = ('.', '!', '?', ':', ';', ')', '"', "'", "”", "’")
HEADING_MAX_WORDS = 8
CODE_RATIO = 0.6  # share of code-looking lines for a block to count as code
# A block with nested indentation needs just one code-looking line: OCR'd
# prose never has nested indentation (lists are handled before this).


@dataclass
class Block:
    kind: str  # "code" | "list" | "paragraph" | "heading"
    lines: list[str]  # code: raw lines; list: rendered items; else: one text


MODES = ("auto", "text", "code")


def ocr_to_markdown(text: str, captured_at: datetime | None = None, mode: str = "auto") -> str:
    """Convert OCR text to a Markdown document.

    mode="auto": decide per block (code fences, lists, paragraphs).
    mode="text": never fence; everything becomes paragraphs/lists/headings.
    mode="code": the whole text, exactly as laid out, in one code fence.
    """
    header = f"# Capture {captured_at:%Y-%m-%d %H:%M}\n\n" if captured_at else ""
    if mode == "code":
        return header + fence("\n".join(text.splitlines())) + "\n"
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode!r}")

    raw_blocks = _split_blocks(text)
    if mode == "auto":
        is_code = [_is_code_block(raw) for raw in raw_blocks]
        _absorb_docstrings(raw_blocks, is_code)
    else:
        is_code = [False] * len(raw_blocks)

    blocks: list[Block] = []
    for raw, code in zip(raw_blocks, is_code):
        blocks.extend([Block("code", raw)] if code else _convert_block(raw))
    blocks = _merge_blocks(blocks)

    parts = []
    for block in blocks:
        if block.kind == "code":
            parts.append(fence("\n".join(block.lines)))
        elif block.kind == "list":
            parts.append("\n".join(block.lines))
        elif block.kind == "heading":
            parts.append(f"## {block.lines[0]}")
        else:
            parts.append(_escape_start(block.lines[0]))
    return header + "\n\n".join(parts) + "\n"


def combine_session(started_at: datetime, sections: list[tuple[datetime, str]]) -> str:
    """One document for a session: a title, then one section per capture.

    `sections` are (captured_at, markdown) in capture order. Empty captures
    (nothing read, or text deleted) are left out; numbering follows the
    sections that are kept. Headings inside a capture move one level down
    so they sit under that capture's "## Capture N" heading.
    """
    parts = [f"# Session {started_at:%Y-%m-%d %H:%M}"]
    number = 0
    for captured_at, body in sections:
        body = body.strip("\n")
        if not body.strip():
            continue
        number += 1
        parts.append(f"## Capture {number} ({captured_at:%H:%M})")
        parts.append(demote_headings(body))
    return "\n\n".join(parts) + "\n"


FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
HEADING_RE = re.compile(r"^(#{1,5})(\s)")


def demote_headings(text: str) -> str:
    """Add one # to each Markdown heading, except inside code fences
    (a "# comment" in Python code is not a heading)."""
    out, open_fence = [], None
    for line in text.splitlines():
        fence_match = FENCE_RE.match(line)
        if open_fence is None and fence_match:
            open_fence = fence_match[1]
        elif open_fence is not None and fence_match:
            run = fence_match[1]
            # A fence closes only with the same character, at least as long.
            if run[0] == open_fence[0] and len(run) >= len(open_fence) and not line.strip()[len(run):]:
                open_fence = None
        elif open_fence is None:
            line = HEADING_RE.sub(r"#\1\2", line)
        out.append(line)
    return "\n".join(out)


def fence(code: str) -> str:
    """Wrap code in a fence, keeping its layout (common indentation removed).

    The fence is longer than any run of backticks inside the code, so code
    that itself contains ``` can't end the block early.
    """
    code = textwrap.dedent(code).strip("\n")
    longest = max((len(run) for run in re.findall(r"`+", code)), default=0)
    ticks = "`" * max(3, longest + 1)
    return f"{ticks}\n{code}\n{ticks}"


# helpers


def _split_blocks(text: str) -> list[list[str]]:
    """Split on blank lines, keeping each line's indentation."""
    blocks, current = [], []
    for line in text.splitlines():
        if line.strip():
            current.append(line.rstrip())
        elif current:
            blocks.append(current)
            current = []
    if current:
        blocks.append(current)
    return blocks


def is_code_line(line: str) -> bool:
    return bool(CODE_HINT_RE.search(line))


def _is_list_line(line: str) -> bool:
    return bool(BULLET_RE.match(line) or NUMBERED_RE.match(line))


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def _is_code_block(lines: list[str]) -> bool:
    """Code if most lines look like code, or if the block has nested
    indentation and at least one code-looking line."""
    if _is_list_line(lines[0]):
        return False
    code_lines = sum(is_code_line(line) for line in lines)
    indents = [_indent(line) for line in lines]
    nested = max(indents) - min(indents) >= 2
    return code_lines / len(lines) >= CODE_RATIO or (nested and code_lines >= 1)


def _absorb_docstrings(blocks: list[list[str]], is_code: list[bool]) -> None:
    """A docstring/comment block (and the prose blocks after it) that leads
    into code belongs to that code: e.g. a Python file starting with \"\"\"…\"\"\"."""
    for i, lines in enumerate(blocks):
        if is_code[i] or not DOC_OPEN_RE.match(lines[0]):
            continue
        j = i + 1
        while j < len(blocks) and not is_code[j]:
            j += 1
        if j < len(blocks):  # code follows → everything from i up to it is code
            for k in range(i, j):
                is_code[k] = True


def _convert_block(lines: list[str]) -> list[Block]:
    if any(_is_list_line(line) for line in lines):
        return _convert_list(lines)
    return _convert_prose(lines)


def _convert_prose(lines: list[str]) -> list[Block]:
    stripped = [line.strip() for line in lines]
    first = stripped[0]
    looks_like_heading = (
        any(ch.isalpha() for ch in first)  # not a lone "→" or "•"
        and len(first.split()) <= HEADING_MAX_WORDS
        and not first.endswith(SENTENCE_END + (",",))
        and (len(stripped) == 1 or len(first) < 0.6 * len(stripped[1]))
    )
    if looks_like_heading and (len(stripped) > 1 or first[:1].isupper() or first[:1] == "["):
        rest = stripped[1:]
        return [Block("heading", [first])] + ([Block("paragraph", [join_wrapped(rest)])] if rest else [])
    return [Block("paragraph", [join_wrapped(stripped)])]


def _convert_list(lines: list[str]) -> list[Block]:
    """Bullet/numbered items; non-bullet lines continue the previous item."""
    blocks: list[Block] = []
    lead: list[str] = []  # prose before the first item
    items: list[tuple[int, str, list[str]]] = []  # (indent, marker, text parts)

    for line in lines:
        bullet, numbered = BULLET_RE.match(line), NUMBERED_RE.match(line)
        if bullet:
            items.append((len(bullet[1]), "-", [bullet[2].strip()]))
        elif numbered:
            items.append((len(numbered[1]), f"{numbered[2]}.", [numbered[3].strip()]))
        elif items:
            items[-1][2].append(line.strip())
        else:
            lead.append(line.strip())

    if lead:
        blocks.extend(_convert_prose(lead))
    base = min(indent for indent, _, _ in items)
    rendered = []
    for indent, marker, parts in items:
        level = min(round((indent - base) / 3), 3)  # ~3+ chars deeper = nested
        rendered.append(f"{'  ' * level}{marker} {join_wrapped(parts)}")
    blocks.append(Block("list", rendered))
    return blocks


def join_wrapped(lines: list[str]) -> str:
    """Join screen-wrapped lines. 'synch-' + 'incr' → 'synch-incr'."""
    text = ""
    for line in lines:
        if not text:
            text = line
        elif text.endswith("-") and line[:1].islower():
            text += line  # keep the hyphen; just remove the line break
        else:
            text += " " + line
    return text


def _merge_blocks(blocks: list[Block]) -> list[Block]:
    """Merge neighbours that were split by layout, not meaning.

    - consecutive code blocks → one fence (blank line kept between them)
    - a paragraph that doesn't end a sentence + one starting lowercase → one
      (a heading is never merged: "Setup" + "brew install …" is a real
      heading followed by a command)
    """
    merged: list[Block] = []
    for block in blocks:
        prev = merged[-1] if merged else None
        if prev and prev.kind == block.kind == "code":
            prev.lines.extend([""] + block.lines)
        elif (
            prev
            and prev.kind == block.kind == "paragraph"
            and not prev.lines[0].endswith(SENTENCE_END)
            and block.lines[0][:1].islower()
        ):
            prev.lines[0] = join_wrapped([prev.lines[0], block.lines[0]])
        else:
            merged.append(block)
    return merged


def _escape_start(text: str) -> str:
    """Stop prose starting with # or > from turning into a heading/quote."""
    return "\\" + text if text[:1] in ("#", ">") else text
