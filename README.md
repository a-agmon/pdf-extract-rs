# pdf-extract-rs

Experimental PDF text extraction for Python, powered by Rust. Extract pages directly from in-memory PDF bytes, with Rust processing outside the Python GIL.

**Status: alpha.** The current engine returns Hebrew words in reversed character order relative to pypdf on the benchmark corpus. Validate text direction, reading order and table associations before using it in production. There is no OCR or table reconstruction.

## Install and use

Install with Python 3.10+:

```sh
python -m pip install pdf-extract-rs
```

Prebuilt wheels are available for Linux, macOS and Windows. To install from source, use a Rust 1.88+ toolchain:

```sh
python -m pip install 'git+https://github.com/a-agmon/pdf-extract-rs.git#subdirectory=rust'
```

```python
from pathlib import Path
from pdf_extract_rs import extract_pages, extract_text

payload = Path("example.pdf").read_bytes()
pages: list[str] = extract_pages(payload)
text: str = extract_text(payload)  # Page strings joined with a newline.
```

Each call parses a fresh document. Page order and blank pages are preserved. Input is immutable `bytes`; password-protected PDFs requiring a nonempty password are unsupported. Parse/page failures raise `ValueError`, and recoverable native panics raise `RuntimeError`. See the [library documentation](rust/README.md) for API and limitations.

## Hebrew run normalization (unreleased)

The published `0.1.0` release preserves PDF drawing order. This development branch adds an opt-in correction for horizontal Hebrew runs:

```python
pages = extract_pages(payload, rtl_mode="normalize")
text = extract_text(payload, rtl_mode="normalize")
```

The default `rtl_mode="preserve"` keeps existing output unchanged. Normalization uses glyph positions, keeps English/numeric runs intact, and preserves Unicode mappings and Hebrew vowel points. It preserves right-to-left-positioned runs and leaves unsupported orientations unchanged. It does not reconstruct paragraphs, columns or tables, and glyph geometry alone cannot determine every producer's text-order convention.

This option is **not available in the PyPI 0.1.0 release**. The six-document local evaluation improved Hebrew-word F1 against pypdf from 0.000–0.009 to 0.843–0.984; this is agreement, not an accuracy score. Every English/numeric sequence, character count and page count was preserved. Spot-check reading order and label/value associations against the source before using the option for production.

See [implementation, tests and measured limits](docs/hebrew-text-order.md).

## Benchmarks

![Median PDF extraction times for pypdf, PDFium and Rust on six anonymous PDFs](docs/assets/benchmark.png)

Twenty measured repetitions after three warmups per document/backend, using fresh parsing of preloaded bytes. The corpus contains 15 pages across six PDFs. Imports, file reads and diagnostic comparisons are outside the timer; parsing, extraction, returning strings and explicit cleanup are included.

The Rust prototype was **5.5–8.8x faster than pypdf** on this corpus. PDFium had similar aggregate latency. These compare extraction engines, and do not isolate Python-versus-Rust language overhead. They measure speed, not equivalent text quality.

The single-pass optimization leaves the short-document corpus effectively unchanged, while a generated 3,000-page PDF improved from **1,625 ms to 70 ms (23.1x)** with identical output. These generated fixtures contain one ASCII line per page and do not predict production latency.

On the six private PDFs, the sum of the Rust medians fell from **32.303 to 31.491 ms (2.5%)**. Individual changes ranged from 4.1% faster to 0.8% slower across two sequential benchmark runs; these small differences do not establish a statistically significant gain. The orange bars show Rust before and after the patch.

![Before and after single-pass extraction on generated PDFs](docs/assets/scaling.png)

Only an [anonymized timing summary](benchmarks/summary.json) and the chart are included. Source PDFs, their filenames, extracted text, fingerprints, local manifests and raw reports are excluded from this repository and the Python distributions.

See [measured findings](docs/findings.md) for quality comparisons and [benchmark instructions](docs/benchmark.md) to run your own corpus. Rebuild the summary from a failure-free run with `python scripts/summarize_benchmark.py --report results/comparison/benchmark.json`, then regenerate both PNGs using `python scripts/plot_benchmarks.py --comparison-data benchmarks/review-comparison.json --scaling-data benchmarks/scaling.json` with Matplotlib installed.

## Develop

The repository keeps the installable library in `rust/` and the Python benchmark harness in `src/pdf_bench/`.

```sh
uv sync --locked --extra dev --extra native --extra rust
uv run --no-sync pytest -q
uv run --no-sync ruff check .
cargo test --manifest-path rust/Cargo.toml --locked
```

Tests generate their own PDFs in memory. CI runs tests on Linux, macOS and Windows. The extension targets the standard CPython stable ABI from Python 3.10; free-threaded Python is not currently a release target.

## Publish

Open Actions → **Publish Python library** → Run workflow. Choose **build-only** to build and test a branch or commit without publishing. To publish a version, enter its matching tag (for example `v0.1.0`) and choose **testpypi** or **pypi**. The workflow builds five native wheels and a source distribution, tests each wheel and checks the package metadata before upload.

Publishing uses Trusted Publishing; no API token needs to be stored in the repository. The account-side Trusted Publisher setup is required before the first upload.

Follow [release instructions](docs/releasing.md) for the exact PyPI settings and release commands. The benchmark harness is not the package published by this workflow.

## License

[MIT](LICENSE). The Rust engine and its dependencies retain their respective license notices.
