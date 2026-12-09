"""Experimental in-memory PDF text extraction backed by Rust.

The extraction engine does not correct Hebrew or other right-to-left reading
order. Validate text quality on your documents before using it in production.
"""

from ._native import (
    __backend__ as __backend__,
    __release_build__ as __release_build__,
    __version__ as __version__,
    extract_pages as extract_pages,
)

__all__ = ["extract_pages", "extract_text"]


def extract_text(payload: bytes) -> str:
    """Extract a PDF from bytes and join its pages with a single newline.

    Blank pages remain present in the page list used for joining. This function
    performs no OCR, Unicode normalization, or reading-order correction.
    """
    return "\n".join(extract_pages(payload))
