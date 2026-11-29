from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .context import AIContext

VALID_SCOPES = frozenset({"selection", "document", "auto"})


@dataclass(frozen=True)
class ResolvedTaskScope:
    requested: str
    resolved: str
    context: AIContext


def normalize_scope(value: Any, *, default: str = "auto") -> str:
    scope = str(value or default).strip().lower()
    if scope not in VALID_SCOPES:
        raise ValueError(f"Unsupported AI task scope: {scope}")
    return scope


def resolve_scope(value: Any, context: AIContext | None, *, default: str = "auto") -> str:
    scope = normalize_scope(value, default=default)
    context = context or AIContext()
    if scope == "auto":
        scope = "selection" if context.selection.strip() else "document"
    if scope == "selection" and not context.selection.strip():
        raise ValueError("该任务的处理范围是选区，但当前没有选中文本")
    if scope == "document" and not context.document.strip():
        raise ValueError("该任务的处理范围是全文，但当前文档内容为空")
    return scope


def scoped_context(
    context: AIContext | None,
    scope: Any,
    *,
    include_nearby: bool = True,
) -> ResolvedTaskScope:
    context = context or AIContext()
    requested = normalize_scope(scope)
    resolved = resolve_scope(requested, context)
    if resolved == "selection":
        scoped = AIContext(
            selection=context.selection,
            nearby=context.nearby if include_nearby else "",
            document="",
            nearby_truncated=context.nearby_truncated if include_nearby else False,
            references=context.references,
            retrieval_requested=context.retrieval_requested,
            references_truncated=context.references_truncated,
        )
    else:
        scoped = AIContext(
            selection="", nearby="", document=context.document,
            document_truncated=context.document_truncated,
            references=context.references,
            retrieval_requested=context.retrieval_requested,
            references_truncated=context.references_truncated,
        )
    return ResolvedTaskScope(requested=requested, resolved=resolved, context=scoped)
