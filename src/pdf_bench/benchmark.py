from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
import gc
import hashlib
import platform
import random
import statistics
import sys

from .backends import Backend
from .quality import compare, counts, fingerprint

BASELINE = "pypdf"


@dataclass
class Document:
    id: str
    filename: str
    payload: bytes
    read_ms: float


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def stats(values: list[float]) -> dict:
    if not values:
        return {}
    return {"n": len(values), "median": statistics.median(values),
            "mean": statistics.mean(values), "min": min(values), "max": max(values),
            "p95": percentile(values, .95),
            "stdev": statistics.stdev(values) if len(values) > 1 else 0.0}


def measure(jobs: list[tuple[Document, Backend]], *, repeats: int, warmups: int, seed: int,
            progress: Callable[[str], None]) -> tuple[list[dict], list[dict], dict]:
    """Run every job once per round in a seeded shuffle; warmup rounds keep only their errors."""
    rng = random.Random(seed)
    samples, warmup_errors, outputs = [], [], {}
    for phase, rounds in [("warmup", warmups), ("run", repeats)]:
        for round_number in range(1, rounds + 1):
            order = jobs.copy()
            rng.shuffle(order)
            for doc, backend in order:
                progress(f"{phase} {round_number}/{rounds}: {doc.id} / {backend.name}")
                sample = {"document": doc.id, "backend": backend.name, "run": round_number}
                gc.collect()  # Outside timing; cyclic GC remains enabled during extraction.
                try:
                    extraction = backend.extract(doc.payload)
                except Exception as exc:
                    # PDF exception messages may include document text. Persist only type.
                    sample.update(status="error", error_type=type(exc).__name__)
                    progress(f"ERROR: {doc.id} / {backend.name}: {type(exc).__name__}")
                    (warmup_errors if phase == "warmup" else samples).append(sample)
                    continue
                if phase == "run":
                    outputs.setdefault((doc.id, backend.name), extraction.pages)
                    sample.update(status="ok", total_ms=extraction.total_ms,
                                  open_ms=extraction.open_ms, extract_ms=extraction.extract_ms,
                                  page_ms=extraction.page_ms, text_sha256=fingerprint(extraction.pages))
                    samples.append(sample)
    return samples, warmup_errors, outputs


def summarize(jobs: list[tuple[Document, Backend]], samples: list[dict], outputs: dict) -> list[dict]:
    """Aggregate samples per job; outputs hold the first successful page list of each job."""
    rows = defaultdict(list)
    for sample in samples:
        rows[sample["document"], sample["backend"]].append(sample)
    summaries = {}
    for doc, backend in jobs:
        key = (doc.id, backend.name)
        good = [s for s in rows[key] if s["status"] == "ok"]
        summary = {"document": doc.id, "backend": backend.name,
                   "successes": len(good), "errors": len(rows[key]) - len(good),
                   "total_ms": stats([s["total_ms"] for s in good]),
                   "open_ms": stats([s["open_ms"] for s in good if s["open_ms"] is not None]),
                   "extract_ms": stats([s["extract_ms"] for s in good if s["extract_ms"] is not None]),
                   "output_stable": len({s["text_sha256"] for s in good}) == 1 if good else None}
        if good:
            summary["text"] = counts(outputs[key])
            reference = outputs.get((doc.id, BASELINE))
            comparable = reference is not None and backend.name != BASELINE
            summary["agreement_with_pypdf"] = compare(reference, outputs[key]) if comparable else None
        summaries[key] = summary
    for (document, _), summary in summaries.items():
        baseline = summaries.get((document, BASELINE))
        if baseline and baseline["total_ms"] and summary["total_ms"]:
            summary["speedup_vs_pypdf"] = baseline["total_ms"]["median"] / summary["total_ms"]["median"]
    return list(summaries.values())


def run(documents: list[Document], backends: list[Backend], *, repeats: int = 10,
        warmups: int = 2, seed: int = 42,
        progress: Callable[[str], None] = lambda _: None) -> dict:
    if repeats < 1 or warmups < 0:
        raise ValueError("repeats must be positive and warmups nonnegative")
    if not documents or not backends:
        raise ValueError("at least one document and backend are required")
    if len({d.id for d in documents}) != len(documents):
        raise ValueError("document IDs must be unique")
    if len({b.name for b in backends}) != len(backends):
        raise ValueError("backend names must be unique")
    jobs = [(d, b) for d in documents for b in backends]
    samples, warmup_errors, outputs = measure(jobs, repeats=repeats, warmups=warmups, seed=seed, progress=progress)
    return {
        "schema_version": 1, "created_utc": datetime.now(timezone.utc).isoformat(),
        "environment": {"python": sys.version, "platform": platform.platform(),
                        "machine": platform.machine(), "processor": platform.processor()},
        "config": {"repeats": repeats, "warmups": warmups, "seed": seed,
                   "disk_io_timed": False, "imports_timed": False,
                   "fresh_document_each_call": True, "gc_enabled": gc.isenabled(),
                   "cleanup_included": True, "order": "seeded shuffle of document/backend pairs each round"},
        "backends": {b.name: b.version for b in backends},
        "backend_details": {b.name: b.details for b in backends},
        "documents": [{"id": d.id, "filename": d.filename, "bytes": len(d.payload),
                       "sha256": hashlib.sha256(d.payload).hexdigest(), "read_ms": d.read_ms} for d in documents],
        "warmup_errors": warmup_errors, "summaries": summarize(jobs, samples, outputs), "samples": samples,
    }
