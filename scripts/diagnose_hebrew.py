"""Compare Hebrew word direction without printing or persisting document text."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

from pdf_bench.backends import load_backend
from pdf_bench.quality import overlap


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    backends = {name: load_backend(name) for name in ["pypdf", "pdfium", "rust"]}
    rows = []
    for item in json.loads(args.manifest.read_text(encoding="utf-8"))["files"]:
        path = Path(item["path"]).expanduser()
        if not path.is_absolute():
            path = args.manifest.parent / path
        payload = path.read_bytes()
        texts = {name: backend.extract(payload).pages for name, backend in backends.items()}
        tokens = lambda pages: Counter(re.findall(r"[\u0590-\u05ff]{2,}", "\n".join(pages)))
        baseline = tokens(texts["pypdf"])
        for name in ["pdfium", "rust"]:
            candidate = tokens(texts[name])
            reversed_tokens = Counter({word[::-1]: n for word, n in candidate.items()})
            rows.append({"document": item["id"], "backend": name,
                         "hebrew_token_f1": overlap(baseline, candidate)["f1"],
                         "reversed_hebrew_token_f1": overlap(baseline, reversed_tokens)["f1"]})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    print(f"Diagnostics: {args.output}")


if __name__ == "__main__":
    main()
