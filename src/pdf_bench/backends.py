"""Imports happen before timing; every invocation parses a fresh document."""

from dataclasses import dataclass, field
from importlib import import_module, metadata
from io import BytesIO
from time import perf_counter_ns
from typing import Callable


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


def load_backend(name: str) -> Backend:
    if name == "pypdf":
        from pypdf import PdfReader

        def extract(payload: bytes) -> Extraction:
            start = perf_counter_ns()
            reader = PdfReader(BytesIO(payload))
            opened = perf_counter_ns()
            texts, times = [], []
            # Deliberately preserve the production path, including lazy traversal.
            for page in reader.pages:
                page_start = perf_counter_ns()
                texts.append(page.extract_text() or "")
                times.append((perf_counter_ns() - page_start) / 1e6)
            reader.close()
            end = perf_counter_ns()
            return Extraction(texts, (end - start) / 1e6,
                              (opened - start) / 1e6, (end - opened) / 1e6, times)

    elif name == "pdfium":
        import pypdfium2

        def extract(payload: bytes) -> Extraction:
            start = perf_counter_ns()
            texts, times = [], []
            with pypdfium2.PdfDocument(payload) as doc:
                opened = perf_counter_ns()
                for index in range(len(doc)):
                    page_start = perf_counter_ns()
                    page = doc[index]
                    try:
                        textpage = page.get_textpage()
                        try:
                            texts.append(textpage.get_text_bounded())
                        finally:
                            textpage.close()
                    finally:
                        page.close()
                    times.append((perf_counter_ns() - page_start) / 1e6)
            end = perf_counter_ns()
            return Extraction(texts, (end - start) / 1e6,
                              (opened - start) / 1e6, (end - opened) / 1e6, times)

    elif name == "rust":
        native = import_module("pdf_extract_rs")
        if not native.__release_build__:
            raise ValueError("Rust backend is a debug build; rebuild with maturin --release")

        def extract(payload: bytes) -> Extraction:
            start = perf_counter_ns()
            texts = native.extract_pages(payload)
            end = perf_counter_ns()
            return Extraction(texts, (end - start) / 1e6)

    else:
        raise ValueError(f"Unknown backend: {name}")
    distribution = {"pypdf": "pypdf", "pdfium": "pypdfium2", "rust": "pdf-extract-rs"}[name]
    details = {}
    if name == "rust":
        details = {"engine": native.__backend__, "release_build": native.__release_build__}
    elif name == "pdfium":
        details = {"engine": str(pypdfium2.PDFIUM_INFO)}
    return Backend(name, metadata.version(distribution), extract, details)
