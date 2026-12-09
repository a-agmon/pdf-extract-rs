"""Imports happen before timing; every invocation parses a fresh document."""

from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass, field
from importlib import metadata
from io import BytesIO
from time import perf_counter_ns


@dataclass
class Extraction:
    pages: list[str]
    total_ms: float
    open_ms: float | None = None
    extract_ms: float | None = None
    page_ms: list[float] | None = None


@dataclass
class Backend:
    name: str
    version: str
    extract: Callable[[bytes], Extraction]
    details: dict = field(default_factory=dict)


def elapsed_ms(start_ns: int, end_ns: int) -> float:
    return (end_ns - start_ns) / 1e6


def _phased(pages: list[str], page_ms: list[float], start: int, opened: int, end: int) -> Extraction:
    return Extraction(pages, elapsed_ms(start, end), elapsed_ms(start, opened), elapsed_ms(opened, end), page_ms)


def _pypdf() -> Backend:
    from pypdf import PdfReader

    def extract(payload: bytes) -> Extraction:
        start = perf_counter_ns()
        reader = PdfReader(BytesIO(payload))
        opened = perf_counter_ns()
        texts, times = [], []
        # Deliberately preserve the production path, including lazy traversal.
        for page in reader.pages:
            page_start = perf_counter_ns()
            texts.append(page.extract_text())
            times.append(elapsed_ms(page_start, perf_counter_ns()))
        reader.close()
        return _phased(texts, times, start, opened, perf_counter_ns())

    return Backend("pypdf", metadata.version("pypdf"), extract)


def _pdfium() -> Backend:
    import pypdfium2

    def extract(payload: bytes) -> Extraction:
        start = perf_counter_ns()
        texts, times = [], []
        with pypdfium2.PdfDocument(payload) as document:
            opened = perf_counter_ns()
            for index in range(len(document)):
                page_start = perf_counter_ns()
                # PDFium requires the text page to be closed before its page.
                with closing(document[index]) as page, closing(page.get_textpage()) as textpage:
                    texts.append(textpage.get_text_bounded())
                times.append(elapsed_ms(page_start, perf_counter_ns()))
        return _phased(texts, times, start, opened, perf_counter_ns())

    return Backend("pdfium", metadata.version("pypdfium2"), extract, {"engine": str(pypdfium2.PDFIUM_INFO)})


def _rust() -> Backend:
    import pdf_extract_rs

    if not pdf_extract_rs.__release_build__:
        raise ValueError("Rust backend is a debug build; rebuild with maturin --release")

    def extract(payload: bytes) -> Extraction:
        start = perf_counter_ns()
        texts = pdf_extract_rs.extract_pages(payload)
        return Extraction(texts, elapsed_ms(start, perf_counter_ns()))

    details = {"engine": pdf_extract_rs.__backend__, "release_build": pdf_extract_rs.__release_build__}
    return Backend("rust", metadata.version("pdf-extract-rs"), extract, details)


BACKENDS: dict[str, Callable[[], Backend]] = {"pypdf": _pypdf, "pdfium": _pdfium, "rust": _rust}


def load_backend(name: str) -> Backend:
    return BACKENDS[name]()
