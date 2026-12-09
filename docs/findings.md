# Findings from the six supplied PDFs

Measured locally on 9 December 2026 with Python 3.11.10, macOS arm64, pypdf 7.3.1, pypdfium2 5.15.2 (PDFium 159.0.8149.0), and an optimized PyO3 extension using pdf-extract 0.12.1 / lopdf 0.42.0. The local manifest maps the identifiers below to the supplied filenames. It is excluded from Git.

There were three warmups and twenty measured repetitions for each of the 18 document/backend pairs: **360 measured extractions**, plus 54 warmups. Every call used fresh parsing of preloaded PDF bytes. Scheduling was sequential and randomized with seed 42. The final comparison ran after compilation finished. All calls completed successfully; page counts matched and every backend's output was stable across measured repetitions. The six documents contain 15 pages in total.

## Latency

Median milliseconds per complete PDF, including parsing, extraction, returning Python strings and explicit cleanup:

| Document | Pages | pypdf | PDFium | Rust | Rust speedup |
|---|---:|---:|---:|---:|---:|
| PDF A | 5 | 98.699 | 10.253 | 11.786 | 8.37x |
| PDF B | 4 | 69.400 | 7.623 | 8.995 | 7.72x |
| PDF C | 2 | 17.858 | 2.397 | 3.250 | 5.49x |
| PDF D | 2 | 48.478 | 5.615 | 5.641 | 8.59x |
| PDF E | 1 | 3.397 | 1.997 | 0.389 | 8.73x |
| PDF F | 1 | 3.701 | 2.042 | 0.424 | 8.72x |

Summing per-document medians gives 241.534 ms for pypdf, 29.926 ms for PDFium and 30.486 ms for Rust. This is an equal-document corpus comparison, not a separately measured batch latency or production-weighted workload. Rust's largest absolute gain was the five-page document (about 87 ms saved). PDFium was faster on the three clinical-report PDFs, very close on the preoperative PDF, and slower than Rust on the two lab PDFs.

The constructor alone was small: 0.107–0.634 ms for pypdf. On the five-page PDF, it took 0.282 ms versus 98.408 ms in the page loop. This rules out constructor/BytesIO setup as the dominant cost on this corpus; some parsing is deferred into the page loop. A separate warmed cProfile run points to content-stream parsing, text-operation processing and nested Form XObject extraction. Profiled durations include substantial instrumentation overhead and should not be compared with these latency measurements.

The public [timing summary](../benchmarks/summary.json) contains anonymized medians and p95. Raw benchmark reports, document fingerprints and the warmed profile remain local and are ignored by Git.

## Hebrew output blocks a direct Rust replacement

The Rust engine preserved the same number of Hebrew characters as pypdf in all six documents, but its Hebrew words were overwhelmingly reversed relative to pypdf. Comparing Hebrew tokens of two or more characters as extracted versus after reversing the characters of each token produced:

| Document | Rust Hebrew token F1 | After token reversal | PDFium Hebrew token F1 |
|---|---:|---:|---:|
| PDF A | 0.004 | 0.958 | 0.947 |
| PDF B | 0.009 | 0.979 | 0.969 |
| PDF C | 0.000 | 0.965 | 0.941 |
| PDF D | 0.008 | 0.976 | 0.994 |
| PDF E | 0.000 | 0.833 | 0.864 |
| PDF F | 0.000 | 0.859 | 0.884 |

These are corpus-level, count-weighted word-overlap scores against pypdf, not ground-truth accuracy scores. Reversing tokens here is a diagnostic experiment, not a proposed production fix: it does not reconstruct word order, line order, mixed-direction punctuation, dates, numbers or table associations. The benchmark separately reports order-sensitive agreement per page. The direction diagnostics remain local; rerun `scripts/diagnose_hebrew.py` against your own corpus to reproduce them.

No candidate produced a whitespace-normalized page identical to pypdf. PDFium preserved Hebrew word direction much better than the current Rust engine, but differed in spacing and reading order, particularly in reports with multiple columns. Its overall token F1 was approximately 0.90–0.94 on the clinical PDFs and 0.69–0.73 on the lab PDFs. Lab output therefore needs particular scrutiny. Three representative source pages were rendered and visually inspected to confirm that the corpus includes mixed Hebrew/English text and tables. This was not a complete labeled extraction-quality review.

## Decision

**A small Rust-wrapped Python package is technically feasible and delivers a substantial speedup, but this prototype is not suitable as a direct replacement for these Hebrew documents.** The package already exists in `rust/`; its API is `extract_pages(payload: bytes) -> list[str]`. It releases the GIL during extraction and requires no Python loop over pages.

Evaluate PDFium first as the simpler integration candidate, using a labeled set of expected Hebrew phrases, dates and lab label/value pairs. It has similar aggregate latency here and avoids maintaining a custom extension build pipeline. Retain pypdf until the candidate meets the required text-quality contract; these measurements alone do not justify switching the production extractor.

If Rust remains preferable, the next work is a layout-aware Hebrew/BiDi extraction path with mixed-direction regression fixtures, then packaging wheels for the deployment platforms and testing representative malformed/encrypted PDFs. A new PDF parser is unnecessary for the initial experiment. Wrapping Python's existing pypdf loop in Rust would leave the dominant Python work intact; a different engine or targeted changes to pypdf's content-stream processing are what change that cost.

The [Rust evaluation](rust-evaluation.md) documents current upstream APIs, licenses, packaging and concurrency considerations. The [README](../README.md) contains setup and rerun commands. Repeat using the application's deployed pypdf version and a larger, representative corpus before setting performance expectations.
