import argparse
import csv
import json
from pathlib import Path
import sys
from time import perf_counter_ns

from .backends import BACKENDS, elapsed_ms, load_backend
from .benchmark import Document, run
from .corpus import read_manifest

AGREEMENT_NOTE = (
    "These compare the first successful measured output per backend, not every repetition. "
    "Stability is checked across all successful measured outputs. "
    "These are disagreement diagnostics, not accuracy scores; pypdf is not ground truth. "
    "Page boundaries are preserved; token and character overlaps cannot establish correct Hebrew reading order "
    "or table structure. A dash marks the pypdf reference itself, or a run without pypdf output to compare with."
)
LIMITS = [
    "- Each row describes this corpus and machine, with warm caches and a single sequential worker.",
    "- p95 is an interpolated descriptive statistic; small samples do not establish a service latency SLO.",
    "- Fast output with missing/empty pages, unstable text or extraction failures is not an acceptable replacement.",
    "- Inspect Hebrew, numbers, mixed-direction text and lab-table associations locally before adopting another"
    " extractor.",
    "- JSON includes raw samples, setup/extraction phase timings, per-page timings and per-page agreement"
    " diagnostics.",
    "- Rust reports total only; native parse/extract phases are not separately instrumented.",
    "- Open timing measures only the constructor. The extraction phase also includes lazy page traversal and"
    " cleanup; this split is not a parser/extractor profile.",
]


def row(*cells: object) -> str:
    return f"| {' | '.join(map(str, cells))} |"


def timing_row(summary: dict) -> str:
    timing = summary["total_ms"]
    median, p95 = (f"{timing['median']:.3f}", f"{timing['p95']:.3f}") if timing else ("-", "-")
    speedup = f"{summary['speedup_vs_pypdf']:.2f}x" if "speedup_vs_pypdf" in summary else "-"
    pages = summary["text"]["pages"] if "text" in summary else "-"
    return row(summary["document"], summary["backend"], pages, median, p95, speedup,
               summary["errors"], summary["output_stable"])


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 1.0


def agreement_row(summary: dict) -> str:
    matching = token_f1 = ordered = "-"
    if agreement := summary["agreement_with_pypdf"]:
        pages = agreement["per_page"]
        matching = f"{agreement['normalized_matching_pages']}/{len(pages)}"
        token_f1 = f"{mean([page['token_overlap']['f1'] for page in pages]):.3f}"
        ordered = f"{mean([page['ordered_token_similarity'] for page in pages]):.3f}"
    text = summary["text"]
    return row(summary["document"], summary["backend"], matching, token_f1, ordered,
               text["hebrew_characters"], text["replacement_characters"], text["nonempty_pages"])


def markdown(report: dict) -> str:
    config, summaries = report["config"], report["summaries"]
    lines = [
        "# PDF extraction benchmark", "", f"Run: {report['created_utc']}", "",
        f"{config['repeats']} measured repetitions after {config['warmups']} warmups per document/backend.",
        f"Warmup failures: {len(report['warmup_errors'])}.",
        "Payloads preloaded; fresh parsing, extraction and cleanup timed."
        " Imports, disk reads, GC collection and comparisons excluded.",
        "",
        "| Document | Backend | Pages | Median ms | p95 ms | Speedup | Failures | Stable text |",
        "|---|---|---:|---:|---:|---:|---:|---|",
        *map(timing_row, summaries),
        "", "## Text agreement with pypdf", "", AGREEMENT_NOTE, "",
        "| Document | Backend | Normalized matching pages | Mean token F1 | Mean ordered token similarity"
        " | Hebrew chars | Replacement chars | Nonempty pages |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
        *(agreement_row(summary) for summary in summaries if "text" in summary),
        "", "## Interpretation limits", "", *LIMITS,
        "", "## Environment", "", f"- Platform: {report['environment']['platform']}",
        f"- Python: {report['environment']['python'].splitlines()[0]}",
        f"- Backends: {json.dumps(report['backends'], sort_keys=True)}",
        f"- Engines: {json.dumps(report['backend_details'], sort_keys=True)}", "",
    ]
    return "\n".join(lines)


def write_report(report: dict, output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    (output / "benchmark.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (output / "report.md").write_text(markdown(report), encoding="utf-8")
    with (output / "samples.csv").open("w", encoding="utf-8", newline="") as stream:
        fields = ["document", "backend", "run", "status", "total_ms", "open_ms", "extract_ms", "error_type"]
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(report["samples"])


def read_document(identifier: str, path: Path) -> Document:
    start = perf_counter_ns()
    payload = path.read_bytes()
    return Document(identifier, path.name, payload, elapsed_ms(start, perf_counter_ns()))


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark fresh in-memory PDF text extraction; no text saved.")
    parser.add_argument("pdfs", type=Path, nargs="*")
    parser.add_argument("--manifest", type=Path,
                        help="JSON object with files: [{id, path}]; relative paths resolve from manifest")
    parser.add_argument("--backends", nargs="+", choices=list(BACKENDS), default=["pypdf"])
    parser.add_argument("--repeats", type=int, default=10)
    parser.add_argument("--warmups", type=int, default=2)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", type=Path, default=Path("results/latest"))
    args = parser.parse_args()
    try:
        specs = read_manifest(args.manifest) if args.manifest else []
        specs += [(f"file-{number:02d}", path.expanduser()) for number, path in enumerate(args.pdfs, 1)]
        documents = [read_document(identifier, path) for identifier, path in specs]
        backends = [load_backend(name) for name in args.backends]
    except (OSError, ValueError, KeyError, TypeError, ImportError) as exc:
        parser.exit(2, f"Setup failed ({type(exc).__name__}): {exc}\n")
    try:
        report = run(documents, backends, repeats=args.repeats, warmups=args.warmups,
                     seed=args.seed, progress=lambda s: print(s, file=sys.stderr, flush=True))
    except ValueError as exc:  # run() validates the counts and the uniqueness of ids and backends.
        parser.error(str(exc))
    write_report(report, args.output)
    print(f"Report: {args.output / 'report.md'}")
    # Failed extractions are explicit in both reports and process status.
    return 1 if report["warmup_errors"] or any(s["errors"] for s in report["summaries"]) else 0
