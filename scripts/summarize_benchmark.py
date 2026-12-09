"""Reduce a benchmark.json to the public timing summary: no filenames, fingerprints or text."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
from string import ascii_uppercase

BACKENDS = ('pypdf', 'pdfium', 'rust')


def document_label(index: int) -> str:
    """Use anonymous Excel-style letters, preserving the original PDF A–F labels."""
    letters = []
    number = index + 1
    while number:
        number, remainder = divmod(number - 1, len(ascii_uppercase))
        letters.append(ascii_uppercase[remainder])
    return f"PDF {''.join(reversed(letters))}"


def public_summary(report: dict) -> dict:
    """Export only complete, successful three-engine timings and public metadata."""
    rows = report['summaries']
    if report['warmup_errors'] or any(row['errors'] for row in rows):
        raise ValueError('Refusing to summarize a run with failed extractions')
    if not rows or set(report['backends']) != set(BACKENDS):
        raise ValueError('A summary requires results from pypdf, pdfium and rust')
    repeats = report['config']['repeats']
    by_document = defaultdict(dict)
    for row in rows:
        timing = row['total_ms']
        if (row['successes'] != repeats or timing.get('n') != repeats
                or any(not isinstance(timing.get(key), (int, float))
                       or not math.isfinite(timing[key]) or timing[key] <= 0
                       for key in ('median', 'p95'))):
            raise ValueError('Refusing to summarize incomplete or invalid timing statistics')
        document_rows = by_document[row['document']]
        if row['backend'] in document_rows:
            raise ValueError('Refusing to summarize duplicate document/backend rows')
        document_rows[row['backend']] = row
    for document_rows in by_document.values():
        if set(document_rows) != set(BACKENDS):
            raise ValueError('Every document requires results from pypdf, pdfium and rust')
        page_counts = [row['text']['pages'] for row in document_rows.values()]
        if len(set(page_counts)) != 1:
            raise ValueError('Refusing to summarize engines with different page counts')
    documents = [
        {'id': document_label(index),
         'pages': rows['pypdf']['text']['pages'],
         'median_ms': {backend: rows[backend]['total_ms']['median'] for backend in BACKENDS},
         'p95_ms': {backend: rows[backend]['total_ms']['p95'] for backend in BACKENDS}}
        for index, rows in enumerate(by_document.values())
    ]
    environment, config = report['environment'], report['config']
    return {
        'description': 'Anonymized timing summary; contains no PDFs, filenames, fingerprints or extracted text.',
        'date': report['created_utc'][:10],
        'python': environment['python'].split()[0],
        'platform': f"{environment['platform'].split('-')[0]} {environment['machine']}",
        'repeats': repeats, 'warmups': config['warmups'], 'seed': config['seed'],
        'versions': {backend: report['backends'][backend] for backend in BACKENDS},
        'rust_engine': report['backend_details']['rust']['engine'],
        'documents': documents,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, default=Path('results/latest/benchmark.json'))
    parser.add_argument('--output', type=Path, default=Path('benchmarks/summary.json'))
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding='utf-8'))
    try:
        summary = public_summary(report)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
    print(args.output)


if __name__ == '__main__':
    main()
