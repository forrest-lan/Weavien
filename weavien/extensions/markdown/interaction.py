from __future__ import annotations

from weavien.contracts import (
    DocumentSnapshot,
    InteractionError,
    InteractionIntent,
    Mutation,
    StructureNode,
)

from .mindmap import (
    normalize_mindmap_label_payload,
    normalize_mindmap_topology_payload,
    rewrite_mindmap_labels,
    rewrite_mindmap_topology,
)
from .table import TableData


class TaskToggleHandler:
    intent_type = "task.toggle"
    node_type = "task_checkbox"

    def mutations_for(
        self,
        snapshot: DocumentSnapshot,
        node: StructureNode,
        _intent: InteractionIntent,
    ) -> tuple[Mutation, ...]:
        fragment = snapshot.text[node.source.start:node.source.end]
        if fragment not in {"[ ]", "[x]", "[X]"}:
            raise InteractionError("task_source_mismatch")
        replacement = "[ ]" if bool(node.attrs.get("checked")) else "[x]"
        return (Mutation.replace(node.source.start, node.source.end, replacement),)


class TableApplyHandler:
    intent_type = "table.apply"
    node_type = "table"

    def mutations_for(
        self,
        _snapshot: DocumentSnapshot,
        node: StructureNode,
        intent: InteractionIntent,
    ) -> tuple[Mutation, ...]:
        current = TableData(
            tuple(str(cell) for cell in (node.attrs.get("headers") or [])),
            tuple(tuple(str(cell) for cell in row) for row in (node.attrs.get("rows") or [])),
            tuple(str(value) for value in (node.attrs.get("alignments") or [])),
        )
        try:
            table = TableData.from_payload(intent.data.get("table"), fallback_alignments=current.alignments)
        except ValueError as exc:
            # A rejected proposal is a semantic verdict, matching the Mindmap
            # handler, not an unexpected kernel fault.
            raise InteractionError(str(exc)) from exc
        return (Mutation.replace(node.source.start, node.source.end, table.serialize()),)


class MindmapApplyHandler:
    intent_type = "mindmap.apply"
    node_type = "mindmap"

    def mutations_for(
        self,
        snapshot: DocumentSnapshot,
        node: StructureNode,
        intent: InteractionIntent,
    ) -> tuple[Mutation, ...]:
        content_range = node.attrs.get("contentRange") or {}
        start = int(content_range.get("from", -1))
        end = int(content_range.get("to", -1))
        if start < node.source.start or end < start or end > node.source.end:
            raise InteractionError("mindmap_content_range_invalid")
        try:
            original = snapshot.text[start:end]
            raw_nodes = intent.data.get("nodes")
            if raw_nodes is not None:
                # Topology proposal: Python Structure stays the authority that
                # validates ids/depths and regenerates the whole body.
                rewritten = rewrite_mindmap_topology(original, normalize_mindmap_topology_payload(raw_nodes))
            else:
                labels = normalize_mindmap_label_payload(intent.data.get("labels"))
                rewritten = rewrite_mindmap_labels(original, labels)
        except ValueError as exc:
            raise InteractionError(str(exc)) from exc
        if rewritten == original:
            return ()
        return (Mutation.replace(start, end, rewritten),)


def markdown_interaction_handlers() -> tuple[object, ...]:
    return (TaskToggleHandler(), TableApplyHandler(), MindmapApplyHandler())
