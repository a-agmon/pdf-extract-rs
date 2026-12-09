"""Compare two installed Rust wheels on generated PDFs; no private files are inputs."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import statistics
import subprocess
import tempfile

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

WORKER = '''
import gc, hashlib, json, platform, sys
from pathlib import Path
from time import perf_counter_ns
import pdf_extract_rs
payload = Path(sys.argv[1]).read_bytes()
repeats, warmups = int(sys.argv[2]), int(sys.argv[3])
durations, hashes, counts = [], set(), set()
for index in range(warmups + repeats):
    gc.collect()
    start = perf_counter_ns()
    pages = pdf_extract_rs.extract_pages(payload)
    end = perf_counter_ns()
    if index >= warmups:
        durations.append((end - start) / 1e6)
        hashes.add(hashlib.sha256(json.dumps(pages, ensure_ascii=False).encode()).hexdigest())
        counts.add(len(pages))
if not pdf_extract_rs.__release_build__:
    raise SystemExit("Refusing to benchmark a debug build")
print(json.dumps({"samples_ms": durations, "text_hashes": sorted(hashes), "page_counts": sorted(counts),
                  "version": pdf_extract_rs.__version__, "engine": pdf_extract_rs.__backend__,
                  "python": platform.python_version(), "machine": platform.machine()}))
'''


def generate_pdf(path: Path, pages: int) -> None:
    writer = PdfWriter()
    font = writer._add_object(DictionaryObject({
        NameObject('/Type'): NameObject('/Font'),
        NameObject('/Subtype'): NameObject('/Type1'),
        NameObject('/BaseFont'): NameObject('/Helvetica'),
    }))
    resources = writer._add_object(DictionaryObject({
        NameObject('/Font'): DictionaryObject({NameObject('/F1'): font}),
    }))
    for page_number in range(1, pages + 1):
        page = writer.add_blank_page(width=595, height=842)
        page[NameObject('/Resources')] = resources
        stream = DecodedStreamObject()
        stream.set_data(f'BT /F1 12 Tf 40 700 Td (Synthetic page {page_number:04d}) Tj ET'.encode())
        page[NameObject('/Contents')] = writer._add_object(stream)
    with path.open('wb') as output:
        writer.write(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--before-python', type=Path, required=True)
    parser.add_argument('--after-python', type=Path, required=True)
    parser.add_argument('--before-ref', required=True)
    parser.add_argument('--after-ref', required=True)
    parser.add_argument('--pages', type=int, nargs='+', default=[5, 200, 3000])
    parser.add_argument('--repeats', type=int, default=5)
    parser.add_argument('--warmups', type=int, default=1)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--output', type=Path, default=Path('benchmarks/scaling.json'))
    args = parser.parse_args()
    if args.repeats < 1 or args.warmups < 0 or not args.pages or any(pages < 1 for pages in args.pages):
        parser.error('repeats/pages must be positive and warmups nonnegative')
    if len(set(args.pages)) != len(args.pages):
        parser.error('page counts must be unique')
    results = {}
    with tempfile.TemporaryDirectory(prefix='pdf-extract-scaling-') as folder:
        paths = {pages: Path(folder) / f'{pages}.pdf' for pages in args.pages}
        for pages, path in paths.items():
            generate_pdf(path, pages)
        jobs = [(pages, name, python) for pages in args.pages for name, python in
                [('before', args.before_python), ('after', args.after_python)]]
        random.Random(args.seed).shuffle(jobs)
        for pages, name, python in jobs:
            process = subprocess.run([str(python.absolute()), '-I', '-c', WORKER, str(paths[pages]),
                                      str(args.repeats), str(args.warmups)],
                                     check=True, text=True, capture_output=True)
            result = json.loads(process.stdout)
            if result['page_counts'] != [pages] or len(result['text_hashes']) != 1:
                raise SystemExit('Missing pages or unstable extraction output')
            result['median_ms'] = statistics.median(result['samples_ms'])
            results[pages, name] = result
            print(f'{pages} pages / {name}: {result["median_ms"]:.3f} ms', flush=True)
    rows = []
    for pages in args.pages:
        before, after = results[pages, 'before'], results[pages, 'after']
        if before['text_hashes'] != after['text_hashes']:
            raise SystemExit(f'Output changed for the {pages}-page synthetic PDF')
        rows.append({'pages': pages, 'before': before, 'after': after,
                     'speedup': before['median_ms'] / after['median_ms'], 'identical_output': True})
    report = {'description': 'Generated ASCII PDFs only; fresh parsing of preloaded bytes in isolated workers.',
              'created_utc': datetime.now(timezone.utc).isoformat(),
              'repeats': args.repeats, 'warmups': args.warmups, 'seed': args.seed,
              'before_ref': args.before_ref, 'after_ref': args.after_ref, 'documents': rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(args.output)


if __name__ == '__main__':
    main()
