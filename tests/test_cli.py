import json

import pytest

from pdf_bench import cli
from pdf_bench.corpus import read_manifest
from pdf_fixture import make_pdf


def run_cli(monkeypatch, *arguments) -> int:
    monkeypatch.setattr("sys.argv", ["pdf-bench", *map(str, arguments)])
    return cli.main()


def test_manifest_paths_resolve_from_the_manifest_and_keep_absolute_paths(tmp_path):
    absolute = tmp_path / "elsewhere" / "two.pdf"
    manifest = tmp_path / "corpus" / "manifest.json"
    manifest.parent.mkdir()
    manifest.write_text(json.dumps({"files": [{"id": "one", "path": "sub/one.pdf"},
                                              {"id": "two", "path": str(absolute)}]}))
    assert read_manifest(manifest) == [("one", manifest.parent / "sub/one.pdf"), ("two", absolute)]


@pytest.mark.parametrize("identifier", ["", 7, None])
def test_manifest_rejects_ids_that_are_not_nonempty_strings(tmp_path, identifier):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"files": [{"id": identifier, "path": "one.pdf"}]}))
    with pytest.raises(ValueError):
        read_manifest(manifest)


def test_run_writes_all_three_reports_and_exits_zero(tmp_path, monkeypatch):
    pdf = tmp_path / "one.pdf"
    pdf.write_bytes(make_pdf(["First page", "Second page"]))
    output = tmp_path / "results"
    assert run_cli(monkeypatch, pdf, "--repeats", 2, "--warmups", 0, "--output", output) == 0
    report = json.loads((output / "benchmark.json").read_text(encoding="utf-8"))
    assert [sample["document"] for sample in report["samples"]] == ["file-01", "file-01"]
    assert "| file-01 | pypdf | 2 |" in (output / "report.md").read_text(encoding="utf-8")
    assert len((output / "samples.csv").read_text(encoding="utf-8").splitlines()) == 3


def test_failed_extractions_exit_one_and_stay_in_the_report(tmp_path, monkeypatch):
    broken = tmp_path / "broken.pdf"
    broken.write_bytes(b"not a PDF")
    output = tmp_path / "results"
    assert run_cli(monkeypatch, broken, "--repeats", 1, "--warmups", 0, "--output", output) == 1
    assert "| file-01 | pypdf | - | - | - | - | 1 | None |" in (output / "report.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("arguments", [
    ["missing.pdf"],                       # Unreadable input is a setup failure.
    [],                                    # No documents.
    ["{pdf}", "--repeats", "0"],
    ["{pdf}", "--backends", "pypdf", "pypdf"],
])
def test_bad_invocations_exit_two_without_a_traceback(tmp_path, monkeypatch, capsys, arguments):
    pdf = tmp_path / "one.pdf"
    pdf.write_bytes(make_pdf(["Only page"]))
    arguments = [argument.format(pdf=pdf) for argument in arguments]
    with pytest.raises(SystemExit) as exit_info:
        run_cli(monkeypatch, *arguments, "--output", tmp_path / "results")
    assert exit_info.value.code == 2
    assert "Traceback" not in capsys.readouterr().err
