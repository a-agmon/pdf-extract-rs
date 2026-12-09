#!/usr/bin/env python3
"""Rebuild dependency notices from the locked, locally cached Cargo sources.

Run `cargo fetch --manifest-path rust/Cargo.toml --locked` first if needed.
This command itself works offline and never reads the PDF benchmark corpus.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


PROJECT = Path(__file__).resolve().parents[1]
DESTINATION = PROJECT / "THIRD_PARTY_NOTICES.txt"
METADATA_ONLY = {"adobe-cmap-parser", "pdf-extract", "type1-encoding-parser"}


def generate() -> str:
    metadata = json.loads(subprocess.check_output([
        "cargo", "metadata", "--manifest-path", str(PROJECT / "Cargo.toml"),
        "--locked", "--offline", "--format-version=1",
    ]))
    packages = sorted(
        (package for package in metadata["packages"] if package["source"] is not None),
        key=lambda package: (package["name"], package["version"]),
    )
    lock_hash = hashlib.sha256((PROJECT / "Cargo.lock").read_bytes()).hexdigest()
    parts = [
        "THIRD-PARTY NOTICES FOR pdf-extract-rs\n",
        "\nThis file attributes the complete locked Cargo dependency graph, including\n"
        "build-time and target-specific crates. A given wheel may use only a subset.\n"
        "License choices below prefer MIT where offered; additional conjunctive\n"
        "BSD/Unicode terms and copyright notices are retained. Original notices\n"
        "are reproduced verbatim from the published crate sources. The original\n"
        "dual-license expression is recorded even when MIT is selected.\n"
        "\nThree MIT-only crates have no standalone license/copyright file in their\n"
        "published source or primary repository. Their entries preserve the Cargo\n"
        "manifest attribution and source links, and reference the shared MIT\n"
        "permission/disclaimer text below. No copyright notice is invented.\n"
        "\nRegenerate with: python rust/tools/generate_notices.py\n"
        "Verify with: python rust/tools/generate_notices.py --check\n",
        f"\nCargo.lock SHA-256: {lock_hash}\nDependency entries: {len(packages)}\n",
    ]
    for package in packages:
        name, version = package["name"], package["version"]
        declared = package["license"] or "Unspecified"
        directory = Path(package["manifest_path"]).parent
        source_url = f"https://docs.rs/crate/{name}/{version}/source/"
        parts.extend([
            "\n" + "=" * 78 + "\n",
            f"COMPONENT: {name} {version}\n",
            f"Declared license: {declared}\n",
        ])
        if "MIT" in declared:
            selected = "MIT"
            if "AND BSD-3-Clause" in declared:
                selected += " AND BSD-3-Clause"
            if "AND Unicode-3.0" in declared:
                selected += " AND Unicode-3.0"
        else:
            selected = declared
        parts.extend([
            f"Selected license: {selected}\n",
            f"Published source: {source_url}\n",
            f"Repository: {package['repository'] or '(not specified)'}\n",
        ])
        if package["authors"]:
            parts.append("Manifest authors: " + "; ".join(package["authors"]) + "\n")

        files = sorted(
            (path for path in directory.iterdir() if path.is_file()),
            key=lambda path: path.name,
        )
        supplemental = [
            path for path in files
            if path.name.lower().startswith(("copyright", "notice"))
        ]
        if name == "r-efi":
            # AUTHORS contains the permission text and exact upstream copyrights.
            text = (directory / "AUTHORS").read_text(encoding="utf-8")
            license_text = text.split("AUTHORS-MIT:\n", 1)[1].split("AUTHORS-ASL:\n", 1)[0]
            attribution = "COPYRIGHT:" + text.split("COPYRIGHT:", 1)[1]
            parts.append("\n--- AUTHORS: MIT section and copyright/author attribution ---\n")
            parts.extend([license_text, "\n", attribution])
            continue

        if "MIT" in selected:
            selected_files = [
                path for path in files
                if path.name.lower().startswith(("license-mit", "licence-mit"))
            ]
            if not selected_files:
                selected_files = [
                    path for path in files
                    if path.name.lower() in {"license", "license.md", "license.txt"}
                ]
            # Some packages put additional copyright text in a generic LICENSE.
            for path in files:
                if path.name.lower() == "license" and path not in selected_files:
                    selected_files.append(path)
            if "BSD-3-Clause" in selected:
                selected_files.append(directory / "LICENSE-WHATWG")
            if "Unicode-3.0" in selected:
                selected_files.append(directory / "LICENSE-UNICODE")
        elif selected in {"Apache-2.0 WITH LLVM-exception", "Zlib"}:
            selected_files = [directory / "LICENSE"]
        else:
            raise RuntimeError(f"Unreviewed dependency license: {name} {declared}")

        if not selected_files:
            if name not in METADATA_ONLY or declared != "MIT":
                raise RuntimeError(f"No reviewed license text for {name} {version}")
            parts.append(
                "License evidence: Cargo.toml declares MIT; no standalone license file\n"
                "is provided in the published source or primary upstream repository.\n"
                f"Versioned manifest: {source_url}Cargo.toml.orig\n"
                f"Primary manifest: {package['repository']}/blob/master/Cargo.toml\n"
                "Applicable MIT permission/disclaimer text is reproduced in the shared\n"
                "MIT section at the end of this notice bundle. Manifest authors above\n"
                "are attribution from the package, not an inferred copyright notice.\n"
            )
            continue

        included: set[str] = set()
        for path in selected_files + supplemental:
            text = path.read_text(encoding="utf-8")
            if text in included:
                continue
            included.add(text)
            parts.extend([f"\n--- {path.name} ---\n", text])
            if not text.endswith("\n"):
                parts.append("\n")

    parts.extend([
        "\n" + "=" * 78 + "\n",
        "SHARED MIT PERMISSION AND DISCLAIMER FOR METADATA-ONLY MIT ENTRIES\n",
        "License reference: https://spdx.org/licenses/MIT.html\n",
        "The respective manifest attribution and source links are in each entry.\n\n",
        "Permission" + (PROJECT / "LICENSE").read_text(encoding="utf-8").split("Permission", 1)[1],
    ])
    output = "".join(parts)
    for forbidden in ("/Users/", "/Downloads/", "file://", "/private/"):
        if forbidden in output:
            raise RuntimeError("Notice output unexpectedly contains a local path")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if notices need regeneration")
    arguments = parser.parse_args()
    expected = generate()
    if arguments.check:
        if not DESTINATION.exists() or DESTINATION.read_text(encoding="utf-8") != expected:
            print("Dependency notices need regeneration", file=sys.stderr)
            return 1
        print("Dependency notices match Cargo.lock and cached license texts")
    else:
        DESTINATION.write_text(expected, encoding="utf-8")
        print(f"Wrote THIRD_PARTY_NOTICES.txt ({len(expected.encode('utf-8'))} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
