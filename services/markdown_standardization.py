"""Shared, deterministic Markdown normalization for indexing and AI context."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


_FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
_ZERO_WIDTH = ("\ufeff", "\u200b", "\u200c", "\u200d", "\u2060")


@dataclass(frozen=True)
class MarkdownNormalizationResult:
    markdown: str
    changed: bool
    input_characters: int
    output_characters: int
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": True,
            "markdown": self.markdown,
            "changed": self.changed,
            "inputCharacters": self.input_characters,
            "outputCharacters": self.output_characters,
            "warnings": list(self.warnings),
        }


class MarkdownStandardizationService:
    """Normalize already-extracted text without changing the original file.

    Conversion from external formats must be delegated to the application's
    existing document-to-Markdown converter. This service only standardizes its
    Markdown/text output; it deliberately does not pretend to parse PDF/DOCX.
    """

    def normalize(self, content: str, source_format: str = "markdown") -> MarkdownNormalizationResult:
        if not isinstance(content, str):
            raise TypeError("Markdown 标准化输入必须是文本")
        original = content
        text = content.replace("\r\n", "\n").replace("\r", "\n")
        for char in _ZERO_WIDTH:
            text = text.replace(char, "")
        lines = text.split("\n")
        out: list[str] = []
        in_fence = False
        fence_char = ""
        fence_len = 0
        blank_count = 0
        for line in lines:
            fence = _FENCE.match(line)
            if fence:
                marker = fence.group(1)
                if not in_fence:
                    in_fence = True
                    fence_char, fence_len = marker[0], len(marker)
                elif marker[0] == fence_char and len(marker) >= fence_len:
                    in_fence = False
                out.append(line.rstrip() if not in_fence else line)
                blank_count = 0
                continue
            if in_fence:
                out.append(line)
                continue
            # Preserve Markdown hard line breaks in prose, but clean heading/list trailing spaces.
            stripped = line.rstrip(" \t")
            is_heading = bool(re.match(r"^ {0,3}#{1,6}[ \t]+", line))
            if line.endswith("  ") and stripped and not is_heading:
                stripped += "  "
            if not stripped.strip():
                blank_count += 1
                if blank_count <= 1:
                    out.append("")
                continue
            blank_count = 0
            out.append(stripped)
        normalized = "\n".join(out).strip("\n")
        if normalized:
            normalized += "\n"
        return MarkdownNormalizationResult(
            markdown=normalized,
            changed=normalized != original,
            input_characters=len(original),
            output_characters=len(normalized),
            warnings=(),
        )
