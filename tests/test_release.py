import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


pytestmark = pytest.mark.skipif(sys.version_info < (3, 11), reason='Release checker uses Python 3.11+ tomllib')
CHECKER = Path(__file__).resolve().parents[1] / 'scripts/check_release.py'


def git(root, *arguments):
    return subprocess.check_output(['git', *arguments], cwd=root, text=True, stderr=subprocess.STDOUT).strip()


@pytest.fixture
def release_repository(tmp_path):
    root = tmp_path / 'repository'
    (root / 'scripts').mkdir(parents=True)
    (root / 'rust').mkdir()
    shutil.copyfile(CHECKER, root / 'scripts/check_release.py')
    (root / 'rust/Cargo.toml').write_text('[package]\nname = "fixture"\nversion = "0.1.0"\n')
    git(root, 'init', '--initial-branch=main')
    git(root, 'config', 'user.name', 'Release Test')
    git(root, 'config', 'user.email', 'release-test@example.invalid')
    git(root, 'add', '.')
    git(root, '-c', 'commit.gpgsign=false', 'commit', '-m', 'Initial fixture')
    return root


def check(root, ref, *, build_only=False):
    output = root / 'outputs.txt'
    environment = {**os.environ, 'RELEASE_TAG': ref, 'GITHUB_OUTPUT': str(output)}
    command = [sys.executable, str(root / 'scripts/check_release.py')]
    if build_only:
        command.append('--build-only')
    result = subprocess.run(command, cwd=root, env=environment, text=True, capture_output=True, check=False)
    return result, output


def test_publishing_requires_the_matching_version_tag_and_writes_pinned_outputs(release_repository):
    root = release_repository
    git(root, 'tag', 'v0.1.0')
    result, output = check(root, 'v0.1.0')
    assert result.returncode == 0, result.stderr
    assert output.read_text() == f'sha={git(root, "rev-parse", "HEAD")}\nversion=0.1.0\n'


@pytest.mark.parametrize('ref', ['v0.2.0', 'main'])
def test_publishing_rejects_a_different_version_or_branch(release_repository, ref):
    result, output = check(release_repository, ref)
    assert result.returncode != 0
    assert 'does not match Cargo package version 0.1.0' in result.stderr
    assert not output.exists()


def test_publishing_rejects_a_checkout_different_from_the_version_tag(release_repository):
    root = release_repository
    git(root, 'tag', 'v0.1.0')
    git(root, '-c', 'commit.gpgsign=false', 'commit', '--allow-empty', '-m', 'Newer commit')
    result, output = check(root, 'v0.1.0')
    assert result.returncode != 0
    assert 'Checkout does not match the requested tag' in result.stderr
    assert not output.exists()


@pytest.mark.parametrize('use_commit', [False, True])
def test_build_only_accepts_main_or_a_commit_and_writes_the_same_pinned_outputs(release_repository, use_commit):
    root = release_repository
    sha = git(root, 'rev-parse', 'HEAD')
    result, output = check(root, sha if use_commit else 'main', build_only=True)
    assert result.returncode == 0, result.stderr
    assert output.read_text() == f'sha={sha}\nversion=0.1.0\n'


def test_build_only_still_rejects_a_reference_that_does_not_match_the_checkout(release_repository):
    root = release_repository
    previous = git(root, 'rev-parse', 'HEAD')
    git(root, '-c', 'commit.gpgsign=false', 'commit', '--allow-empty', '-m', 'Newer commit')
    result, output = check(root, previous, build_only=True)
    assert result.returncode != 0
    assert 'Checkout does not match the requested reference' in result.stderr
    assert not output.exists()


def test_build_only_rejects_an_unknown_reference_without_writing_outputs(release_repository):
    result, output = check(release_repository, 'missing-branch', build_only=True)
    assert result.returncode != 0
    assert 'Cannot resolve the requested Git reference' in result.stderr
    assert 'Traceback' not in result.stderr
    assert not output.exists()
