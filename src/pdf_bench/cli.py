import argparse
import csv
import json
from pathlib import Path
import sys
from time import perf_counter_ns

from .backends import load_backend
from .benchmark import Document, run


def markdown(report: dict) -> str:
    lines = ["# PDF extraction benchmark", "", f"Run: {report['created_utc']}", "",
             f"{report['config']['repeats']} measured repetitions after {report['config']['warmups']} warmups per document/backend.",
             f"Warmup failures: {len(report['warmup_errors'])}.",
             "Payloads preloaded; fresh parsing, extraction and cleanup timed. Imports, disk reads, GC collection and comparisons excluded.",
             "", "| Document | Backend | Pages | Median ms | p95 ms | Speedup | Failures | Stable text |", 
             "|---|---|---:|---:|---:|---:|---:|---|"]
    for s in report["summaries"]:
        t = s["total_ms"]
        number = lambda key: f"{t[key]:.3f}" if t else "-"
        speed = f"{s['speedup_vs_pypdf']:.2f}x" if "speedup_vs_pypdf" in s else "-"
        lines.append(f"| {s['document']} | {s['backend']} | {s.get('text', {}).get('pages', '-')} | {number('median')} | {number('p95')} | {speed} | {s['errors']} | {s['output_stable']} |")
    lines += ["", "## Text agreement with pypdf", "",
              "These compare the first successful measured output per backend, not every repetition. Stability is checked across all successful measured outputs. These are disagreement diagnostics, not accuracy scores; pypdf is not ground truth. Page boundaries are preserved; token and character overlaps cannot establish correct Hebrew reading order or table structure.", "",
              "| Document | Backend | Normalized matching pages | Mean token F1 | Mean ordered token similarity | Hebrew chars | Replacement chars | Nonempty pages |", 
              "|---|---|---:|---:|---:|---:|---:|---:|"]
    for s in report["summaries"]:
        q = s.get("agreement_with_pypdf")
        if not q:
            continue
        pages = q["per_page"]
        average = lambda key: sum(key(p) for p in pages) / len(pages) if pages else 1.0
        c = s["text"]
        lines.append(f"| {s['document']} | {s['backend']} | {q['normalized_matching_pages']}/{len(pages)} | {average(lambda p: p['token_overlap']['f1']):.3f} | {average(lambda p: p['ordered_token_similarity']):.3f} | {c['hebrew_characters']} | {c['replacement_characters']} | {c['nonempty_pages']} |")
    lines += ["", "## Interpretation limits", "",
              "- Each row describes this corpus and machine, with warm caches and a single sequential worker.",
              "- p95 is an interpolated descriptive statistic; small samples do not establish a service latency SLO.",
              "- Fast output with missing/empty pages, unstable text or extraction failures is not an acceptable replacement.",
              "- Inspect Hebrew, numbers, mixed-direction text and lab-table associations locally before adopting another extractor.",
              "- JSON includes raw samples, setup/extraction phase timings, per-page timings and per-page agreement diagnostics.",
              "- Rust reports total only; native parse/extract phases are not separately instrumented.",
              "- Open timing measures only the constructor. The extraction phase also includes lazy page traversal and cleanup; this split is not a parser/extractor profile.",
              "", "## Environment", "", f"- Platform: {report['environment']['platform']}",
              f"- Python: {report['environment']['python'].splitlines()[0]}",
              f"- Backends: {json.dumps(report['backends'], sort_keys=True)}",
              f"- Engines: {json.dumps(report.get('backend_details', {}), sort_keys=True)}", ""]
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


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark fresh in-memory PDF text extraction; no text saved.")
    parser.add_argument("pdfs", type=Path, nargs="*")
    parser.add_argument("--manifest", type=Path, help="JSON object with files: [{id, path}]; relative paths resolve from manifest")
    parser.add_argument("--backends", nargs="+", choices=["pypdf", "pdfium", "rust"], default=["pypdf"])
    parser.add_argument("--repeats", type=int, default=10)
    parser.add_argument("--warmups", type=int, default=2)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", type=Path, default=Path("results/latest"))
    args = parser.parse_args()
    if args.repeats < 1 or args.warmups < 0:
        parser.error("--repeats must be positive and --warmups nonnegative")
    if len(set(args.backends)) != len(args.backends):
        parser.error("--backends must be unique")
    specs = []
    try:
        if args.manifest:
            raw = json.loads(args.manifest.read_text(encoding="utf-8"))
            for item in raw["files"]:
                path = Path(item["path"]).expanduser()
                specs.append((item["id"], path if path.is_absolute() else args.manifest.parent / path))
        specs.extend((f"file-{i + 1:02d}", path.expanduser()) for i, path in enumerate(args.pdfs))
        if not specs:
            parser.error("provide PDF paths or --manifest")
        documents = []
        for identifier, path in specs:
            if not isinstance(identifier, str) or not identifier:
                parser.error("every document id must be a nonempty string")
            start = perf_counter_ns()
            payload = path.read_bytes()
            documents.append(Document(identifier, path.name, payload, (perf_counter_ns() - start) / 1e6))
        backends = [load_backend(name) for name in args.backends]
        report = run(documents, backends, repeats=args.repeats, warmups=args.warmups,
                     seed=args.seed, progress=lambda s: print(s, file=sys.stderr, flush=True))
        write_report(report, args.output)
    except (OSError, ValueError, KeyError, TypeError, ImportError) as exc:
        parser.exit(2, f"Setup failed ({type(exc).__name__}): {exc}\n")
    print(f"Report: {args.output / 'report.md'}")
    # Failed extractions are explicit in both reports and process status.
    return 1 if report["warmup_errors"] or any(s["errors"] for s in report["summaries"]) else 0
