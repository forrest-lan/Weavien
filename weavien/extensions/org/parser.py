"""Minimal source-only Org structure projection (PoC3).

No editing state, renderer, or task management is introduced here.
Offsets follow the existing Python StructureParserPort convention.
"""
from __future__ import annotations

import re
from weavien.contracts import DocumentSnapshot, StructureKind, StructuredDocument, StructureNode, TextRange

_HEADING = re.compile(r'^(\*+)[ \t]+(?:(TODO|DONE)[ \t]+)?(.*)$')


class OrgStructureParser:
    def parse(self, snapshot: DocumentSnapshot) -> StructuredDocument:
        nodes = []
        offset = 0
        for line in snapshot.text.splitlines(keepends=True):
            body = line.rstrip('\r\n')
            match = _HEADING.fullmatch(body)
            if match:
                level = len(match.group(1))
                title = match.group(3)
                marker_range = TextRange(offset + match.start(1), offset + match.end(1))
                title_range = TextRange(offset + match.start(3), offset + match.end(3))
                todo = match.group(2)
                # Heading content is the visible semantic prefix plus title.
                # Keeping TODO/DONE inside contentRange lets the shared heading
                # renderer hide only Org's star marker and separating space.
                content_start = match.start(2) if todo else match.start(3)
                attrs = {
                    'level': level,
                    'text': title,
                    'markerRange': marker_range.to_dict(),
                    'contentRange': TextRange(offset + content_start, title_range.end).to_dict(),
                    'titleRange': title_range.to_dict(),
                }
                if todo:
                    attrs['todo'] = todo
                    attrs['todoRange'] = TextRange(
                        offset + match.start(2), offset + match.end(2)
                    ).to_dict()
                nodes.append(StructureNode(
                    id=f'org-heading:{offset}', type='heading', kind=StructureKind.BLOCK,
                    source=TextRange(offset, offset + len(body)), attrs=attrs,
                ))
            offset += len(line)
        return StructuredDocument(snapshot.document_id, snapshot.revision, len(snapshot.text), tuple(nodes))
