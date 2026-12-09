# Updated extraction benchmarks

Measured locally on 9 December 2026 after applying the single-pass extraction review patch. The source PDFs remain private; public artifacts use anonymous labels only. Python 3.11.10, macOS arm64, pypdf 7.3.1, pypdfium2 5.15.2, Rust pdf-extract 0.12.1 / lopdf 0.42.0.

## Six-document corpus

Twenty measured repetitions after three warmups per document/backend, with fresh parsing of preloaded bytes. All 360 updated extractions succeeded and had stable output. A separate run of the previous release wheel used the same settings; every page-list hash matched before/after for all six PDFs and all three engines. Hashes and filenames remain local.

Median milliseconds per complete PDF:

| Document | Pages | pypdf | PDFium | Rust | Rust speedup vs pypdf |
|---|---:|---:|---:|---:|---:|
| PDF A | 5 | 105.852 | 10.431 | 12.276 | 8.62x |
| PDF B | 4 | 73.456 | 7.897 | 9.209 | 7.98x |
| PDF C | 2 | 18.415 | 2.559 | 3.327 | 5.54x |
| PDF D | 2 | 51.147 | 5.990 | 5.830 | 8.77x |
| PDF E | 1 | 3.542 | 2.135 | 0.401 | 8.83x |
| PDF F | 1 | 3.947 | 2.073 | 0.449 | 8.80x |

The [public summary](../benchmarks/summary.json) includes medians and p95. The [before/after comparison](../benchmarks/review-comparison.json) contains only anonymous timing data and equality flags. Raw reports, source filenames and document/output fingerprints remain local.

## Effect of the traversal change on short PDFs

| Document | Previous Rust ms | Single-pass Rust ms | Before/after speedup |
|---|---:|---:|---:|
| PDF A | 12.624 | 12.276 | 1.03x |
| PDF B | 9.512 | 9.209 | 1.03x |
| PDF C | 3.459 | 3.327 | 1.04x |
| PDF D | 5.845 | 5.830 | 1.00x |
| PDF E | 0.418 | 0.401 | 1.04x |
| PDF F | 0.445 | 0.449 | 0.99x |

The sum of the Rust medians fell from 32.303 to 31.491 ms, a measured 2.5% reduction (0.811 ms). This is a sum of per-document medians, not a separately measured batch. The original corpus is only one to five pages per file. Changes of approximately -1% to +4% are small enough to treat as normal run-to-run variation. The page-map optimization primarily helps documents with many pages. Before/after wheels ran in separate sequential benchmark runs, so small differences are not evidence of a performance regression or improvement.

## Large generated PDFs

The reproducible scaling benchmark creates one ASCII text line per page with a shared Helvetica resource. It uses optimized before/after wheels in separate Python 3.11 workers, preloads each payload, excludes imports/startup/hashing, and runs five repetitions after one warmup. Job order is shuffled with seed 42. Page counts and full page-list hashes must match before results are written. These simple fixtures differ from the ones in the supplied PR description; their absolute timings are not directly comparable.

| Pages | Previous Rust ms | Single-pass Rust ms | Speedup | Identical output |
|---|---:|---:|---:|---|
| 5 | 0.141 | 0.129 | 1.09x | Yes |
| 200 | 11.725 | 4.616 | 2.54x | Yes |
| 3,000 | 1625.389 | 70.267 | 23.13x | Yes |

![Before/after performance on generated PDFs](assets/scaling.png)

From 200 to 3,000 pages (15 times as many pages), the new path took about 15 times as long. The old path took about 139 times as long. This supports the expected scaling improvement from avoiding a full page-map rebuild per page. It does not establish latency for complex large clinical PDFs, scans or different fonts.

See [all synthetic repetitions and source refs](../benchmarks/scaling.json), and `scripts/benchmark_scaling.py` to reproduce them. Only generated document hashes are included there.

## Text quality and decision

The traversal optimization preserved extracted text byte-for-byte on the private corpus and generated regression fixtures. It does not correct the existing Hebrew direction issue: Rust Hebrew word F1 against pypdf remains approximately 0.000–0.009, while reversing each Hebrew token produces 0.833–0.979. Those figures are disagreement diagnostics, not ground-truth accuracy. PDFium retains Hebrew word direction better, but its reading order and table associations still require validation.

The Rust differential regression also checks leading/middle/trailing blank pages, differing page geometry, line breaks, inherited/shared resources and font remapping. Empty-password handling, required-password errors and sanitized panic errors are covered separately.

The branch is suitable for the intended traversal and maintenance changes. It does not make the library a production-ready replacement for these Hebrew documents. See [review and validation](review-fixes.md), [engine evaluation](rust-evaluation.md), [benchmark instructions](benchmark.md) and [release instructions](releasing.md).
