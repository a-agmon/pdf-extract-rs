# PDF extraction benchmark

Benchmarks the existing application path:

```python
reader = pypdf.PdfReader(io.BytesIO(payload))
pages = [page.extract_text() for page in reader.pages]
```

Each invocation constructs a fresh reader and extracts every page. PDF bytes are loaded once before measurement, matching an application that already has `payload`. Timed work includes extraction, materializing the Python strings, and explicit document cleanup. It excludes imports, disk reads, garbage collection before each sample, hashing and text comparisons. Cyclic GC remains enabled during extraction. There is no OCR or page-level concurrency.

The optional comparisons are **PDFium** through `pypdfium2` and an optimized **Rust** extension through PyO3, wrapping the existing `pdf-extract` crate. This evaluates different extraction engines; it does not isolate Python-versus-Rust language overhead.

## Run the baseline

Requires Python 3.10+ and [uv](https://docs.astral.sh/uv/).

```sh
uv sync --extra dev
uv run pdf-bench --manifest corpus.local.json --backends pypdf \
  --repeats 20 --warmups 3 --output results/baseline
```

Create `corpus.local.json` by copying `examples/corpus.example.json` and changing its paths. PDFs are read locally and are not copied into the project. Relative paths resolve from the manifest directory. You can also pass PDF paths directly:

```sh
uv run pdf-bench "/path/to/one.pdf" "/path/to/two.pdf"
```

The lockfile records dependency versions. The supplied experiment uses pypdf 7.3.1; repeat with your deployed pypdf version before attributing these numbers to production.

## Compare native engines

The Rust comparison requires a Rust toolchain and a C linker. `uv sync` builds an optimized wheel; the benchmark refuses debug builds.

```sh
uv sync --extra dev --extra native --extra rust
uv run --extra native --extra rust pdf-bench --manifest corpus.local.json \
  --backends pypdf pdfium rust --repeats 20 --warmups 3 \
  --output results/comparison
```

To compare PDFium without compiling Rust:

```sh
uv sync --extra native
uv run --extra native pdf-bench --manifest corpus.local.json --backends pypdf pdfium
```

The small extension is usable independently:

```python
import pdf_extract_rs

pages: list[str] = pdf_extract_rs.extract_pages(payload)
text = "\n".join(pages)
```

It releases the GIL during Rust processing, borrows immutable input bytes without copying, preserves blank pages and page order, and propagates page failures instead of returning partial output. See [the Rust evaluation](rust-evaluation.md) for dependencies, packaging, licensing, threading and extraction limitations.

## Reports and interpretation

Each run produces:

- `report.md`: per-document medians, p95, speedups, failures and text diagnostics.
- `benchmark.json`: all successful and failed samples, environment, exact versions, document fingerprints, constructor/page-loop timings, per-page timings, stability and agreement metrics.
- `samples.csv`: one row per measured document/backend invocation.

All document/backend pairs receive the configured warmups. Measured pairs are shuffled each round with a recorded seed (default 42), then run sequentially. Default settings are ten repetitions and two warmups. p95 uses linear interpolation and is descriptive, especially with small samples. Disk read times are recorded separately. These measurements describe latency with warm caches, not cold starts, concurrent throughput or peak memory.

`open_ms` measures only constructor time. `extract_ms` also includes lazy page traversal and cleanup; it is not a pure extraction-versus-parsing split. Per-page pypdf timings cover `page.extract_text()`, while PDFium page timings include page/text-page acquisition and cleanup. Compare total latency across engines; Rust exposes total latency only.

Text diagnostics compare the first successful measured output with pypdf's first successful output, page by page. Every successful output is fingerprinted to detect instability. Diagnostics include page counts, nonempty pages, Hebrew/replacement character counts, exact/whitespace-normalized matches, alphanumeric and token overlaps, and order-sensitive token similarity. Normalization is NFC plus collapsed whitespace; it does not repair BiDi, reorder tokens, or normalize punctuation. Overlap metrics can miss reading-order failures, and agreement with pypdf is not ground-truth accuracy. Validate Hebrew phrases, mixed-direction numbers and table label/value associations against the PDFs before changing engines.

The agreement table shows a dash for the pypdf rows, which are the reference, and for runs without pypdf output.

Failures remain visible in reports and cause a nonzero exit status. Failed trials are excluded from latency statistics, so inspect their count before considering a speedup. A fast empty or malformed output is not a successful replacement.

The harness does not write extracted text. Results still contain filenames and fingerprints; local corpora, PDFs and result directories are ignored by Git. To publish timings, reduce a failure-free three-backend run to anonymous labels, page counts, medians and p95 values:

```sh
uv run python scripts/summarize_benchmark.py \
  --report results/comparison/benchmark.json --output benchmarks/summary.json
```

Native libraries can emit their own stderr diagnostics, particularly on malformed documents. The Rust wrapper is an evaluation prototype.

The direction diagnostic compares Hebrew words as extracted and with each Hebrew word reversed. A large improvement after reversal identifies a direction mismatch; it is not a safe automatic repair for mixed Hebrew, English, numbers and punctuation. The profiler runs one warmed extraction and writes function statistics; profiler durations are not comparable to benchmark latency.

```sh
uv run --extra native --extra rust python scripts/diagnose_hebrew.py \
  --manifest corpus.local.json --output results/comparison/hebrew-diagnostics.json
uv run python scripts/profile_pypdf.py --manifest corpus.local.json \
  --id cardiology --output results/comparison/pypdf-profile.txt
```

## Validate

```sh
uv run --extra dev --extra native --extra rust pytest -q
uv run --extra dev ruff check .
cargo test --manifest-path rust/Cargo.toml --locked
cargo fmt --manifest-path rust/Cargo.toml -- --check
cargo clippy --manifest-path rust/Cargo.toml --all-targets --locked -- -D warnings
```

Tests use generated PDFs, without medical fixtures. They cover fresh calls, blank pages and page order, invalid input, timing statistics, warmup exclusion, reproducible scheduling, failures, unstable outputs, and Hebrew order-sensitive diagnostics.

## Compare old and new Rust wheels on long generated PDFs

Install the previous and updated optimized wheels in separate virtual environments, then run:

```sh
uv run --no-sync python scripts/benchmark_scaling.py \
  --before-python /path/to/before-venv/bin/python \
  --after-python /path/to/after-venv/bin/python \
  --before-ref <previous-commit> --after-ref <updated-commit> \
  --pages 5 200 3000 --repeats 5 --warmups 1 --output benchmarks/scaling.json
python scripts/plot_benchmarks.py \
  --comparison-data benchmarks/review-comparison.json \
  --scaling-data benchmarks/scaling.json
```

The script generates ASCII-only PDFs locally and deletes them after measurement. Worker startup, imports, disk reads and equality checks are excluded from timings. Each measured call parses a fresh document and returns all page strings. It refuses debug builds, missing/unstable pages and any before/after output mismatch. The public scaling JSON contains generated-fixture timings and hashes, without private document data.
