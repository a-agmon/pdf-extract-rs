"""Validate a release tag, or a reference for build-only validation (Python 3.11+)."""
import argparse
import os
from pathlib import Path
import subprocess
import tomllib


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build-only', action='store_true', help='Allow branches or commits without publishing')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    # maturin takes the Python package version from Cargo.toml, so there is one version to check.
    version = tomllib.loads((root / 'rust/Cargo.toml').read_text())['package']['version']
    tag = os.environ['RELEASE_TAG']
    if not args.build_only and tag != f'v{version}':
        raise SystemExit(f'Tag {tag} does not match Cargo package version {version}')
    ref = tag if args.build_only else f'refs/tags/{tag}'
    try:
        sha = subprocess.check_output(
            ['git', 'rev-parse', '--verify', '--end-of-options', f'{ref}^{{commit}}'],
            cwd=root, text=True, stderr=subprocess.STDOUT,
        ).strip()
    except subprocess.CalledProcessError:
        raise SystemExit('Cannot resolve the requested Git reference') from None
    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip()
    if sha != head:
        kind = 'reference' if args.build_only else 'tag'
        raise SystemExit(f'Checkout does not match the requested {kind}')
    print(f'Validated {tag} at {sha}')
    if output := os.environ.get('GITHUB_OUTPUT'):
        with open(output, 'a', encoding='utf-8') as stream:
            stream.write(f'sha={sha}\nversion={version}\n')


if __name__ == '__main__':
    main()
