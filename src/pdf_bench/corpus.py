"""Corpus manifests: a JSON object with files: [{id, path}]."""

import json
from pathlib import Path


def read_manifest(manifest: Path) -> list[tuple[str, Path]]:
    """Return (id, path) pairs; relative paths resolve from the manifest's directory."""
    specs = []
    for item in json.loads(manifest.read_text(encoding="utf-8"))["files"]:
        identifier = item["id"]
        if not isinstance(identifier, str) or not identifier:
            raise ValueError("every document id must be a nonempty string")
        # Joining onto an absolute path returns that path unchanged.
        specs.append((identifier, manifest.parent / Path(item["path"]).expanduser()))
    return specs
