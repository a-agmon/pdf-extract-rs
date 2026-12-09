__version__: str
__backend__: str
__release_build__: bool

def extract_pages(payload: bytes) -> list[str]:
    """Extract all PDF pages from immutable bytes, preserving page boundaries."""
    ...
