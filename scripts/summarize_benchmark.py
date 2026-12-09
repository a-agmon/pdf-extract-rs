"""Reduce a benchmark.json to the public timing summary: no filenames, fingerprints or text."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from string import ascii_uppercase


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, default=Path('results/latest/benchmark.json'))
    parser.add_argument('--output', type=Path, default=Path('benchmarks/summary.json'))
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding='utf-8'))
    if report['warmup_errors'] or any(row['errors'] for row in report['summaries']):
        raise SystemExit('Refusing to summarize a run with failed extractions')
    by_document = defaultdict(dict)
    for row in report['summaries']:
        by_document[row['document']][row['backend']] = row
    documents = [
        {'id': f'PDF {ascii_uppercase[index]}',  # Document ids can reveal filenames; publish letters only.
         'pages': next(iter(rows.values()))['text']['pages'],
         'median_ms': {backend: row['total_ms']['median'] for backend, row in rows.items()},
         'p95_ms': {backend: row['total_ms']['p95'] for backend, row in rows.items()}}
        for index, rows in enumerate(by_document.values())
    ]
    environment, config = report['environment'], report['config']
    summary = {
        'description': 'Anonymized timing summary; contains no PDFs, filenames, fingerprints or extracted text.',
        'date': report['created_utc'][:10],
        'python': environment['python'].split()[0],
        'platform': f"{environment['platform'].split('-')[0]} {environment['machine']}",
        'repeats': config['repeats'], 'warmups': config['warmups'], 'seed': config['seed'],
        'versions': report['backends'],
        'rust_engine': report['backend_details']['rust']['engine'],
        'documents': documents,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
    print(args.output)


if __name__ == '__main__':
    main()
