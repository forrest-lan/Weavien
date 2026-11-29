"""Plugin-owned, source-preserving official-document title interpretation."""
from __future__ import annotations

import re
from dataclasses import replace


def official_blocks_from_source(text: str):
    """Treat the first nonblank Markdown content line as the document title.

    Only a temporary export string is separated into blocks; the editor source
    is never modified. A fenced code block is not treated as a title.
    """
    from services.export.blocks import build_blocks

    lines = str(text or '').splitlines(keepends=True)
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        if re.match(r'^\s*(```|~~~)', line):
            return build_blocks(text)
        # Keep the original first line; ensure the parser cannot merge it with
        # an adjacent body line (Markdown normally merges soft line breaks).
        if index + 1 < len(lines) and lines[index + 1].strip():
            lines.insert(index + 1, '\n')
        break
    blocks = list(build_blocks(''.join(lines)))
    for i, block in enumerate(blocks):
        if block.kind in ('heading', 'paragraph') and block.plain_text().strip():
            blocks[i] = replace(block, data={**block.data, 'official_title': True})
            break
        if block.kind not in ('thematic-break',):
            break
    return blocks
