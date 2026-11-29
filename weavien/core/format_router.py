"""Thin parser selection adapter; no editor state or source ownership."""
from pathlib import Path
from weavien.contracts import DocumentSnapshot

class FormatParserRouter:
    def __init__(self, registry, *, default_format='markdown'):
        self.registry = registry
        self.default_format = default_format

    def format_for(self, snapshot: DocumentSnapshot) -> str:
        explicit = snapshot.metadata.get('format')
        if explicit:
            return str(explicit).lower()
        suffix = Path(snapshot.path or '').suffix.lower()
        return {'.md': 'markdown', '.markdown': 'markdown', '.org': 'org'}.get(suffix, self.default_format)

    def parse(self, snapshot: DocumentSnapshot):
        return self.registry.require_format_parser(self.format_for(snapshot)).parse(snapshot)
