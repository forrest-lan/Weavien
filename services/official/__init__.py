from __future__ import annotations

from typing import Any

from .checker import check_document


class OfficialDocumentService:
    """Stateless public-document capability service."""

    def check(self, text: str, headings: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        return check_document(text, headings)


__all__ = ["OfficialDocumentService"]
