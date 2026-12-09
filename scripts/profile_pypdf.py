"""Profile one in-memory PDF after warmup; save function statistics, never text."""
import argparse
import cProfile
from io import BytesIO, StringIO
import json
from pathlib import Path
import pstats

from pypdf import PdfReader


def extract(payload):
    reader = PdfReader(BytesIO(payload))
    try:
        return [page.extract_text() for page in reader.pages]
    finally:
        reader.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    items = json.loads(args.manifest.read_text(encoding="utf-8"))["files"]
    item = next((item for item in items if item["id"] == args.id), None)
    if item is None:
        parser.error("document id not found")
    path = Path(item["path"]).expanduser()
    if not path.is_absolute():
        path = args.manifest.parent / path
    payload = path.read_bytes()
    for _ in range(2):
        extract(payload)
    profile = cProfile.Profile()
    profile.runcall(extract, payload)
    stream = StringIO()
    pstats.Stats(profile, stream=stream).strip_dirs().sort_stats("cumulative").print_stats(30)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(stream.getvalue(), encoding="utf-8")
    print(f"Profile: {args.output}")


if __name__ == "__main__":
    main()
