"""Transport offset space.

The kernel is Python, where a string index counts Unicode *code points*. Its only
consumer is a browser, where a string index counts UTF-16 *code units*. The two
agree for the whole BMP and diverge by exactly one for every astral character
(emoji, rare CJK ideographs, mathematical alphanumerics) that appears before a
position.

Nothing in a document payload announces that divergence, so a single emoji
silently shifts every later range by one: a heading's decoration stops one
character short, and a commit mutation lands one character early. The fix is to
cross the boundary in one declared unit — UTF-16 code units — and convert here,
where the Source text that the offsets refer to is still available.

Only offsets move. The text itself is never rewritten.
"""

from __future__ import annotations

from bisect import bisect_left
import re
from typing import Any

_ASTRAL = re.compile(r"[\U00010000-\U0010FFFF]")


class SourceOffsetSpace:
    """A code-point index space mapped onto a UTF-16 code-unit index space."""

    __slots__ = ("_astral", "_starts", "_length")

    def __init__(self, text: str) -> None:
        # ``finditer`` keeps the scan in C; the list is empty for the common
        # all-BMP document, which makes every conversion an identity.
        self._length = len(text)
        self._astral = [match.start() for match in _ASTRAL.finditer(str(text or ""))]
        # UTF-16 start offset of each astral character.
        self._starts = [position + index for index, position in enumerate(self._astral)]

    @property
    def is_identity(self) -> bool:
        return not self._astral

    def to_utf16(self, codepoint: int) -> int:
        if not _is_offset(codepoint) or not 0 <= codepoint <= self._length:
            raise ValueError("invalid code-point offset")
        return codepoint + bisect_left(self._astral, codepoint)

    def to_codepoint(self, unit: int) -> int:
        if not _is_offset(unit) or not 0 <= unit <= self._length + len(self._astral):
            raise ValueError("invalid UTF-16 offset")
        count = bisect_left(self._starts, unit)
        if count and self._starts[count - 1] + 1 == unit:
            raise ValueError("UTF-16 offset splits a surrogate pair")
        return unit - count


def _is_offset(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _convert_code_tokens(container: dict[str, Any], original: dict[str, Any], text: str, space: SourceOffsetSpace, direction: str) -> None:
    """Code-token spans are relative to their fenced block's content range."""
    tokens = original.get("codeTokens")
    content = original.get("contentRange")
    if not isinstance(tokens, list) or not isinstance(content, dict) or not text:
        return
    start = content.get("from")
    end = content.get("to")
    if not _is_offset(start) or not _is_offset(end) or start > end:
        return
    if direction == "in":
        start, end = space.to_codepoint(start), space.to_codepoint(end)
    inner = SourceOffsetSpace(text[start:end])
    converted = []
    for token in tokens:
        if isinstance(token, list) and len(token) >= 3 and _is_offset(token[0]) and _is_offset(token[1]) and token[1] >= 0:
            item = list(token)
            convert = inner.to_utf16 if direction == "out" else inner.to_codepoint
            finish = convert(item[0] + item[1])
            item[0] = convert(item[0])
            item[1] = finish - item[0]
            converted.append(item)
            continue
        raise ValueError("invalid relative code token")
    container["codeTokens"] = converted


def _walk(value: Any, space: SourceOffsetSpace, direction: str, text: str) -> Any:
    if isinstance(value, list):
        return [_walk(item, space, direction, text) for item in value]
    if not isinstance(value, dict):
        return value

    out: dict[str, Any] = {key: _walk(item, space, direction, text) for key, item in value.items()}
    _convert_code_tokens(out, value, text, space, direction)

    start = value.get("from")
    end = value.get("to")
    if "from" in value and "to" in value:
        if not _is_offset(start) or not _is_offset(end) or start > end:
            raise ValueError("invalid range offsets")
        convert = space.to_utf16 if direction == "out" else space.to_codepoint
        out["from"] = convert(start)
        out["to"] = convert(end)
    return out


def convert_offsets(value: Any, text: str, *, direction: str) -> Any:
    """Convert every ``{from, to}`` range in a payload between offset spaces.

    ``direction="out"`` converts kernel code points to transport UTF-16 units;
    ``direction="in"`` converts transport units back to kernel code points. The
    payload is copied, so the caller's structures are never mutated.
    """

    if direction not in {"in", "out"}:
        raise ValueError("invalid offset conversion direction")
    space = SourceOffsetSpace(text)
    return _walk(value, space, str(direction), str(text or ""))
