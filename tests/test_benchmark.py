import json

import pytest

from pdf_bench.backends import Backend, Extraction
from pdf_bench.benchmark import Document, run, stats


@pytest.fixture(autouse=True)
def avoid_repeated_gc_in_unit_tests(monkeypatch):
    monkeypatch.setattr("pdf_bench.benchmark.gc.collect", lambda: None)


def document(identifier="doc", payload=b"synthetic PDF bytes"):
    return Document(identifier, f"{identifier}.pdf", payload, 0.25)


def backend(name="pypdf", total=10.0, pages=None):
    return Backend(
        name,
        "test-version",
        lambda payload: Extraction(["synthetic text"] if pages is None else pages, total),
    )


def summary(report, name="pypdf", identifier="doc"):
    return next(
        row for row in report["summaries"]
        if row["backend"] == name and row["document"] == identifier
    )


def test_warmups_excluded_from_statistics_and_raw_samples():
    durations = iter([1000.0, 2000.0, 10.0, 20.0, 30.0])
    calls = []

    def extract(payload):
        calls.append(payload)
        return Extraction(["synthetic text"], next(durations), 1.0, 2.0, [2.0])

    doc = document()
    report = run([doc], [Backend("pypdf", "test", extract)], repeats=3, warmups=2)
    row = summary(report)
    assert calls == [doc.payload] * 5
    assert [sample["total_ms"] for sample in report["samples"]] == [10, 20, 30]
    assert [sample["run"] for sample in report["samples"]] == [1, 2, 3]
    assert row["total_ms"]["n"] == 3
    assert row["total_ms"]["median"] == 20
    assert row["open_ms"]["median"] == 1
    assert row["extract_ms"]["median"] == 2
    assert row["output_stable"] is True
    assert report["config"]["disk_io_timed"] is False
    assert report["config"]["fresh_document_each_call"] is True


def test_every_document_backend_pair_gets_every_round_and_seed_is_reproducible():
    docs = [document("a", b"a"), document("b", b"b")]

    def record(seed):
        order = []
        backends = []
        for name in ["pypdf", "candidate"]:
            def extract(payload, name=name):
                order.append((payload, name))
                return Extraction(["synthetic text"], 1.0)

            backends.append(Backend(name, "test", extract))
        result = run(docs, backends, repeats=3, warmups=2, seed=seed)
        return order, result

    order, report = record(19)
    same_order, _ = record(19)
    assert order == same_order
    expected_pairs = {(b"a", "pypdf"), (b"a", "candidate"),
                      (b"b", "pypdf"), (b"b", "candidate")}
    assert len(order) == 20
    for start in range(0, len(order), 4):
        assert set(order[start:start + 4]) == expected_pairs
    assert len(report["samples"]) == 12
    assert all(row["successes"] == 3 for row in report["summaries"])


def test_exceptions_are_counted_without_persisting_document_text():
    def fail(payload):
        raise ValueError("PRIVATE-DOCUMENT-TEXT")

    report = run([document()], [Backend("bad", "test", fail)], repeats=2, warmups=1)
    row = summary(report, "bad")
    assert len(report["warmup_errors"]) == 1
    assert row["successes"] == 0
    assert row["errors"] == 2
    assert row["total_ms"] == {}
    assert row["output_stable"] is None
    assert "speedup_vs_pypdf" not in row
    assert all(sample["error_type"] == "ValueError" for sample in report["samples"])
    assert "PRIVATE-DOCUMENT-TEXT" not in json.dumps(report)


@pytest.mark.parametrize("bad_pages", [None, "text", ["okay", 123]])
def test_invalid_backend_output_becomes_an_error_row(bad_pages):
    bad = Backend("bad", "test", lambda _: Extraction(bad_pages, 1.0))
    report = run([document()], [bad], repeats=1, warmups=0)
    assert report["samples"][0]["status"] == "error"
    assert report["samples"][0]["error_type"] == "TypeError"
    assert summary(report, "bad")["successes"] == 0


def test_changed_page_order_is_flagged_as_unstable():
    outputs = iter([["one", "two"], ["two", "one"], ["one", "two"]])
    candidate = Backend("candidate", "test", lambda _: Extraction(next(outputs), 1.0))
    report = run([document()], [candidate], repeats=3, warmups=0)
    row = summary(report, "candidate")
    assert row["output_stable"] is False
    assert len({sample["text_sha256"] for sample in report["samples"]}) == 2


def test_speedup_uses_matching_document_baseline_even_if_candidate_runs_first():
    report = run(
        [document()],
        [backend("candidate", 2.0), backend("pypdf", 10.0)],
        repeats=2,
        warmups=0,
    )
    assert summary(report, "candidate")["speedup_vs_pypdf"] == 5
    assert summary(report)["speedup_vs_pypdf"] == 1
    assert summary(report, "candidate")["agreement_with_pypdf"]["page_count_matches"]


def test_missing_baseline_does_not_invent_agreement_or_speedup():
    report = run([document()], [backend("candidate")], repeats=1, warmups=0)
    row = summary(report, "candidate")
    assert row["agreement_with_pypdf"] is None
    assert "speedup_vs_pypdf" not in row


def test_failed_baseline_does_not_invent_agreement_or_speedup():
    def fail(payload):
        raise RuntimeError("synthetic failure")

    report = run(
        [document()],
        [Backend("pypdf", "test", fail), backend("candidate")],
        repeats=1,
        warmups=0,
    )
    row = summary(report, "candidate")
    assert row["agreement_with_pypdf"] is None
    assert "speedup_vs_pypdf" not in row


def test_report_does_not_save_extracted_text():
    report = run([document()], [backend(pages=["PRIVATE-EXTRACTED-TEXT"])], repeats=1, warmups=0)
    encoded = json.dumps(report)
    assert "PRIVATE-EXTRACTED-TEXT" not in encoded
    assert "synthetic PDF bytes" not in encoded
    assert report["documents"][0]["bytes"] == len(b"synthetic PDF bytes")


def test_statistics_include_interpolated_p95_and_single_value_case():
    assert stats([]) == {}
    result = stats([30.0, 10.0, 20.0])
    assert result["median"] == 20
    assert result["p95"] == pytest.approx(29)
    assert result["stdev"] == 10
    assert stats([5.0])["stdev"] == 0
    assert stats([5.0])["p95"] == 5


@pytest.mark.parametrize("repeats,warmups", [(0, 0), (-1, 0), (1, -1)])
def test_invalid_repetition_counts_are_rejected(repeats, warmups):
    with pytest.raises(ValueError):
        run([document()], [backend()], repeats=repeats, warmups=warmups)


def test_empty_inputs_and_duplicate_ids_are_rejected():
    for docs, engines in [([], [backend()]), ([document()], []),
                          ([document(), document()], [backend()]),
                          ([document()], [backend(), backend()])]:
        with pytest.raises(ValueError):
            run(docs, engines, repeats=1, warmups=0)
