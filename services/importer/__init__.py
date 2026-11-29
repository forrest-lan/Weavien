"""Document import services."""
from .markitdown_importer import MarkItDownImportService

WordImportService = MarkItDownImportService

__all__ = ["MarkItDownImportService", "WordImportService"]
