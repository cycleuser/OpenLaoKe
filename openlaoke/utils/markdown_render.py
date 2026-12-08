"""Terminal markdown rendering with GFM table support.

rich's Markdown renderer centres tables inside a padded block and lets columns
drift, which reads badly in a terminal. This module keeps Markdown for prose and
code, and renders pipe tables with rich.table so columns stay aligned, CJK width
is measured correctly, and long cells wrap instead of overflowing.
"""

from __future__ import annotations

import re

from rich.console import Console
from rich.markdown import Markdown
from rich.table import Table, box
from rich.text import Text

_SEPARATOR = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)+\|?\s*$")
_CELL_SPLIT = re.compile(r"(?<!\\)\|")
_INLINE = re.compile(r"(\*\*[^*]+\*\*|__[^_]+__|`[^`]+`)")

_TABLE_BOX = box.SIMPLE_HEAD


def looks_like_table_start(lines: list[str], index: int) -> bool:
    if index + 1 >= len(lines):
        return False
    return "|" in lines[index] and bool(_SEPARATOR.match(lines[index + 1]))


def split_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    cells = [cell.strip() for cell in _CELL_SPLIT.split(stripped)]
    return [cell.replace("\\|", "|") for cell in cells]


def column_alignment(separator: str) -> str:
    cells = split_row(separator)
    if not cells:
        return "left"
    first = cells[0]
    return _alignment_of(first)


def _alignment_of(cell: str) -> str:
    cell = cell.strip()
    left = cell.startswith(":")
    right = cell.endswith(":")
    if left and right:
        return "center"
    if right:
        return "right"
    return "left"


def inline_text(source: str) -> Text:
    """Turn `**bold**`, `__bold__` and ``code`` into a styled Text."""
    text = Text()
    position = 0
    for match in _INLINE.finditer(source):
        if match.start() > position:
            text.append(source[position : match.start()].replace("\\|", "|"))
        token = match.group(0)
        if token.startswith("`"):
            text.append(token.strip("`"), style="cyan")
        else:
            text.append(token.strip("*_"), style="bold")
        position = match.end()
    if position < len(source):
        text.append(source[position:].replace("\\|", "|"))
    return text


def render_table(console: Console, header: list[str], alignments: list[str], rows: list[list[str]]):
    columns = max(len(header), max((len(row) for row in rows), default=0))
    table = Table(
        box=_TABLE_BOX,
        show_edge=False,
        pad_edge=False,
        expand=False,
        header_style="bold",
        padding=(0, 1),
    )
    for index in range(columns):
        justify = alignments[index] if index < len(alignments) else "left"
        table.add_column(
            inline_text(header[index]) if index < len(header) else Text(""),
            justify=justify,
            overflow="fold",
            no_wrap=False,
            min_width=3,
        )
    for row in rows:
        padded = row + [""] * (columns - len(row))
        table.add_row(*[inline_text(cell) for cell in padded])
    console.print(table)


def render_markdown(console: Console, text: str, code_theme: str = "monokai") -> None:
    """Render assistant text: GFM tables as real tables, everything else as Markdown.

    Rendering happens once per completed response, so the parser stays linear in
    the response length and never runs while tokens stream in.
    """
    if "|" not in text:
        console.print(Markdown(text, code_theme=code_theme))
        return

    lines = text.splitlines()
    buffer: list[str] = []
    index = 0
    in_fence = False

    def flush() -> None:
        chunk = "\n".join(buffer).strip()
        buffer.clear()
        if chunk:
            console.print(Markdown(chunk, code_theme=code_theme))

    while index < len(lines):
        line = lines[index]
        if line.strip().startswith("```"):
            in_fence = not in_fence
            buffer.append(line)
            index += 1
            continue
        if not line.strip():
            buffer.append(line)
            index += 1
            continue
        if not in_fence and looks_like_table_start(lines, index):
            flush()
            header = split_row(line)
            alignments = [(_alignment_of(cell)) for cell in split_row(lines[index + 1])]
            index += 2
            rows: list[list[str]] = []
            while index < len(lines) and lines[index].strip().startswith("|"):
                rows.append(split_row(lines[index]))
                index += 1
            render_table(console, header, alignments, rows)
            continue
        buffer.append(line)
        index += 1
    flush()
