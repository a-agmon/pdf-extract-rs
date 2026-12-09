"""Compare Hebrew word direction without printing or persisting document text."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

from pdf_bench.backends import BACKENDS, load_backend
from pdf_bench.benchmark import BASELINE
from pdf_bench.corpus import read_manifest
from pdf_bench.quality import overlap


def hebrew_words(pages: list[str]) -> Counter:
    return Counter(re.findall(r"[֐-׿]{2,}", "\n".join(pages)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    backends = {name: load_backend(name) for name in BACKENDS}
    rows = []
    for identifier, path in read_manifest(args.manifest):
        payload = path.read_bytes()
        words = {name: hebrew_words(backend.extract(payload).pages) for name, backend in backends.items()}
        baseline = words.pop(BASELINE)
        for name, candidate in words.items():
            reversed_words = Counter({word[::-1]: n for word, n in candidate.items()})
            rows.append({"document": identifier, "backend": name,
                         "hebrew_token_f1": overlap(baseline, candidate)["f1"],
                         "reversed_hebrew_token_f1": overlap(baseline, reversed_words)["f1"]})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    print(f"Diagnostics: {args.output}")


if __name__ == "__main__":
    main()
