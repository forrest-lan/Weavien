from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable, Mapping


_HEADING = re.compile(r"^\s*(#{1,6})\s+(.+?)\s*#*\s*$")
_LIST = re.compile(r"^(\s*)(?:[-+*]|\d+[.)])\s+(.+)$")
_LINK = re.compile(r"!?\[([^\]]+)\]\([^)]*\)")
_CODE = re.compile(r"`([^`]*)`")
_EMPHASIS = re.compile(r"(?<!\\)(?:\*\*|__|\*|_)(.+?)(?:\*\*|__|\*|_)")


@dataclass(frozen=True, slots=True)
class MindmapEditableEntry:
    """One source-backed mindmap label.

    ``label_start``/``label_end`` are offsets inside one logical source line.
    They are used only by the Python Markdown Extension when a TempView proposal
    is committed. They are never presentation/editor authority.
    """

    id: str
    label: str
    kind: str
    depth: int
    line_index: int
    label_start: int
    label_end: int


@dataclass(frozen=True, slots=True)
class MindmapParseResult:
    root: dict[str, Any] | None
    count: int
    warnings: tuple[str, ...] = ()
    entries: tuple[MindmapEditableEntry, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        # Source-edit offsets intentionally stay inside the Python Extension.
        # Presentation receives the semantic tree, not source-coordinate data.
        return {
            "root": self.root,
            "count": self.count,
            "warnings": list(self.warnings),
        }


def _clean_label(value: str) -> str:
    text = str(value).strip()
    if not text:
        return ""
    text = _LINK.sub(lambda match: match.group(1), text)
    text = _CODE.sub(lambda match: match.group(1), text)
    # Keep this intentionally conservative: structure parsing must not become a
    # second full Markdown parser. Common emphasis markers are presentation-only
    # noise for a mindmap node label.
    for _ in range(2):
        text = _EMPHASIS.sub(lambda match: match.group(1), text)
    return re.sub(r"\s+", " ", text).strip()


def _plain_label_span(line: str) -> tuple[int, int]:
    start = len(line) - len(line.lstrip())
    end = len(line.rstrip())
    return start, max(start, end)


def parse_mindmap_lines(lines: Iterable[str]) -> MindmapParseResult:
    """Parse source-first mindmap body into a plain structural tree.

    Syntax intentionally matches the historical Weavien source format:
    Markdown headings define branches; list indentation nests beneath the most
    recent heading; plain lines become children of the most recent heading.

    The returned tree contains data only. It has no renderer/editor authority.
    Stable ``n0``/``n1`` ids identify source-backed nodes within this exact
    structure projection and are safe to round-trip through a transient view.
    """

    entries: list[dict[str, Any]] = []
    editable_entries: list[MindmapEditableEntry] = []
    warnings: list[str] = []
    last_heading_depth = -1

    for line_index, raw in enumerate(lines):
        line = str(raw).rstrip("\r\n")
        if not line.strip():
            continue

        heading = _HEADING.match(line)
        if heading:
            depth = len(heading.group(1)) - 1
            label = _clean_label(heading.group(2))
            last_heading_depth = depth
            if label:
                node_id = f"n{len(entries)}"
                entries.append({"id": node_id, "depth": depth, "label": label, "kind": "heading"})
                editable_entries.append(
                    MindmapEditableEntry(
                        node_id,
                        label,
                        "heading",
                        depth,
                        line_index,
                        heading.start(2),
                        heading.end(2),
                    )
                )
            continue

        item = _LIST.match(line)
        if item:
            spaces = len(item.group(1).replace("\t", "  "))
            nested = spaces // 2
            depth = max(0, last_heading_depth + 1 + nested)
            label = _clean_label(item.group(2))
            if label:
                node_id = f"n{len(entries)}"
                entries.append({"id": node_id, "depth": depth, "label": label, "kind": "list"})
                editable_entries.append(
                    MindmapEditableEntry(
                        node_id,
                        label,
                        "list",
                        depth,
                        line_index,
                        item.start(2),
                        item.end(2),
                    )
                )
            continue

        label = _clean_label(line)
        if label:
            depth = max(0, last_heading_depth + 1)
            label_start, label_end = _plain_label_span(line)
            node_id = f"n{len(entries)}"
            entries.append({"id": node_id, "depth": depth, "label": label, "kind": "text"})
            editable_entries.append(
                MindmapEditableEntry(
                    node_id,
                    label,
                    "text",
                    depth,
                    line_index,
                    label_start,
                    label_end,
                )
            )

    if not entries:
        return MindmapParseResult(None, 0, ("思维导图至少需要一个标题或列表项。",), ())

    roots: list[dict[str, Any]] = []
    stack: list[dict[str, Any] | None] = []
    for entry in entries:
        requested_depth = max(0, int(entry["depth"]))
        depth = requested_depth
        while depth > 0 and (depth - 1 >= len(stack) or stack[depth - 1] is None):
            depth -= 1
        if depth != requested_depth:
            warnings.append(f"层级 {requested_depth} 缺少父节点，已归并到层级 {depth}。")

        node: dict[str, Any] = {
            "id": str(entry["id"]),
            "label": str(entry["label"]),
            "children": [],
            "depth": depth,
        }
        if depth == 0:
            roots.append(node)
        else:
            parent = stack[depth - 1]
            if parent is None:
                roots.append(node)
                depth = 0
                node["depth"] = 0
            else:
                parent["children"].append(node)

        if len(stack) <= depth:
            stack.extend([None] * (depth - len(stack) + 1))
        stack[depth] = node
        del stack[depth + 1:]

    if len(roots) == 1:
        root = roots[0]
    else:
        root = {
            "label": "思维导图",
            "children": roots,
            "depth": 0,
            "virtual": True,
        }

    return MindmapParseResult(root, len(entries), tuple(warnings), tuple(editable_entries))


def normalize_mindmap_label_payload(value: Any) -> dict[str, str]:
    """Validate one label-only TempView proposal.

    The view may propose new labels, but it cannot add/remove/reorder nodes or
    provide source coordinates. Exact node identity is validated later against
    the confirmed source projection.
    """

    if not isinstance(value, list):
        raise ValueError("mindmap_labels_invalid")
    labels: dict[str, str] = {}
    for raw in value:
        if not isinstance(raw, Mapping):
            raise ValueError("mindmap_labels_invalid")
        node_id = str(raw.get("id") or "")
        label = str(raw.get("label") or "").strip()
        if not node_id or node_id in labels:
            raise ValueError("mindmap_node_id_invalid")
        if not label:
            raise ValueError("mindmap_label_empty")
        if "\n" in label or "\r" in label:
            raise ValueError("mindmap_label_multiline")
        if len(label) > 500:
            raise ValueError("mindmap_label_too_long")
        labels[node_id] = label
    return labels


def normalize_mindmap_topology_payload(value: Any) -> list[dict[str, Any]]:
    """Validate one topology proposal from a Mindmap TempView.

    The renderer proposes semantic nodes only: a label and a 0-based depth in
    pre-order source order. A missing/empty ``id`` means "this node is new in
    the transient session"; any other id must be a unique non-empty string that
    Python validates later against the confirmed source projection. The payload
    never carries source coordinates.
    """

    if not isinstance(value, list) or not value:
        raise ValueError("mindmap_nodes_invalid")
    if len(value) > 500:
        raise ValueError("mindmap_nodes_too_many")

    nodes: list[dict[str, Any]] = []
    seen: set[str] = set()
    previous_depth: int | None = None
    for index, raw in enumerate(value):
        if not isinstance(raw, Mapping):
            raise ValueError("mindmap_nodes_invalid")
        raw_id = raw.get("id")
        if raw_id is None or raw_id == "":
            node_id = ""
        else:
            node_id = str(raw_id)
            if not node_id or node_id in seen:
                raise ValueError("mindmap_node_id_invalid")
        label = str(raw.get("label") if raw.get("label") is not None else "").strip()
        if not label:
            raise ValueError("mindmap_label_empty")
        if "\n" in label or "\r" in label:
            raise ValueError("mindmap_label_multiline")
        if len(label) > 500:
            raise ValueError("mindmap_label_too_long")
        depth = raw.get("depth")
        if isinstance(depth, bool) or not isinstance(depth, int) or depth < 0:
            raise ValueError("mindmap_depth_invalid")
        if index == 0:
            if depth != 0:
                raise ValueError("mindmap_depth_invalid")
        elif previous_depth is not None and depth > previous_depth + 1:
            raise ValueError("mindmap_depth_invalid")
        if node_id:
            seen.add(node_id)
        previous_depth = depth
        nodes.append({"id": node_id, "label": label, "depth": depth})
    return nodes


def rewrite_mindmap_topology(content: str, nodes: list[dict[str, Any]]) -> str:
    """Rewrite a mindmap body from one semantic topology proposal.

    A proposal that keeps the confirmed id/depth sequence is delegated to
    ``rewrite_mindmap_labels`` so a pure rename stays byte-preserving. Any
    structural change regenerates the whole body in one canonical form that is
    proven to re-parse to the proposed tree: depth 0 becomes an ATX heading and
    every deeper node becomes a list item indented by two spaces per level
    (a depth-0 list item would otherwise re-parse as depth 1).
    """

    text = str(content)
    lines_with_endings = text.splitlines(keepends=True)
    logical_lines = [line.rstrip("\r\n") for line in lines_with_endings]
    parsed = parse_mindmap_lines(logical_lines)
    entries_by_id = {entry.id: entry for entry in parsed.entries}

    for node in nodes:
        node_id = str(node.get("id") or "")
        if node_id and node_id not in entries_by_id:
            raise ValueError("mindmap_node_unknown")

    proposed_ids = [str(node.get("id") or "") for node in nodes]
    proposed_depths = [int(node["depth"]) for node in nodes]
    confirmed_ids = [entry.id for entry in parsed.entries]
    confirmed_depths = [entry.depth for entry in parsed.entries]
    if proposed_ids == confirmed_ids and proposed_depths == confirmed_depths:
        return rewrite_mindmap_labels(text, {str(node["id"]): str(node["label"]) for node in nodes})

    ending = "\r\n" if "\r\n" in text else "\n"
    rebuilt: list[str] = []
    for node in nodes:
        node_id = str(node.get("id") or "")
        depth = int(node["depth"])
        label = str(node["label"])
        entry = entries_by_id.get(node_id) if node_id else None
        if entry is not None and entry.label == label:
            original = logical_lines[entry.line_index][entry.label_start:entry.label_end]
            if original:
                label = original
        if depth == 0:
            rebuilt.append("# " + label)
        else:
            rebuilt.append("  " * (depth - 1) + "- " + label)
    return ending.join(rebuilt)


def rewrite_mindmap_labels(content: str, labels: Mapping[str, str]) -> str:
    """Rewrite only changed semantic labels while preserving source syntax.

    Unchanged labels retain their exact original Markdown formatting. Changed
    labels replace only the semantic label span, so heading/list markers,
    indentation, line endings and the fenced-block shell remain source-owned.
    """

    lines_with_endings = str(content).splitlines(keepends=True)
    logical_lines = [line.rstrip("\r\n") for line in lines_with_endings]
    parsed = parse_mindmap_lines(logical_lines)
    expected = {entry.id for entry in parsed.entries}
    if set(labels) != expected:
        raise ValueError("mindmap_structure_changed")

    lines = list(lines_with_endings)
    for entry in parsed.entries:
        proposed = str(labels[entry.id]).strip()
        if proposed == entry.label:
            continue
        original = lines[entry.line_index]
        logical = original.rstrip("\r\n")
        ending = original[len(logical):]
        logical = logical[:entry.label_start] + proposed + logical[entry.label_end:]
        lines[entry.line_index] = logical + ending
    return "".join(lines)
