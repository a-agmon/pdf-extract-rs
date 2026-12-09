# Publishing pdf-extract-rs

The public repository is `a-agmon/pdf-extract-rs`. The Python distribution is `pdf-extract-rs`; the import is `pdf_extract_rs`. Publish the package in `rust/`, not the benchmark project at the repository root.

## Validate builds without publishing

Open Actions → **Publish Python library** → Run workflow. The defaults are reference **main** and destination **build-only**. This accepts a branch, commit or tag, pins the build jobs to its resolved commit, builds five wheels and an sdist, tests each wheel, and checks all distribution metadata with Twine. The artifacts remain available in the workflow run.

Build-only skips the entire publishing job: it does not enter a publishing environment or request an OIDC token. It requires no PyPI account setup and does not verify Trusted Publisher authentication. Actual uploads require a matching version tag and an explicit **testpypi** or **pypi** selection.

## One-time account setup

Create a PyPI account with two-factor authentication if you do not already have one. TestPyPI uses a separate account. Configure [pending Trusted Publishers](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/) before the first release. A pending publisher does not reserve a package name.

At [PyPI Publishing](https://pypi.org/manage/account/publishing/) enter:

| Field | Value |
|---|---|
| PyPI project name | `pdf-extract-rs` |
| Owner | `a-agmon` |
| Repository | `pdf-extract-rs` |
| Workflow filename | `publish.yml` |
| Environment | `pypi` |

Repeat at [TestPyPI Publishing](https://test.pypi.org/manage/account/publishing/) with the same values except environment **`testpypi`**.

The matching `pypi` and `testpypi` environments must exist in the repository's Settings → Environments. Each release is started manually for a specific version tag and package index. The workflow grants OIDC permission only to the publishing job. It does not need a long-lived PyPI token.

## Prepare a release

Set the version in `rust/Cargo.toml`. It is the only place: maturin reads the Python package version from Cargo, and so does the native module. Update `rust/Cargo.lock` with Cargo afterwards. The benchmark project has its own separate version.

Run validation and commit the release changes:

```sh
uv sync --locked --extra dev --extra native --extra rust
uv run --no-sync pytest -q
cargo test --manifest-path rust/Cargo.toml --locked
cargo fmt --manifest-path rust/Cargo.toml -- --check
cargo clippy --manifest-path rust/Cargo.toml --all-targets --locked -- -D warnings
```

Create a matching version tag after the checks pass:

```sh
git tag v0.1.0
git push origin v0.1.0
```

Tagging alone does not publish. Open Actions → **Publish Python library** → Run workflow. Use the default `main` workflow branch, replace the reference with `v0.1.0`, and explicitly choose **testpypi** first. Publishing accepts only an existing `v<version>` tag matching `rust/Cargo.toml`, rather than a branch or arbitrary commit. The workflow verifies that tag, fixes all build jobs to the same commit, builds five native wheels plus an sdist, runs the library tests against each wheel, and checks all distribution metadata before upload.

Wheel targets are Linux x86_64/aarch64 with manylinux2014 compatibility, macOS x86_64/aarch64, and Windows x86_64. Standard CPython 3.10+ uses the stable ABI; there is no free-threaded wheel target in this initial setup. Platform builds must pass in GitHub Actions before those wheels are considered validated.

Test the uploaded package in a clean environment:

```sh
python -m pip install --index-url https://test.pypi.org/simple/ pdf-extract-rs==0.1.0
python -c "from pdf_extract_rs import extract_pages, extract_text; print('Import OK')"
```

Inspect the source and wheel artifacts, review release notes (including the Hebrew limitation), then run the workflow for the same tag with **pypi** selected. Existing PyPI release files cannot be overwritten; publish a new version when replacing a release. After publication, remove the first-release placeholder from both READMEs.

## Build locally without publishing

```sh
uv run --no-sync maturin build --release --locked --strip --manifest-path rust/Cargo.toml --out dist
uv run --no-sync maturin sdist --manifest-path rust/Cargo.toml --out dist
```

`dist/` is ignored by Git. The package source allowlist includes Rust/Python source, metadata, README, lockfile and MIT license. Private PDFs, corpus configuration, raw benchmark reports and extracted text are never package inputs. The public README image is generated from `benchmarks/summary.json`, which contains only anonymous labels and timing data.

The packaging implementation follows [maturin's distribution guide](https://www.maturin.rs/distribution.html) and [PyPI's Trusted Publishing documentation](https://docs.pypi.org/trusted-publishers/).
