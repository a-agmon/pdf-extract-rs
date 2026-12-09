"""Validate a release tag against the package metadata (Python 3.11+)."""
import os
from pathlib import Path
import subprocess
import tomllib


def main():
    root = Path(__file__).resolve().parents[1]
    project = tomllib.loads((root / 'rust/pyproject.toml').read_text())['project']
    cargo = tomllib.loads((root / 'rust/Cargo.toml').read_text())['package']
    version = project['version']
    tag = os.environ['RELEASE_TAG']
    if tag != f'v{version}' or cargo['version'] != version:
        raise SystemExit('Tag, Python package version and Cargo version must agree')
    sha = subprocess.check_output(['git', 'rev-parse', f'refs/tags/{tag}^{{commit}}'], cwd=root, text=True).strip()
    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip()
    if sha != head:
        raise SystemExit('Checkout does not match the requested tag')
    print(f'Validated {tag} at {sha}')
    if output := os.environ.get('GITHUB_OUTPUT'):
        with open(output, 'a', encoding='utf-8') as stream:
            stream.write(f'sha={sha}\nversion={version}\n')


if __name__ == '__main__':
    main()
