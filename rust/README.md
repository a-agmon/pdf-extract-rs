# pdf-extract-rs

An experimental Python library for extracting PDF text from in-memory bytes, backed by Rust's `pdf-extract` engine. It parses each document once per call and returns either a list of page strings or a single string.

**Hebrew and right-to-left text are experimental.** The engine does not correct bidirectional reading order. Hebrew output can be reversed or reordered, including mixed Hebrew/English text and numbers. Validate extraction against the original pages before adopting this package. Faster extraction does not imply equivalent text quality.

## Installation

Python 3.10 or newer with CPython is required. Install from PyPI with:

```sh
python -m pip install pdf-extract-rs
```

Prebuilt wheels are available for Linux, macOS and Windows. To install from a checkout, use Rust 1.88 or newer and a Python virtual environment:

```sh
python -m pip install ./rust
```

Installing a source distribution requires a Rust toolchain. Wheels contain the native extension and do not require Rust at runtime.

## Usage

```python
from pathlib import Path
from pdf_extract_rs import extract_pages, extract_text

payload = Path("document.pdf").read_bytes()

# One string per page, including blank pages, in document order.
pages: list[str] = extract_pages(payload)

# Equivalent to "\n".join(extract_pages(payload)).
text: str = extract_text(payload)
```

Both functions accept immutable `bytes`, such as a downloaded response body. No temporary file is needed:

```python
def handle_pdf(payload: bytes) -> str:
    return extract_text(payload)
```

Each function reparses the document on each call. `extract_text` calls `extract_pages` once and joins the returned strings. Rust processing releases Python's GIL; output conversion and the join still run through Python. This package performs no OCR, so scanned pages without an existing text layer normally yield empty text. It adds no table reconstruction or paragraph/column layout cleanup. The default preserves drawing order.

## Hebrew run normalization (unreleased)

The published `0.1.0` release preserves PDF drawing order. This development branch adds an opt-in correction for horizontal Hebrew runs:

```python
pages = extract_pages(payload, rtl_mode="normalize")
text = extract_text(payload, rtl_mode="normalize")
```

The default `rtl_mode="preserve"` keeps existing output unchanged. Normalization uses glyph positions, keeps English/numeric runs intact, and preserves Unicode mappings and Hebrew vowel points. It preserves right-to-left-positioned runs and leaves unsupported orientations unchanged. It does not reconstruct paragraphs, columns or tables, and glyph geometry alone cannot determine every producer's text-order convention.

This option is **not available in the PyPI 0.1.0 release**. The six-document local evaluation improved Hebrew-word F1 against pypdf from 0.000–0.009 to 0.843–0.984; this is agreement, not an accuracy score. Every English/numeric sequence, character count and page count was preserved. Spot-check reading order and label/value associations against the source before using the option for production.

## Errors and limitations

- Invalid PDFs, password-protected PDFs requiring a nonempty password, and page-extraction failures raise `ValueError`.
- A page failure aborts the call instead of returning a successful partial result.
- Recoverable upstream Rust panics raise `RuntimeError`. With the current engine this is how most malformed page content is reported. The upstream panic hook may still print diagnostics to stderr.
- Panic recovery does not contain process aborts, stack overflows, or resource exhaustion. Use an isolated worker with resource and time limits when processing untrusted documents.
- Output depends on the PDF's font encodings and Unicode maps. This is not a drop-in guarantee of pypdf text equivalence.

The engine is `pdf-extract` 0.12.1 with `lopdf` 0.42.0. Python bindings use PyO3 and maturin. The module exposes `__version__`, `__backend__`, and `__release_build__` for diagnostics; `__backend__` reports the engine versions locked in `Cargo.lock`. Performance comparisons should use an optimized release build.

## Benchmark

On six local PDFs, this Rust-backed implementation was approximately **5.5–8.7 times faster** than `pypdf.PdfReader(BytesIO(payload))` followed by per-page `extract_text()`. These measurements describe this small corpus and machine, not a universal speed claim. Hebrew extraction differed from pypdf, so text quality remains a separate acceptance requirement.

![Local PDF timings with Rust before and after the patch](https://raw.githubusercontent.com/a-agmon/pdf-extract-rs/02cf484184923fc01985cdd353791b809770a7de/docs/assets/benchmark.png)

See the [benchmark findings and methodology](https://github.com/a-agmon/pdf-extract-rs/blob/main/docs/findings.md).

## Build and validate

From the repository root, with maturin installed in a Python environment:

```sh
maturin build --manifest-path rust/Cargo.toml --release --locked
maturin sdist --manifest-path rust/Cargo.toml
cargo test --manifest-path rust/Cargo.toml --locked
cargo fmt --manifest-path rust/Cargo.toml -- --check
cargo clippy --manifest-path rust/Cargo.toml --all-targets --locked -- -D warnings
```

The Python import package is `pdf_extract_rs`; the distribution name is `pdf-extract-rs`. Source distributions contain the Rust sources, lockfile, and Python package. Benchmarks and sample PDFs are not part of the distribution.

The single-pass traversal change mainly helps long documents: a generated 3,000-page PDF improved from 1,625 ms to 70 ms (23.1x), with identical output. The fixture has one ASCII line per page; short-document timing changes were within normal variation.

![Single-pass scaling benchmark](https://raw.githubusercontent.com/a-agmon/pdf-extract-rs/02cf484184923fc01985cdd353791b809770a7de/docs/assets/scaling.png)

## License

MIT. See [LICENSE](LICENSE). Dependency license choices, original notices, and source attribution are bundled in [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt). Regenerate that bundle after changing `Cargo.lock` with `python rust/tools/generate_notices.py`; `--check` verifies it against the cached crate sources.
