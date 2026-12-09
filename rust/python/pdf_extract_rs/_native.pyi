from typing import Literal

__version__: str
__backend__: str
__release_build__: bool

def extract_pages(payload: bytes, *, rtl_mode: Literal["preserve", "normalize"] = "preserve") -> list[str]:
    """Extract PDF pages; optionally normalize horizontal Hebrew drawing-order runs."""
    ...
