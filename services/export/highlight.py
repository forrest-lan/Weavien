"""Shared syntax-highlighting vocabulary for the exporter.

The tokenizer itself lives in the Markdown Extension
(`weavien.extensions.markdown.syntax`) because fenced-code syntax is Markdown
syntax, and because the live editor and the exporter must colour code
identically: one vocabulary, one set of colours. This module keeps the export
import path stable.
"""

from __future__ import annotations

from weavien.extensions.markdown.syntax import (  # noqa: F401
    LanguageProfile,
    TOKEN_KINDS,
    Token,
    code_tokens,
    highlight,
    plain_text,
    resolve_language,
)

__all__ = [
    "LanguageProfile",
    "TOKEN_KINDS",
    "Token",
    "code_tokens",
    "highlight",
    "plain_text",
    "resolve_language",
]
