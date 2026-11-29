from __future__ import annotations

import re
import html
import string
import unicodedata
from dataclasses import dataclass, replace

from weavien.contracts import DocumentSnapshot, StructureKind, StructuredDocument, StructureNode, TextRange

from .mindmap import parse_mindmap_lines
from .syntax import code_tokens
from .table import MarkdownTableParser


@dataclass(frozen=True, slots=True)
class _Line:
    start: int
    content_end: int
    end: int
    text: str



class MarkdownStructureParser:
    """Small deterministic Markdown structure parser for kernel alpha8.

    It deliberately implements only the structures currently migrated into the
    new kernel. Unsupported Markdown remains ordinary source text. This keeps the
    parser auditable while the protocol and editor boundary stabilize.
    """

    _HEADING = re.compile(r"^( {0,3})(#{1,6})[ \t]+(.*?)[ \t]*$")
    _LIST_ITEM = re.compile(r"^([ \t]*)([-+*]|\d+[.)])[ \t]+(.*)$")
    _BLOCKQUOTE = re.compile(r"^( {0,3})(>)[ \t]?(.*)$")
    _CALLOUT = re.compile(r"^( {0,3})>[ \t]*\[!([A-Za-z][A-Za-z0-9_-]*)\][ \t]*(.*)$")
    _FOOTNOTE_DEFINITION = re.compile(r"^( {0,3})\[\^([^]\n]+)\]:[ \t]*(.*)$")
    _SETEXT = re.compile(r"^( {0,3})(=+|-+)[ \t]*$")
    _LINK_DEFINITION = re.compile(
        r'^( {0,3})\[([^]\n]+)\]:[ \t]*(?:<([^>\n]+)>|(\S+))'
        r'(?:[ \t]+(?:"([^"\n]*)"|\'([^\'\n]*)\'|\(([^)\n]*)\)))?[ \t]*$'
    )
    _THEMATIC_BREAK = re.compile(r"^( {0,3})(?:(?:\*[ \t]*){3,}|(?:-[ \t]*){3,}|(?:_[ \t]*){3,})$")
    _TASK_MARKER = re.compile(r"^\[([ xX])\](?:[ \t]+|$)")
    _FENCE = re.compile(r"^( {0,3})(`{3,}|~{3,})(.*)$")
    _BLOCK_MATH_SINGLE = re.compile(r"^([ \t]*)\$\$((?:(?!\$\$).)+?)\$\$[ \t]*$")
    _BLOCK_MATH_FENCE = re.compile(r"^( {0,3})\$\$[ \t]*$")
    _BLOCK_MATH_BRACKET_SINGLE = re.compile(r"^( {0,3})\\\[(.*?)\\\][ \t]*$")
    _BLOCK_MATH_BRACKET_OPEN = re.compile(r"^( {0,3})\\\[[ \t]*$")
    _BLOCK_MATH_BRACKET_CLOSE = re.compile(r"^( {0,3})\\\][ \t]*$")
    _REFERENCE_LINK = re.compile(r"(?<!!)\[([^]\n]+)\]\[([^]\n]*)\]")
    _AUTOLINK = re.compile(
        r"<((?:https?://|mailto:)[^<>\s]+|[A-Za-z0-9.!#$%&\'*+/=?^_`{|}~-]+@"
        r"[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?)>"
    )
    # GFM extended autolink literals are Inline Units, never Source edits.
    # Candidate URLs are trimmed by _bare_link_span to exclude prose punctuation.
    _BARE_AUTOLINK = re.compile(
        r"(?<![^\s*_~(])(?:https?://|www\.)[^\s<>]+"
        r"|(?<![^\s*_~(])(?:[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
        r"[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?)"
    )
    _FOOTNOTE_REFERENCE = re.compile(r"(?<!\\)\[\^([^]\n]+)\]")
    _IMAGE = re.compile(
        r'!\[([^\]\n]*)\]\(\s*(?:<([^>\n]+)>|([^\s)\n]+))'
        r'(?:\s+(?:"([^"\n]*)"|\'([^\'\n]*)\'|\(([^)\n]*)\)))?\s*\)'
    )

    def __init__(self, table_parser: MarkdownTableParser | None = None) -> None:
        self.table_parser = table_parser or MarkdownTableParser()

    def parse(self, snapshot: DocumentSnapshot) -> StructuredDocument:
        text = snapshot.text
        lines = self._lines(text)
        nodes: list[StructureNode] = []
        references = self._reference_definitions(lines)
        i = 0

        while i < len(lines):
            line = lines[i]
            if not line.text.strip():
                i += 1
                continue

            fence = self._FENCE.match(line.text)
            if fence:
                node, i = self._parse_fence(lines, i, fence)
                nodes.append(node)
                continue

            math = self._parse_block_math(lines, i)
            if math is not None:
                node, i = math
                nodes.append(node)
                continue

            table = self.table_parser.parse(lines, i)
            if table is not None:
                nodes.append(self._node(
                    "table",
                    StructureKind.BLOCK,
                    table.source,
                    attrs={
                        **table.data.to_dict(),
                        "headerRange": table.header_range.to_dict(),
                        "separatorRange": table.separator_range.to_dict(),
                        "rowRanges": [item.to_dict() for item in table.row_ranges],
                        # Range-free cell-local semantics. Cells have already
                        # been split/decoded by Table Unit; they are not Source
                        # offsets and must never enter the document walk.
                        "headerInlines": [self.inline_content(value, references) for value in table.data.headers],
                        "rowInlines": [[self.inline_content(value, references) for value in row] for row in table.data.rows],
                    },
                ))
                i = table.next_index
                continue

            footnote_definition = self._FOOTNOTE_DEFINITION.match(line.text)
            if footnote_definition:
                nodes.append(self._footnote_definition(line, footnote_definition, references))
                i += 1
                continue

            callout = self._CALLOUT.match(line.text)
            if callout:
                node, i = self._parse_callout(lines, i, callout, references)
                nodes.append(node)
                continue

            definition = self._LINK_DEFINITION.match(line.text)
            if definition:
                nodes.append(self._link_definition(line, definition))
                i += 1
                continue

            if self._THEMATIC_BREAK.match(line.text):
                nodes.append(self._node(
                    "thematic_break",
                    StructureKind.BLOCK,
                    TextRange(line.start, line.content_end),
                ))
                i += 1
                continue

            blockquote = self._BLOCKQUOTE.match(line.text)
            if blockquote:
                # A quoted display formula is a single semantic math Unit,
                # not one inline-only quote per source line. Preserve its
                # ORIGINAL source range, including every quote marker.
                quoted_math = self._parse_quoted_block_math(lines, i)
                if quoted_math is not None:
                    node, i = quoted_math
                    nodes.append(node)
                    continue
                nodes.append(self._blockquote(line, blockquote, references))
                i += 1
                continue

            heading = self._HEADING.match(line.text)
            if heading:
                nodes.append(self._heading(line, heading, references))
                i += 1
                continue

            list_item = self._LIST_ITEM.match(line.text)
            if list_item:
                nodes.append(self._list_item(line, list_item, references))
                i += 1
                continue

            if i + 1 < len(lines):
                setext = self._SETEXT.match(lines[i + 1].text)
                if setext:
                    nodes.append(self._setext_heading(line, lines[i + 1], setext, references))
                    i += 2
                    continue

            start_index = i
            i += 1
            while i < len(lines):
                candidate = lines[i]
                if not candidate.text.strip():
                    break
                if (
                    self._FENCE.match(candidate.text)
                    or self._parse_block_math(lines, i) is not None
                    or self.table_parser.parse(lines, i) is not None
                    or self._FOOTNOTE_DEFINITION.match(candidate.text)
                    or self._CALLOUT.match(candidate.text)
                    or self._LINK_DEFINITION.match(candidate.text)
                    or self._THEMATIC_BREAK.match(candidate.text)
                    or self._BLOCKQUOTE.match(candidate.text)
                    or self._HEADING.match(candidate.text)
                    or self._LIST_ITEM.match(candidate.text)
                    or (i + 1 < len(lines) and self._SETEXT.match(lines[i + 1].text))
                ):
                    break
                i += 1
            nodes.append(self._paragraph(lines[start_index:i], references))

        return StructuredDocument(
            document_id=snapshot.document_id,
            revision=snapshot.revision,
            source_length=len(text),
            nodes=tuple(self._number_ordered_list_items(nodes, text)),
        )

    @staticmethod
    def _number_ordered_list_items(nodes: list[StructureNode], source: str) -> list[StructureNode]:
        """Derive continuous GFM ordered labels; never modify Source markers.

        A list's first marker supplies its starting number and delimiter. Later
        markers are ignored *for display only*. Descendant lists have their own
        counters, and unrelated blocks/new marker kinds split list runs.
        """
        numbered: list[StructureNode] = []
        levels: list[tuple[int, str, int | None]] = []
        previous_end = 0
        for node in nodes:
            if node.type != "list_item":
                levels.clear()
                numbered.append(node)
                previous_end = node.source.end
                continue
            if source[previous_end:node.source.start].strip():
                levels.clear()
            indent = int(node.attrs.get("indentColumns") or 0)
            marker = str(node.attrs.get("marker") or "")
            ordered = marker[:-1].isdigit() and marker[-1:] in (".", ")")
            kind = marker[-1] if ordered else marker
            while levels and levels[-1][0] > indent:
                levels.pop()
            if levels and levels[-1][0] == indent and levels[-1][1] != kind:
                levels.pop()
            if not levels or levels[-1][0] < indent:
                levels.append((indent, kind, int(marker[:-1]) if ordered else None))
            if ordered:
                value = levels[-1][2]
                assert value is not None
                numbered.append(replace(node, attrs={**node.attrs, "displayMarker": f"{value}{kind}"}))
                levels[-1] = (indent, kind, value + 1)
            else:
                numbered.append(node)
            previous_end = node.source.end
        return numbered

    @staticmethod
    def _lines(text: str) -> list[_Line]:
        if not text:
            return []
        out: list[_Line] = []
        offset = 0
        for raw in text.splitlines(keepends=True):
            stripped = raw.rstrip("\r\n")
            content_end = offset + len(stripped)
            end = offset + len(raw)
            out.append(_Line(offset, content_end, end, stripped))
            offset = end
        if offset < len(text):
            raw = text[offset:]
            out.append(_Line(offset, len(text), len(text), raw))
        return out

    def _parse_fence(self, lines: list[_Line], index: int, match: re.Match[str]) -> tuple[StructureNode, int]:
        opening = lines[index]
        fence = match.group(2)
        fence_char = fence[0]
        fence_len = len(fence)
        info = match.group(3).strip()
        end_index = index
        j = index + 1
        close_re = re.compile(rf"^ {{0,3}}{re.escape(fence_char)}{{{fence_len},}}[ \t]*$")
        while j < len(lines):
            end_index = j
            if close_re.match(lines[j].text):
                j += 1
                break
            j += 1
        else:
            end_index = len(lines) - 1
            j = len(lines)

        end_line = lines[end_index]
        closed = close_re.match(end_line.text) is not None
        source = TextRange(opening.start, end_line.content_end)
        language = info.split(None, 1)[0] if info else ""

        if language.lower() == "mermaid":
            body_start = index + 1
            body_end = end_index if closed else end_index + 1
            if body_start < body_end:
                content_range = TextRange(lines[body_start].start, lines[body_end - 1].content_end)
                code = "\n".join(item.text for item in lines[body_start:body_end])
            else:
                content_range = TextRange(opening.content_end, opening.content_end)
                code = ""
            attrs = {
                "language": language,
                "info": info,
                "fence": fence,
                "openingRange": TextRange(opening.start, opening.content_end).to_dict(),
                "contentRange": content_range.to_dict(),
                "closed": closed,
                "code": code,
            }
            kinds, tokens = code_tokens(code, language)
            if tokens:
                attrs["codeTokenKinds"] = kinds
                attrs["codeTokens"] = tokens
            if closed:
                attrs["closingRange"] = TextRange(end_line.start, end_line.content_end).to_dict()
            return self._node(
                "mermaid",
                StructureKind.BLOCK,
                source,
                attrs=attrs,
            ), j

        if language.lower() == "mindmap":
            body_start = index + 1
            body_end = end_index if close_re.match(end_line.text) else end_index + 1
            body_lines = [item.text for item in lines[body_start:body_end]]
            parsed = parse_mindmap_lines(body_lines)
            if body_start < body_end:
                content_range = TextRange(lines[body_start].start, lines[body_end - 1].content_end)
            else:
                content_range = TextRange(opening.content_end, opening.content_end)
            return self._node(
                "mindmap",
                StructureKind.BLOCK,
                source,
                attrs={
                    "language": language,
                    "info": info,
                    "fence": fence,
                    "contentRange": content_range.to_dict(),
                    **parsed.to_dict(),
                },
            ), j

        body_start = index + 1
        body_end = end_index if closed else end_index + 1
        if body_start < body_end:
            content_range = TextRange(lines[body_start].start, lines[body_end - 1].content_end)
        else:
            content_range = TextRange(opening.content_end, opening.content_end)
        attrs = {
            "language": language,
            "info": info,
            "fence": fence,
            "openingRange": TextRange(opening.start, opening.content_end).to_dict(),
            "contentRange": content_range.to_dict(),
            "closed": closed,
        }
        if closed:
            attrs["closingRange"] = TextRange(end_line.start, end_line.content_end).to_dict()
        # Live syntax colouring: the tokenizer is Markdown-extension syntax, so
        # the spans are computed here and travel as a small kind table plus
        # compact (offset, length, kind-index) triples relative to the fence
        # content. The renderer only maps them onto document offsets; the editor
        # backend stays syntax-agnostic.
        kinds, tokens = code_tokens(self._fence_body_code(lines[body_start:body_end]), language)
        if tokens:
            attrs["codeTokenKinds"] = kinds
            attrs["codeTokens"] = tokens
        return self._node(
            "code_block",
            StructureKind.BLOCK,
            source,
            attrs=attrs,
        ), j

    @staticmethod
    def _fence_body_code(body: list[_Line]) -> str:
        """Fence body text whose offsets line up with the content source range.

        Only separator *lengths* matter for token offsets, so a two-character gap
        is reconstructed as CRLF and a one-character gap as LF. That keeps the
        spans valid for LF, CRLF and mixed documents without reading the raw text
        again.
        """

        if not body:
            return ""
        parts: list[str] = []
        for position, item in enumerate(body):
            if position:
                gap = item.start - body[position - 1].content_end
                parts.append("\r\n" if gap >= 2 else "\n")
            parts.append(item.text)
        return "".join(parts)

    def _parse_block_math(self, lines: list[_Line], index: int) -> tuple[StructureNode, int] | None:
        line = lines[index]

        # Support the standard LaTeX display delimiters \[ ... \] in
        # addition to Markdown's common $$ ... $$ form. Delimiters remain in
        # Source; only the inner TeX is projected to the math renderer.
        bracket_single = self._BLOCK_MATH_BRACKET_SINGLE.match(line.text)
        if bracket_single:
            content_start = line.start + bracket_single.start(2)
            content_end = line.start + bracket_single.end(2)
            return (
                self._node(
                    "math_block",
                    StructureKind.BLOCK,
                    TextRange(line.start, line.content_end),
                    attrs={
                        "tex": bracket_single.group(2),
                        "contentRange": TextRange(content_start, content_end).to_dict(),
                    },
                ),
                index + 1,
            )

        if self._BLOCK_MATH_BRACKET_OPEN.match(line.text):
            close_index = index + 1
            while close_index < len(lines):
                if self._BLOCK_MATH_BRACKET_CLOSE.match(lines[close_index].text):
                    break
                close_index += 1
            if close_index < len(lines):
                opening = line
                closing = lines[close_index]
                if close_index == index + 1:
                    tex = ""
                    content_range = TextRange(opening.content_end, opening.content_end)
                else:
                    content_start = lines[index + 1].start
                    content_end = lines[close_index - 1].content_end
                    tex = "\n".join(item.text for item in lines[index + 1:close_index])
                    content_range = TextRange(content_start, content_end)
                return (
                    self._node(
                        "math_block",
                        StructureKind.BLOCK,
                        TextRange(opening.start, closing.content_end),
                        attrs={"tex": tex, "contentRange": content_range.to_dict()},
                    ),
                    close_index + 1,
                )

        single = self._BLOCK_MATH_SINGLE.match(line.text)
        if single:
            content_start = line.start + single.start(2)
            content_end = line.start + single.end(2)
            return (
                self._node(
                    "math_block",
                    StructureKind.BLOCK,
                    TextRange(line.start, line.content_end),
                    attrs={
                        "tex": single.group(2),
                        "contentRange": TextRange(content_start, content_end).to_dict(),
                    },
                ),
                index + 1,
            )

        if not self._BLOCK_MATH_FENCE.match(line.text):
            return None

        close_index = index + 1
        while close_index < len(lines):
            if self._BLOCK_MATH_FENCE.match(lines[close_index].text):
                break
            close_index += 1
        if close_index >= len(lines):
            return None

        opening = line
        closing = lines[close_index]
        if close_index == index + 1:
            tex = ""
            content_range = TextRange(opening.content_end, opening.content_end)
        else:
            content_start = lines[index + 1].start
            content_end = lines[close_index - 1].content_end
            tex = "".join(
                item.text + ("\n" if offset < close_index - 1 else "")
                for offset, item in enumerate(lines[index + 1:close_index], start=index + 1)
            )
            content_range = TextRange(content_start, content_end)

        return (
            self._node(
                "math_block",
                StructureKind.BLOCK,
                TextRange(opening.start, closing.content_end),
                attrs={"tex": tex, "contentRange": content_range.to_dict()},
            ),
            close_index + 1,
        )

    def _parse_quoted_block_math(self, lines: list[_Line], index: int) -> tuple[StructureNode, int] | None:
        """Parse display math inside a consecutive quote without rewriting Source.

        Quote prefixes on successive lines are not a contiguous TeX range;
        consequently only the enclosing source range is exposed for multiline
        quoted math. The decoded TeX is presentation data, not Source edits.
        """
        first = self._BLOCKQUOTE.match(lines[index].text)
        if first is None:
            return None
        inner = first.group(3).lstrip(" \t")
        single = self._BLOCK_MATH_SINGLE.match(inner) or self._BLOCK_MATH_BRACKET_SINGLE.match(inner)
        if single:
            return self._node(
                "math_block", StructureKind.BLOCK,
                TextRange(lines[index].start, lines[index].content_end),
                attrs={"tex": single.group(2), "quoted": True},
            ), index + 1

        if self._BLOCK_MATH_FENCE.match(inner):
            closing = self._BLOCK_MATH_FENCE
        elif self._BLOCK_MATH_BRACKET_OPEN.match(inner):
            closing = self._BLOCK_MATH_BRACKET_CLOSE
        else:
            return None

        parts: list[str] = []
        j = index + 1
        while j < len(lines):
            match = self._BLOCKQUOTE.match(lines[j].text)
            if match is None:
                return None  # Never consume an incomplete quote math block.
            content = match.group(3)
            if closing.match(content.lstrip(" \t")):
                return self._node(
                    "math_block", StructureKind.BLOCK,
                    TextRange(lines[index].start, lines[j].content_end),
                    attrs={"tex": "\n".join(parts), "quoted": True},
                ), j + 1
            parts.append(content)
            j += 1
        return None

    @staticmethod
    def _normalize_reference(label: str) -> str:
        return " ".join(label.strip().split()).casefold()

    def _reference_definitions(self, lines: list[_Line]) -> dict[str, dict]:
        out: dict[str, dict] = {}
        for line in lines:
            match = self._LINK_DEFINITION.match(line.text)
            if not match or match.group(2).startswith("^"):
                continue
            destination_group = 3 if match.group(3) is not None else 4
            href = match.group(destination_group) or ""
            title = next((value for value in match.groups()[4:] if value is not None), "")
            key = self._normalize_reference(match.group(2))
            if key and key not in out:
                out[key] = {"href": href, "title": title}
        return out

    def _footnote_definition(
        self, line: _Line, match: re.Match[str], references: dict[str, dict]
    ) -> StructureNode:
        label = match.group(2)
        content = match.group(3)
        content_start = line.start + match.start(3)
        return self._node(
            "footnote_definition",
            StructureKind.BLOCK,
            TextRange(line.start, line.content_end),
            attrs={
                "label": label,
                "labelRange": TextRange(line.start + match.start(2), line.start + match.end(2)).to_dict(),
                "contentRange": TextRange(content_start, line.start + match.end(3)).to_dict(),
            },
            children=self._inline_nodes(content, content_start, references),
        )

    def _parse_callout(
        self, lines: list[_Line], index: int, match: re.Match[str], references: dict[str, dict]
    ) -> tuple[StructureNode, int]:
        first = lines[index]
        variant = match.group(2).upper()
        title = match.group(3).strip()
        j = index + 1
        body_parts: list[str] = []
        body_ranges: list[TextRange] = []
        body_prefix_ranges: list[TextRange] = []
        while j < len(lines):
            quote = self._BLOCKQUOTE.match(lines[j].text)
            if quote is None:
                break
            part = quote.group(3)
            content_start = lines[j].start + quote.start(3)
            body_parts.append(part)
            body_ranges.append(TextRange(content_start, lines[j].start + quote.end(3)))
            body_prefix_ranges.append(TextRange(lines[j].start, content_start))
            j += 1
        last = lines[j - 1] if j > index + 1 else first
        attrs = {
            "variant": variant,
            "title": title,
            "markerRange": TextRange(first.start + match.start(2) - 2, first.start + match.end(2) + 1).to_dict(),
            "headerPrefixRange": TextRange(first.start, first.start + match.start(3)).to_dict(),
            "body": "\n".join(body_parts),
            "bodyRanges": [item.to_dict() for item in body_ranges],
            "bodyPrefixRanges": [item.to_dict() for item in body_prefix_ranges],
        }
        children: list[StructureNode] = []
        if title:
            title_start = first.start + match.start(3)
            children.extend(self._inline_nodes(match.group(3), title_start, references))
        for part, body_range in zip(body_parts, body_ranges):
            children.extend(self._inline_nodes(part, body_range.start, references))
        return self._node(
            "callout",
            StructureKind.BLOCK,
            TextRange(first.start, last.content_end),
            attrs=attrs,
            children=tuple(children),
        ), j

    def _link_definition(self, line: _Line, match: re.Match[str]) -> StructureNode:
        destination_group = 3 if match.group(3) is not None else 4
        attrs = {
            "label": match.group(2),
            "href": match.group(destination_group) or "",
            "labelRange": TextRange(line.start + match.start(2), line.start + match.end(2)).to_dict(),
            "destinationRange": TextRange(
                line.start + match.start(destination_group),
                line.start + match.end(destination_group),
            ).to_dict(),
        }
        title = next((value for value in match.groups()[4:] if value is not None), "")
        if title:
            attrs["title"] = title
        return self._node(
            "link_definition", StructureKind.BLOCK, TextRange(line.start, line.content_end), attrs=attrs
        )

    def _setext_heading(
        self, content: _Line, marker: _Line, match: re.Match[str], references: dict[str, dict]
    ) -> StructureNode:
        marker_text = match.group(2)
        level = 1 if marker_text.startswith("=") else 2
        content_start = content.start
        content_end = content.content_end
        marker_start = marker.start + match.start(2)
        return self._node(
            "heading",
            StructureKind.BLOCK,
            TextRange(content.start, marker.content_end),
            attrs={
                "level": level,
                "style": "setext",
                "markerRange": TextRange(marker_start, marker_start + len(marker_text)).to_dict(),
                "contentRange": TextRange(content_start, content_end).to_dict(),
            },
            children=self._inline_nodes(content.text, content.start, references),
        )

    def _heading(self, line: _Line, match: re.Match[str], references: dict[str, dict]) -> StructureNode:
        level = len(match.group(2))
        marker_start = line.start + len(match.group(1))
        content_start = line.start + match.start(3)
        source = TextRange(line.start, line.content_end)
        children = self._inline_nodes(line.text[match.start(3):match.end(3)], content_start, references)
        return self._node(
            "heading",
            StructureKind.BLOCK,
            source,
            attrs={
                "level": level,
                "markerRange": TextRange(marker_start, marker_start + level).to_dict(),
                "contentRange": TextRange(content_start, line.start + match.end(3)).to_dict(),
            },
            children=children,
        )

    def _blockquote(self, line: _Line, match: re.Match[str], references: dict[str, dict]) -> StructureNode:
        marker_start = line.start + match.start(2)
        content_start = line.start + match.start(3)
        content_end = line.start + match.end(3)
        return self._node(
            "blockquote",
            StructureKind.BLOCK,
            TextRange(line.start, line.content_end),
            attrs={
                "markerRange": TextRange(marker_start, marker_start + 1).to_dict(),
                "contentRange": TextRange(content_start, content_end).to_dict(),
            },
            children=self._inline_nodes(match.group(3), content_start, references),
        )

    def _list_item(self, line: _Line, match: re.Match[str], references: dict[str, dict]) -> StructureNode:
        marker_start = line.start + match.start(2)
        marker_end = line.start + match.end(2)
        content_start = line.start + match.start(3)
        content = match.group(3)

        task = self._TASK_MARKER.match(content)
        task_child: tuple[StructureNode, ...] = ()
        inline_text = content
        inline_base = content_start
        indent_text = match.group(1)
        indent_columns = 0
        for ch in indent_text:
            indent_columns = ((indent_columns // 4) + 1) * 4 if ch == "\t" else indent_columns + 1

        attrs = {
            "marker": match.group(2),
            "indent": indent_text,
            "indentColumns": indent_columns,
            "markerRange": TextRange(marker_start, marker_end).to_dict(),
            "contentRange": TextRange(content_start, line.start + match.end(3)).to_dict(),
        }

        if task:
            task_range = TextRange(content_start, content_start + 3)
            checked = task.group(1).lower() == "x"
            task_child = (self._node(
                "task_checkbox",
                StructureKind.UNIT,
                task_range,
                attrs={"checked": checked},
            ),)
            attrs["task"] = True
            attrs["checked"] = checked
            inline_text = content[task.end():]
            inline_base = content_start + task.end()

        children = task_child + self._inline_nodes(inline_text, inline_base, references)
        return self._node(
            "list_item",
            StructureKind.BLOCK,
            TextRange(line.start, line.content_end),
            attrs=attrs,
            children=children,
        )

    def _paragraph(self, lines: list[_Line], references: dict[str, dict]) -> StructureNode:
        first, last = lines[0], lines[-1]
        source = TextRange(first.start, last.content_end)
        # Preserve the original line-separator *width* in derived inline text.
        # Otherwise CRLF Source offsets shift on every paragraph continuation,
        # even though Source itself was correctly left unchanged.
        raw = "".join(
            line.text + (("\r\n" if line.end - line.content_end == 2 else "\n")
                         if index < len(lines) - 1 else "")
            for index, line in enumerate(lines)
        )
        children = self._inline_nodes(raw, first.start, references)
        return self._node("paragraph", StructureKind.BLOCK, source, children=children)

    def _inline_nodes(self, text: str, base: int, references: dict[str, dict] | None = None) -> tuple[StructureNode, ...]:
        return self.parse_inline(text, base, references)

    def parse_inline(self, text: str, base: int = 0, references: dict[str, dict] | None = None) -> tuple[StructureNode, ...]:
        """Shared Markdown Inline Unit parser; base is in the caller's text space.

        Document callers supply a Source offset. Cell callers use a local base
        only while deriving range-free inline_content, never document anchors.
        """
        references = references or {}
        candidates: list[tuple[int, int, int, str, dict]] = []
        for start, end, marker in self._code_spans(text):
            candidates.append((start, end, 0, "code_inline", {"marker": marker}))
        for match in self._IMAGE.finditer(text):
            destination_group = 2 if match.group(2) is not None else 3
            destination = match.group(destination_group) or ""
            title = next((value for value in match.groups()[3:] if value is not None), "")
            attrs = {
                "alt": match.group(1),
                "src": destination,
                "altRange": TextRange(base + match.start(1), base + match.end(1)).to_dict(),
                "destinationRange": TextRange(
                    base + match.start(destination_group),
                    base + match.end(destination_group),
                ).to_dict(),
            }
            if title:
                attrs["title"] = title
            candidates.append((match.start(), match.end(), 1, "image", attrs))
        for start, end, attrs in self._link_spans(text, base):
            candidates.append((start, end, 2, "link", attrs))
        for match in self._REFERENCE_LINK.finditer(text):
            reference_label = match.group(2) or match.group(1)
            reference = references.get(self._normalize_reference(reference_label))
            if reference is None:
                continue
            attrs = {
                "label": match.group(1),
                "reference": reference_label,
                "href": reference["href"],
                "labelRange": TextRange(base + match.start(1), base + match.end(1)).to_dict(),
            }
            if reference.get("title"):
                attrs["title"] = reference["title"]
            candidates.append((match.start(), match.end(), 2, "link", attrs))
        for match in self._AUTOLINK.finditer(text):
            raw = match.group(1)
            href = raw if ":" in raw.split("@", 1)[0] else f"mailto:{raw}"
            label = raw[7:] if raw.lower().startswith("mailto:") else raw
            candidates.append((
                match.start(), match.end(), 3, "autolink",
                {
                    "label": label,
                    "href": href,
                    "labelRange": TextRange(base + match.start(1), base + match.end(1)).to_dict(),
                },
            ))
        # Match GFM www./scheme/email literals outside explicitly marked
        # links/code. Candidate priority is lower than ordinary link syntax.
        for match in self._BARE_AUTOLINK.finditer(text):
            start, end = match.span()
            # Link-looking destinations retain their existing literal behavior
            # when the opening bracket is escaped. Never invent another link
            # inside a literal Markdown destination.
            if re.search(r"\\?\[[^]\n]*\]\($", text[:start]):
                continue
            span = self._bare_link_span(text, start, end)
            if span is None:
                continue
            end, href = span
            candidates.append((start, end, 3, "autolink", {
                "label": text[start:end],
                "href": href,
                "labelRange": TextRange(base + start, base + end).to_dict(),
            }))
        for match in self._FOOTNOTE_REFERENCE.finditer(text):
            candidates.append((
                match.start(), match.end(), 4, "footnote_reference",
                {
                    "label": match.group(1),
                    "labelRange": TextRange(base + match.start(1), base + match.end(1)).to_dict(),
                },
            ))
        for start, end, tex, delimiter_width in self._inline_math_spans(text):
            candidates.append((
                start,
                end,
                5,
                "math_inline",
                {
                    "tex": tex,
                    "contentRange": TextRange(base + start + delimiter_width, base + end - delimiter_width).to_dict(),
                },
            ))
        protected = [(value[0], value[1]) for value in candidates]
        for start, end, node_type, marker in self._emphasis_spans(text, protected):
            candidates.append((start, end, 6, node_type, {"marker": marker}))

        selected: list[tuple[int, int, int, str, dict[str, str]]] = []
        occupied: list[tuple[int, int]] = []
        for candidate in sorted(candidates, key=lambda value: (value[0], value[2], -(value[1] - value[0]))):
            start, end = candidate[0], candidate[1]
            if self._is_escaped(text, start):
                continue
            if any(start < used_end and end > used_start for used_start, used_end in occupied):
                continue
            selected.append(candidate)
            occupied.append((start, end))

        nodes = []
        for start, end, _priority, node_type, attrs in sorted(selected, key=lambda value: (value[0], -value[1])):
            children = ()
            if node_type in ("strong", "emphasis", "strikethrough"):
                width = len(attrs["marker"])
                children = self.parse_inline(text[start + width:end - width], base + start + width, references)
            elif node_type == "link":
                label = attrs["labelRange"]
                children = tuple(node for node in self.parse_inline(
                    text[label["from"] - base:label["to"] - base], label["from"], references
                ) if node.type not in ("link", "autolink"))
            nodes.append(self._node(
                node_type,
                StructureKind.UNIT,
                TextRange(base + start, base + end),
                attrs=attrs,
                children=children,
            ))
        return tuple(nodes)

    @staticmethod
    def _bare_link_span(text: str, start: int, end: int) -> tuple[int, str] | None:
        """Trim punctuation and unbalanced closers per GFM autolink literals.

        This is a display-only span; the original Source is never normalized.
        """
        original = text[start:end]
        value = original
        while value and value[-1] in ".,!?;:*_~":
            value = value[:-1]
        for closer, opener in ((")", "("), ("]", "["), ("}", "{")):
            while value.endswith(closer) and value.count(closer) > value.count(opener):
                value = value[:-1]
        if not value:
            return None
        if value.startswith(('https://', 'http://', 'www.')):
            # Reject a naked scheme, and domain-looking runs without a hostname.
            hostname = value.split('://', 1)[-1] if '://' in value else value
            hostname = hostname.split('/', 1)[0].split('?', 1)[0].split('#', 1)[0]
            if '.' not in hostname or hostname.startswith('.') or hostname.endswith('.'):
                return None
            href = 'http://' + value if value.startswith('www.') else value
        else:
            name, sep, host = value.rpartition('@')
            if not sep or not name or '.' not in host or host.endswith('.'):
                return None
            href = 'mailto:' + value
        return start + len(value), href

    @classmethod
    def _link_spans(cls, text: str, base: int):
        """Inline links with balanced labels/destinations; labels remain Units."""
        code = [(a, b) for a, b, _marker in cls._code_spans(text)]
        for opening in re.finditer(r"(?<!!)\[", text):
            start = opening.start()
            if cls._is_escaped(text, start) or any(a <= start < b for a, b in code):
                continue
            depth, close = 1, start + 1
            while close < len(text) and depth:
                opaque = next((b for a, b in code if a <= close < b), None)
                if opaque is not None:
                    close = opaque
                    continue
                if not cls._is_escaped(text, close):
                    if text[close] == '[':
                        depth += 1
                    elif text[close] == ']':
                        depth -= 1
                if depth:
                    close += 1
            if depth or text[close:close+2] != '](':
                continue
            label = text[start+1:close]
            # Active links cannot nest. An image in a label remains supported
            # by its own Inline Unit; ordinary brackets are just label text.
            if any(True for _ in cls._link_spans(label, 0)):
                continue
            pos = close + 2
            while pos < len(text) and text[pos].isspace():
                pos += 1
            destination_start = pos
            if text[pos:pos+1] == '<':
                destination_start = pos + 1
                pos += 1
                while pos < len(text) and (text[pos] != '>' or cls._is_escaped(text, pos)) and text[pos] != '\n':
                    pos += 1
                if pos >= len(text) or text[pos] != '>':
                    continue
                destination_end = pos
                pos += 1
            else:
                balance = 0
                while pos < len(text):
                    char = text[pos]
                    if char == '\\' and pos + 1 < len(text):
                        pos += 2
                        continue
                    if char.isspace() or (char == ')' and balance == 0):
                        break
                    if char == '(':
                        balance += 1
                    elif char == ')':
                        balance -= 1
                    pos += 1
                if balance:
                    continue
                destination_end = pos
            before_space = pos
            while pos < len(text) and text[pos].isspace():
                pos += 1
            title = ''
            if pos > before_space and text[pos:pos+1] in ('"', "'", '('):
                delimiter = ')' if text[pos] == '(' else text[pos]
                title_start = pos + 1
                pos += 1
                while pos < len(text) and (text[pos] != delimiter or cls._is_escaped(text, pos)):
                    pos += 1
                if pos >= len(text):
                    continue
                title = text[title_start:pos]
                pos += 1
                while pos < len(text) and text[pos].isspace():
                    pos += 1
            if text[pos:pos+1] != ')':
                continue
            attrs = {'label': label, 'href': text[destination_start:destination_end],
                     'labelRange': TextRange(base+start+1, base+close).to_dict(),
                     'destinationRange': TextRange(base+destination_start, base+destination_end).to_dict()}
            if title:
                attrs['title'] = title
            yield start, pos + 1, attrs

    @classmethod
    def _code_spans(cls, text: str):
        runs = list(re.finditer(r"`+", text))
        index = 0
        while index < len(runs):
            opener = runs[index]
            if not cls._is_escaped(text, opener.start()):
                for close_index in range(index + 1, len(runs)):
                    closer = runs[close_index]
                    if len(closer.group()) == len(opener.group()):
                        yield opener.start(), closer.end(), opener.group()
                        index = close_index
                        break
            index += 1

    @classmethod
    def _emphasis_spans(cls, text: str, protected: list[tuple[int, int]]):
        """Pair flanking delimiters, preserving nested Units and opaque atoms.

        The CommonMark rule of three disambiguates runs that can both open and
        close. Pair from the inside out; never allow crossing delimiter pairs.
        """
        def punctuation(char):
            return bool(char) and (char in string.punctuation or unicodedata.category(char).startswith('P'))

        delimiters = []
        for match in re.finditer(r"\*+|_+|~+", text):
            start, end = match.span()
            if cls._is_escaped(text, start):
                start += 1  # Only the first character in the run is escaped.
            if start == end or any(a <= start < b for a, b in protected):
                continue
            marker = match.group()[0]
            # GFM permits one- and two-tilde strikethrough delimiters.
            if marker == '~' and end - start not in (1, 2):
                continue
            before = text[start - 1] if start else '\n'
            after = text[end] if end < len(text) else '\n'
            left = not after.isspace() and (not punctuation(after) or before.isspace() or punctuation(before))
            right = not before.isspace() and (not punctuation(before) or after.isspace() or punctuation(after))
            can_open = left and (marker != '_' or not right or punctuation(before))
            can_close = right and (marker != '_' or not left or punctuation(after))
            delimiters.append({'start': start, 'end': end, 'length': end-start, 'marker': marker,
                               'open': can_open, 'close': can_close, 'active': True})
        spans = []
        for index, closer in enumerate(delimiters):
            while closer['active'] and closer['close'] and closer['end'] > closer['start']:
                opener_index = None
                for candidate_index in range(index-1, -1, -1):
                    opener = delimiters[candidate_index]
                    if not opener['active'] or not opener['open'] or opener['marker'] != closer['marker'] or opener['end'] <= opener['start']:
                        continue
                    if closer['marker'] != '~' and (opener['close'] or closer['open']) and (
                        (opener['length'] + closer['length']) % 3 == 0
                        and (opener['length'] % 3 != 0 or closer['length'] % 3 != 0)
                    ):
                        continue
                    opener_index = candidate_index
                    break
                if opener_index is None:
                    break
                opener = delimiters[opener_index]
                opening_length = opener['end'] - opener['start']
                closing_length = closer['end'] - closer['start']
                if closer['marker'] == '~' and opening_length != closing_length:
                    # GFM tilde runs must use corresponding delimiter widths.
                    break
                width = 2 if min(opening_length, closing_length) >= 2 else 1
                start, end = opener['end']-width, closer['start']+width
                kind = 'strikethrough' if closer['marker'] == '~' else 'strong' if width == 2 else 'emphasis'
                spans.append((start, end, kind, closer['marker']*width))
                opener['end'] -= width
                closer['start'] += width
                for between in delimiters[opener_index+1:index]:
                    between['active'] = False
        return spans

    def inline_content(self, text: str, references: dict[str, dict] | None = None) -> list[dict]:
        """Range-free semantic display tree derived from the public Inline Units.

        HTML is ordinary text, not a renderer instruction. Only supported
        phrasing types are projected; unsupported syntax stays literal.
        """
        def plain(value):
            return html.unescape(re.sub(r"\\([!\"#$%&'()*+,\-./:;<=>?@\[\]\\^_`{|}~])", r"\1", value))

        def project(nodes, start, end):
            out = []
            cursor = start
            for node in nodes:
                if node.type not in ('strong', 'emphasis', 'strikethrough', 'code_inline', 'link', 'autolink', 'math_inline'):
                    continue
                if cursor < node.source.start:
                    out.append({'type': 'text', 'text': plain(text[cursor:node.source.start])})
                a, b = node.source.start, node.source.end
                if node.type == 'math_inline':
                    out.append({'type': 'math_inline', 'tex': node.attrs['tex'], 'text': text[a:b]})
                elif node.type == 'code_inline':
                    width = len(node.attrs['marker'])
                    content = text[a+width:b-width].replace('\r\n', ' ').replace('\n', ' ').replace('\r', ' ')
                    if content.startswith(' ') and content.endswith(' ') and content.strip(' '):
                        content = content[1:-1]
                    out.append({'type': 'code_inline', 'text': content})
                else:
                    item = {'type': node.type}
                    if node.type in ('link', 'autolink'):
                        label = node.attrs['labelRange']
                        a, b = label['from'], label['to']
                        item['href'] = plain(node.attrs['href'])
                    else:
                        width = len(node.attrs['marker'])
                        a, b = a+width, b-width
                    item['children'] = project(node.children, a, b)
                    out.append(item)
                cursor = node.source.end
            if cursor < end:
                out.append({'type': 'text', 'text': plain(text[cursor:end])})
            return out

        return project(self.parse_inline(text, references=references), 0, len(text))

    @staticmethod
    def _is_escaped(text: str, index: int) -> bool:
        backslashes = 0
        cursor = index - 1
        while cursor >= 0 and text[cursor] == "\\":
            backslashes += 1
            cursor -= 1
        return bool(backslashes % 2)

    @classmethod
    def _inline_math_spans(cls, text: str) -> tuple[tuple[int, int, str, int], ...]:
        """Return deterministic single-dollar and LaTeX parenthesis math spans.

        Double-dollar spans are reserved for block math and therefore skipped.
        Adjacent single-dollar expressions such as ``$a$$b$`` are parsed from
        left to right as two independent units.
        """

        out: list[tuple[int, int, str, int]] = []
        i = 0
        size = len(text)
        while i < size:
            # LaTeX \( ... \) is an inline math delimiter, not a source edit.
            # An escaped opening slash (\\\() remains literal text.
            if text.startswith(r"\(", i) and not cls._is_escaped(text, i):
                close = i + 2
                while close < size - 1 and text[close] != "\n":
                    if text.startswith(r"\)", close) and not cls._is_escaped(text, close):
                        tex = text[i + 2:close]
                        if tex.strip():
                            out.append((i, close + 2, tex, 2))
                            i = close + 2
                        else:
                            i = close + 2
                        break
                    close += 1
                else:
                    i += 2
                continue
            if text[i] != "$" or cls._is_escaped(text, i):
                i += 1
                continue

            if text.startswith("$$", i):
                close = i + 2
                found = -1
                while close < size - 1:
                    if text.startswith("$$", close) and not cls._is_escaped(text, close):
                        found = close
                        break
                    if text[close] == "\n":
                        break
                    close += 1
                if found >= 0:
                    i = found + 2
                    continue
                i += 2
                continue

            if i + 1 >= size or text[i + 1].isspace() or text[i + 1] == "\n":
                i += 1
                continue

            close = i + 1
            while close < size:
                char = text[close]
                if char == "\n":
                    break
                if char == "$" and not cls._is_escaped(text, close):
                    tex = text[i + 1:close]
                    if tex and not tex[-1].isspace():
                        out.append((i, close + 1, tex, 1))
                        i = close + 1
                    else:
                        i += 1
                    break
                close += 1
            else:
                i += 1
                continue

            if close >= size or (close < size and text[close] == "\n"):
                if i <= close:
                    i = close + 1

        return tuple(out)

    @staticmethod
    def _node(
        node_type: str,
        kind: StructureKind,
        source: TextRange,
        *,
        attrs: dict | None = None,
        children: tuple[StructureNode, ...] = (),
    ) -> StructureNode:
        # Identity is a source key, not a durable name: it is derived from this
        # exact (document, revision) projection and changes as soon as offsets
        # move. Consumers must rebind it at action time against a freshly
        # confirmed projection (see the α12 label-only TempView) instead of
        # persisting it across revisions.
        node_id = f"{node_type}:{source.start}:{source.end}"
        return StructureNode(node_id, node_type, kind, source, dict(attrs or {}), tuple(children))
