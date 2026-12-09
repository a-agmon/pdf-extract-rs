"""Measure Hebrew normalization locally; write anonymous metrics, never extracted text."""
import argparse
from collections import Counter
from io import BytesIO
import json
from pathlib import Path
import re

from pypdf import PdfReader
import pdf_extract_rs as rs

from pdf_bench.backends import Backend, Extraction, load_backend
from pdf_bench.benchmark import Document, run
from pdf_bench.corpus import read_manifest
from pdf_bench.quality import compare, counts, overlap
from time import perf_counter_ns


def tokens(pages, pattern):
    return re.findall(pattern, '\n'.join(pages))


def words(pages):
    return Counter(tokens(pages, r'[\u0590-\u05ff]{2,}'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=Path('results/rtl-normalization.json'))
    parser.add_argument('--repeats', type=int, default=20)
    parser.add_argument('--warmups', type=int, default=3)
    args = parser.parse_args()
    if args.repeats < 1 or args.warmups < 0:
        parser.error('repeats must be positive and warmups nonnegative')
    if not rs.__release_build__:
        parser.error('use an optimized release wheel for performance measurements')
    documents, diagnostics = [], []
    for index, (_, path) in enumerate(read_manifest(args.manifest), 1):
        payload = path.read_bytes()
        identifier = f'PDF {index}'
        documents.append(Document(identifier, identifier, payload, 0))
        reference = [page.extract_text() for page in PdfReader(BytesIO(payload)).pages]
        raw = rs.extract_pages(payload)
        normalized = rs.extract_pages(payload, rtl_mode='normalize')
        if len(reference) != len(raw) or len(raw) != len(normalized):
            raise SystemExit('Page counts changed')
        if (tokens(raw, r'\d+(?:[./:\-]\d+)*') != tokens(normalized, r'\d+(?:[./:\-]\d+)*')
                or tokens(raw, r'[A-Za-z]+') != tokens(normalized, r'[A-Za-z]+')):
            raise SystemExit('English or numeric sequence changed')
        if Counter(''.join(raw)) != Counter(''.join(normalized)):
            raise SystemExit('Character counts changed; inspect locally before exporting measurements')
        modes = {}
        for mode, pages in [('preserve', raw), ('normalize', normalized)]:
            agreement = compare(reference, pages)['per_page']
            modes[mode] = {
                'hebrew_token_f1_vs_pypdf': overlap(words(reference), words(pages))['f1'],
                'mean_ordered_token_similarity': sum(p['ordered_token_similarity'] for p in agreement) / len(agreement),
            }
        diagnostics.append({'document': identifier, 'pages': len(raw), 'agreement': modes,
                            'english_sequence_unchanged': True, 'numeric_sequence_unchanged': True,
                            'character_counts_unchanged': True, 'hebrew_characters': counts(raw)['hebrew_characters']})
    if not documents:
        parser.error('the corpus is empty')

    def backend(mode):
        def extract(payload):
            start = perf_counter_ns()
            pages = rs.extract_pages(payload, rtl_mode=mode)
            return Extraction(pages, (perf_counter_ns() - start) / 1e6)
        return Backend(mode, rs.__version__, extract, {'engine': rs.__backend__})

    report = run(documents, [load_backend('pypdf'), backend('preserve'), backend('normalize')], repeats=args.repeats,
                 warmups=args.warmups, seed=42)
    if report['warmup_errors'] or any(row['errors'] or not row['output_stable'] for row in report['summaries']):
        raise SystemExit('Extraction failed or output was unstable')
    # Deliberately do not export raw samples, hashes, filenames or caller IDs.
    timings = [{key: row[key] for key in ('document', 'backend', 'successes', 'total_ms')}
               for row in report['summaries']]
    output = {'description': 'Anonymous local-corpus diagnostics; pypdf agreement is not accuracy.',
              'engine': rs.__backend__, 'version': rs.__version__,
              'environment': {'python': report['environment']['python'].split()[0],
                              'platform': report['environment']['platform'].split('-')[0],
                              'machine': report['environment']['machine']},
              'repeats': args.repeats, 'warmups': args.warmups,
              'diagnostics': diagnostics, 'timings': timings}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2) + '\n', encoding='utf-8')
    print(args.output)


if __name__ == '__main__':
    main()
