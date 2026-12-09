"""Experimental in-memory PDF text extraction backed by Rust.

The default preserves the engine's drawing order. Experimental Hebrew run
normalization is available with rtl_mode="normalize". This does not reconstruct
paragraphs, columns, or tables; validate output on your documents.
"""

from typing import Literal

from ._native import (
    __backend__ as __backend__,
    __release_build__ as __release_build__,
    __version__ as __version__,
    extract_pages as extract_pages,
)

__all__ = ["extract_pages", "extract_text"]


def extract_text(payload: bytes, *, rtl_mode: Literal["preserve", "normalize"] = "preserve") -> str:
    """Extract a PDF from bytes and join its pages with a single newline.

    Blank pages remain present in the page list used for joining. This function
    performs no OCR. rtl_mode="normalize" conservatively restores horizontal
    Hebrew runs when glyph positions indicate visual order; "preserve" retains
    the published 0.1.0 behavior. It does not infer paragraph or table order.
    """
    return "\n".join(extract_pages(payload, rtl_mode=rtl_mode))
