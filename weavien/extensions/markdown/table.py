from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Sequence

from weavien.contracts import TextRange


_SEPARATOR = re.compile(r"^:?-{3,}:?$")


def _split_row(text: str) -> tuple[str, ...] | None:
    """Split one conservative GFM table row.

    Escaped pipes stay inside a cell. Optional leading/trailing pipes are layout
    sugar and are not represented as cells. Alpha7 intentionally does not parse
    nested inline Markdown here; table cells are structured text values and the
    original Markdown source remains authoritative.
    """

    if "|" not in text:
        return None

    stripped = text.strip()
    if not stripped:
        return None

    start = 1 if stripped.startswith("|") else 0
    end = len(stripped) - 1 if stripped.endswith("|") and not stripped.endswith(r"\|") else len(stripped)
    body = stripped[start:end]

    cells: list[str] = []
    current: list[str] = []
    escaped = False
    code_width = 0
    offset = 0
    while offset < len(body):
        char = body[offset]
        if escaped:
            if char == "|":
                current.append("|")
            else:
                current.extend(("\\", char))
            escaped = False
            offset += 1
            continue
        if char == "\\":
            escaped = True
            offset += 1
            continue
        if char == "`":
            run_end = offset
            while run_end < len(body) and body[run_end] == "`":
                run_end += 1
            width = run_end - offset
            if code_width == width:
                code_width = 0
            elif not code_width and "`" * width in body[run_end:]:
                code_width = width
            current.append(body[offset:run_end])
            offset = run_end
            continue
        if char == "|" and not code_width:
            cells.append("".join(current).strip())
            current = []
            offset += 1
            continue
        current.append(char)
        offset += 1
    if escaped:
        current.append("\\")
    cells.append("".join(current).strip())
    return tuple(cells)


def _alignment(marker: str) -> str | None:
    marker = marker.strip()
    if not _SEPARATOR.fullmatch(marker):
        return None
    left = marker.startswith(":")
    right = marker.endswith(":")
    if left and right:
        return "center"
    if right:
        return "right"
    if left:
        return "left"
    return "none"


def _escape_cell(value: object) -> str:
    text = str(value if value is not None else "")
    text = text.replace("\r", " ").replace("\n", " ")
    return text.replace("\\", "\\\\").replace("|", r"\|").strip()


@dataclass(frozen=True, slots=True)
class TableData:
    headers: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]
    alignments: tuple[str, ...]

    @property
    def columns(self) -> int:
        return len(self.headers)

    def to_dict(self) -> dict[str, object]:
        return {
            "headers": list(self.headers),
            "rows": [list(row) for row in self.rows],
            "alignments": list(self.alignments),
            "columns": self.columns,
        }

    def serialize(self) -> str:
        if not self.headers:
            raise ValueError("table requires at least one column")
        columns = len(self.headers)
        if len(self.alignments) != columns:
            raise ValueError("table alignment count mismatch")
        if any(len(row) != columns for row in self.rows):
            raise ValueError("table row column count mismatch")

        def row(values: Sequence[object]) -> str:
            return "| " + " | ".join(_escape_cell(value) for value in values) + " |"

        markers = {
            "none": "---",
            "left": ":---",
            "center": ":---:",
            "right": "---:",
        }
        separator = [markers.get(value, "---") for value in self.alignments]
        lines = [row(self.headers), row(separator)]
        lines.extend(row(values) for values in self.rows)
        return "\n".join(lines)

    @classmethod
    def from_payload(cls, value: object, *, fallback_alignments: Sequence[str] = ()) -> "TableData":
        if not isinstance(value, dict):
            raise ValueError("table payload must be an object")
        raw_headers = value.get("headers")
        raw_rows = value.get("rows")
        if not isinstance(raw_headers, list) or not raw_headers:
            raise ValueError("table headers are required")
        if len(raw_headers) > 64:
            raise ValueError("table has too many columns")
        if not isinstance(raw_rows, list) or len(raw_rows) > 2000:
            raise ValueError("invalid table rows")

        headers = tuple(str(cell) for cell in raw_headers)
        columns = len(headers)
        rows: list[tuple[str, ...]] = []
        for raw_row in raw_rows:
            if not isinstance(raw_row, list) or len(raw_row) != columns:
                raise ValueError("table row column count mismatch")
            rows.append(tuple(str(cell) for cell in raw_row))

        raw_alignments = value.get("alignments")
        if isinstance(raw_alignments, list) and len(raw_alignments) == columns:
            alignments = cls._validate_alignments(raw_alignments, columns)
        elif len(tuple(fallback_alignments)) == columns:
            alignments = cls._validate_alignments(fallback_alignments, columns)
        else:
            alignments = ("none",) * columns
        return cls(headers, tuple(rows), alignments)

    @staticmethod
    def _validate_alignments(values: Sequence[object], columns: int) -> tuple[str, ...]:
        """Validate declared alignment values.

        Alignment is Table structured information with exactly one serializer, so
        an unknown value is a caller/renderer bug. It must be rejected instead of
        being silently rewritten to ``none``, which would preserve the bug as
        quiet data loss.
        """
        allowed = {"none", "left", "center", "right"}
        alignments = tuple(str(item) for item in values)
        if len(alignments) != columns:
            raise ValueError("table_alignment_count_mismatch")
        invalid = [item for item in alignments if item not in allowed]
        if invalid:
            raise ValueError(f"table_alignment_invalid:{invalid[0]}")
        return alignments


@dataclass(frozen=True, slots=True)
class ParsedTable:
    source: TextRange
    data: TableData
    header_range: TextRange
    separator_range: TextRange
    row_ranges: tuple[TextRange, ...]
    next_index: int


class MarkdownTableParser:
    """Conservative top-level GFM table recognizer used by the structure layer."""

    def parse(self, lines: Sequence[object], index: int) -> ParsedTable | None:
        if index < 0 or index + 1 >= len(lines):
            return None
        header_line = lines[index]
        separator_line = lines[index + 1]
        headers = _split_row(str(header_line.text))
        markers = _split_row(str(separator_line.text))
        if not headers or not markers or len(headers) != len(markers):
            return None
        alignments = tuple(_alignment(marker) for marker in markers)
        if any(value is None for value in alignments):
            return None
        columns = len(headers)

        rows: list[tuple[str, ...]] = []
        row_ranges: list[TextRange] = []
        cursor = index + 2
        while cursor < len(lines):
            line = lines[cursor]
            if not str(line.text).strip():
                break
            values = _split_row(str(line.text))
            if values is None:
                break
            normalized = tuple((list(values) + [""] * columns)[:columns])
            rows.append(normalized)
            row_ranges.append(TextRange(int(line.start), int(line.content_end)))
            cursor += 1

        last_line = lines[cursor - 1] if cursor > index + 1 else separator_line
        return ParsedTable(
            source=TextRange(int(header_line.start), int(last_line.content_end)),
            data=TableData(tuple(headers), tuple(rows), tuple(value or "none" for value in alignments)),
            header_range=TextRange(int(header_line.start), int(header_line.content_end)),
            separator_range=TextRange(int(separator_line.start), int(separator_line.content_end)),
            row_ranges=tuple(row_ranges),
            next_index=cursor,
        )
