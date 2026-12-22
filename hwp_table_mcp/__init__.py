"""HWP/HWPX complex table -> JSON / Markdown / CSV extraction engine."""
from .document import extract_document, detect_format, HwpParseError, UnsupportedDocumentError
from .export import table_to_markdown, table_to_csv

__version__ = "0.1.0"
__all__ = ["extract_document", "detect_format", "HwpParseError", "UnsupportedDocumentError",
           "table_to_markdown", "table_to_csv", "__version__"]
