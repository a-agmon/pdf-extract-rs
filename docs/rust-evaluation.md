# Rust prototype evaluation

The prototype in `rust/` tests whether replacing the extractor can help this workload. It is a small Python extension around the existing Rust `pdf-extract` crate, rather than a new PDF parser. A language change alone does not establish a speedup: parsing, decompression, font decoding, reading-order reconstruction, and Python result allocation all remain in the measured path.

## Interface and build

```python
import pdf_extract_rs

pages: list[str] = pdf_extract_rs.extract_pages(payload)
text = "\n".join(pages)
assert pdf_extract_rs.__release_build__
```

From the project root, install into the benchmark environment:

```sh
uv pip install --python .venv/bin/python ./rust
```

Or explicitly build an optimized wheel:

```sh
uv run maturin build --release --locked --manifest-path rust/Cargo.toml
uv pip install --python .venv/bin/python rust/target/wheels/pdf_extract_rs-*.whl
```

The module is `pdf_extract_rs`, while the distribution is `pdf-extract-rs`. The crate and `Cargo.lock` pin `pdf-extract` 0.12.1, `lopdf` 0.42.0, and PyO3 0.29.2. It targets the CPython stable ABI from Python 3.10. Build separate wheels for each supported operating system/architecture. `__release_build__` distinguishes optimized builds from development builds; use release builds for comparisons. Maturin provides the Python packaging layer; see its [tutorial](https://www.maturin.rs/tutorial).

Every call borrows immutable Python bytes, parses a fresh document, and returns strings in page order. Rust work runs inside `Python::detach`, allowing other Python threads to progress. Result conversion into Python strings happens when Rust returns. There is no page-level parallelization in the prototype. PyO3 documents detachment and its concurrency implications in its [parallelism guide](https://pyo3.rs/v0.29.2/parallelism.html).

## Correctness and production limits

`pdf-extract` exposes in-memory parsing and per-page output. Its convenience `extract_text_from_mem_by_pages` helper stops when any page returns an error, so this wrapper instead drives one `output_doc` traversal and splits the text at page boundaries, propagating failures. No partial list is returned after a page error. A single traversal also avoids `output_doc_page`, which rebuilds the page map on every call and is therefore quadratic in page count. See the [upstream implementation](https://docs.rs/pdf-extract/latest/src/pdf_extract/lib.rs.html).

The wrapper returns `ValueError` for parse, password, or page-extraction failures. `lopdf` decrypts empty-password documents while loading, matching the common unprotected-PDF case; a document that is still encrypted afterwards is rejected, and there is no password argument. With the current engine, malformed page content usually surfaces as a panic and not as an error value. Recoverable upstream Rust panics become `RuntimeError`, without including the panic payload in the Python exception. Upstream panic hooks may still write diagnostics to stderr. `catch_unwind` cannot contain aborts, stack overflows, or resource exhaustion. This remains an evaluation prototype; isolate extraction in a worker process before accepting arbitrary untrusted PDFs. The upstream [hardening issue](https://github.com/jrmuizel/pdf-extract/issues/141) documents parser panic and resource-limit concerns.

The wrapper adds no Hebrew BiDi correction, OCR, table reconstruction, or Unicode normalization. It uses the engine's font/CMap decoding and reading order. Equal character counts do not establish equivalent content, and agreement with pypdf is a regression comparison rather than ground truth. Compare page counts, Hebrew text, mixed English/Hebrew and numbers, lab rows, and blank/missing text against rendered source pages. A faster engine that reverses Hebrew or associates a value with the wrong label is not a valid replacement.

## Alternatives to maintaining a Rust package

Benchmark an existing native engine as well. `pypdfium2` already binds the C++ PDFium engine from Python and commonly bundles binaries, so it avoids a custom wheel pipeline. PDFium is not thread-safe; use process workers or serialize all PDFium calls within a process. Its Python package is offered under Apache-2.0/BSD-3-Clause, and PDFium plus bundled dependencies have their own notices. See the [project documentation](https://github.com/pypdfium2-team/pypdfium2/blob/main/README.md).

PyMuPDF is another native-engine comparator, but its available license routes are AGPLv3 or a commercial license. That is a material deployment difference for a proprietary service. See the publisher's [licensing page](https://pymupdf.io/licensing).

The Rust `pdf-extract` crate identifies itself as MIT-licensed in its [manifest](https://github.com/jrmuizel/pdf-extract/blob/master/Cargo.toml). A production distribution must also preserve applicable dependency notices. This project is MIT-licensed; bundled third-party notices are included in the Python distributions.

Prefer the simplest engine that meets measured latency and text-quality requirements. Retain pypdf as a fallback while evaluating the corpus. If a custom Rust wrapper is retained, subsequent work should address malformed inputs, resource/time limits, more representative documents, release-wheel CI, and a labeled Hebrew extraction-quality set. These are separate from this initial timing experiment.

## Local validation

```sh
cargo test --manifest-path rust/Cargo.toml --locked
cargo fmt --manifest-path rust/Cargo.toml -- --check
cargo clippy --manifest-path rust/Cargo.toml --all-targets --locked -- -D warnings
```

The unit tests cover malformed input, a generated two-page PDF with expected text and page order, and a blank middle page that must remain present in the returned list. They do not establish Hebrew correctness or production robustness.
