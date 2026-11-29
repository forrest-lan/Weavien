"""Compatibility import for the official-document plugin's title interpreter.

The generic export package does not own official-document semantics. New code
must resolve this converter from ``weavien.official-document``; this module is
kept only for callers of the accepted Phase 3 Python import path.
"""

from weavien.product_plugins.official_resources.title import official_blocks_from_source

__all__ = ["official_blocks_from_source"]
