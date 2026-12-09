# Review of the proposed extraction changes

The six supplied commits were applied to `codex/review-fixes`, preserving their history. `main` remains unchanged. Review found no unresolved correctness blocker in the single-pass extraction implementation.

## Findings addressed during review

- The new public summary generator indexed a fixed 26-letter alphabet and failed on a valid corpus with 27 documents. It now uses deterministic Excel-style labels (`PDF Z`, `PDF AA`, …), preserving the existing A–F labels.
- Summary export now rejects failed/incomplete extraction runs, invalid timing statistics, duplicate/missing engine results and disagreeing page counts before overwriting public results. Tests confirm that document identities, private fields and fingerprints do not enter the public timing summary.
- A differential Rust regression now compares the new traversal directly with the old per-page algorithm, byte for byte. Fixtures cover leading/middle/trailing blank pages, missing/empty content streams, page geometry, multi-position text, shared/inherited resources and `/F1` font remapping.

The pinned engine source confirms that `output_doc` builds the page map once and clears per-page font state. Recreating `PlainTextOutput` on each page preserves its text-layout state semantics. The empty-password change agrees with lopdf's loader behavior and the new encryption tests.

The refactored Python harness was also compared with `main` using deterministic fake backends and warmup failures. Scheduling, samples and report data matched after removing timestamps and accounting for the documented pypdf self-agreement change.

## Validation

- Full Python suite: **69 passed**.
- Standalone updated wheel: **22 library tests passed** in a separate environment.
- Rust: **4 tests passed**, including direct old/new equivalence.
- Ruff, rustfmt, Clippy with warnings denied, Actionlint and dependency-notice checks passed.
- An actual **Rust 1.88** toolchain checked the locked dependency graph successfully; the global default toolchain was unchanged.
- The sdist includes `build.rs`, `Cargo.lock`, Python/Rust source and license notices; its extracted source passed the Rust 1.88 check.
- The release validator accepted the Cargo version tag and rejected a mismatched tag in an isolated temporary Git repository.
- Twenty measured runs per engine on each of the six private PDFs succeeded before and after the change. Every page-list hash matched across both wheels, for all three engines. Raw reports remain local.
- Five measured runs after one warmup on each generated 5/200/3,000-page PDF also had identical output. The 3,000-page median improved from 1,625 ms to 70 ms (23.1x); the short corpus was effectively unchanged.

The [updated findings](findings.md), [anonymous timing summary](../benchmarks/summary.json), [before/after comparison](../benchmarks/review-comparison.json) and [generated-PDF scaling data](../benchmarks/scaling.json) record the measurements and limits. The README PNGs were regenerated from these public data files.

This review does not resolve the existing Hebrew direction limitation or establish production accuracy. No private PDFs, their filenames, extracted text, local manifests, raw reports or private fingerprints are included in the branch.
