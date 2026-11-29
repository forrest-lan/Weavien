"""Source-based document metrics shared by internal Agent tools and examples."""

import re


def calculate_statistics(source: str) -> dict:
    """Count raw Markdown characters, lines and nonempty paragraphs."""
    return {
        "characters": sum(not char.isspace() for char in source),
        "lines": len(source.splitlines()) if source else 1,
        "paragraphs": len(re.findall(r"(?m)(?:\A|\n[ \t]*\n)[ \t]*\S", source)),
    }
