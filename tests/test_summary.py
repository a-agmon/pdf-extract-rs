import importlib.util
import json
from pathlib import Path

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/summarize_benchmark.py'
SPEC = importlib.util.spec_from_file_location('summarize_benchmark', SCRIPT)
summary_script = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(summary_script)


def make_report(documents=1):
    private = 'PRIVATE-PATIENT-IDENTIFIER'
    summaries = [
        {'document': f'{private}-{number}', 'backend': backend,
         'successes': 2, 'errors': 0,
         'total_ms': {'n': 2, 'median': 2.5, 'p95': 3.0},
         'text': {'pages': 3, 'private_text': private},
         'private_extra': private}
        for number in range(documents) for backend in ('pypdf', 'pdfium', 'rust')
    ]
    return {
        'created_utc': '2026-12-09T09:00:00+00:00',
        'environment': {'python': '3.11.10 build details', 'platform': 'macOS-private-build',
                        'machine': 'arm64', 'processor': private},
        'config': {'repeats': 2, 'warmups': 1, 'seed': 42, 'private_extra': private},
        'backends': {'pypdf': '7.3.1', 'pdfium': '5.15.2', 'rust': '0.1.0'},
        'backend_details': {'rust': {'engine': 'pdf-extract 0.12.1 / lopdf 0.42.0',
                                     'private_extra': private}},
        'documents': [{'id': private, 'filename': f'/private/{private}.pdf', 'sha256': private}],
        'samples': [{'text_sha256': private, 'private_extra': private}],
        'warmup_errors': [], 'summaries': summaries, 'private_extra': private,
    }


def test_anonymous_labels_extend_past_z_without_changing_existing_labels():
    report = make_report(27)
    result = summary_script.public_summary(report)
    labels = [document['id'] for document in result['documents']]
    assert labels[:6] == ['PDF A', 'PDF B', 'PDF C', 'PDF D', 'PDF E', 'PDF F']
    assert labels[25:] == ['PDF Z', 'PDF AA']
    assert len(set(labels)) == 27
    assert summary_script.public_summary(report) == result


def test_summary_only_exports_the_public_schema_and_timing_fields():
    result = summary_script.public_summary(make_report())
    assert set(result) == {'description', 'date', 'python', 'platform', 'repeats',
                           'warmups', 'seed', 'versions', 'rust_engine', 'documents'}
    assert result['documents'] == [{
        'id': 'PDF A', 'pages': 3,
        'median_ms': {'pypdf': 2.5, 'pdfium': 2.5, 'rust': 2.5},
        'p95_ms': {'pypdf': 3.0, 'pdfium': 3.0, 'rust': 3.0},
    }]
    assert result['platform'] == 'macOS arm64'
    assert result['python'] == '3.11.10'
    encoded = json.dumps(result)
    assert 'PRIVATE-PATIENT-IDENTIFIER' not in encoded
    assert '/private/' not in encoded
    assert 'text_sha256' not in encoded


@pytest.mark.parametrize('failure', ['warmup', 'measured'])
def test_failed_extractions_are_rejected_before_overwriting_output(tmp_path, monkeypatch, failure):
    report = make_report()
    if failure == 'warmup':
        report['warmup_errors'] = [{'error_type': 'ValueError'}]
    else:
        report['summaries'][0].update(errors=2, successes=0, total_ms={})
    source, output = tmp_path / 'input.json', tmp_path / 'public.json'
    source.write_text(json.dumps(report))
    output.write_text('previous valid summary')
    monkeypatch.setattr('sys.argv', ['summarize_benchmark', '--report', str(source), '--output', str(output)])
    with pytest.raises(SystemExit, match='failed extractions'):
        summary_script.main()
    assert output.read_text() == 'previous valid summary'


@pytest.mark.parametrize('timing', [
    {}, {'n': 1, 'median': 2.5, 'p95': 3.0},
    {'n': 2, 'median': 0, 'p95': 3.0},
    {'n': 2, 'median': float('nan'), 'p95': 3.0},
    {'n': 2, 'median': 2.5, 'p95': float('inf')},
])
def test_empty_incomplete_and_nonfinite_statistics_are_not_exported_as_speeds(timing):
    report = make_report()
    report['summaries'][0]['total_ms'] = timing
    with pytest.raises(ValueError, match='timing statistics'):
        summary_script.public_summary(report)


def test_missing_engine_results_and_mismatched_page_counts_are_rejected():
    report = make_report()
    report['summaries'].pop()
    with pytest.raises(ValueError, match='Every document requires'):
        summary_script.public_summary(report)
    report = make_report()
    report['summaries'][0]['text']['pages'] = 0
    with pytest.raises(ValueError, match='different page counts'):
        summary_script.public_summary(report)


def test_cli_writes_only_the_anonymous_summary(tmp_path, monkeypatch):
    source, output = tmp_path / 'input.json', tmp_path / 'nested/public.json'
    report = make_report(2)
    source.write_text(json.dumps(report))
    monkeypatch.setattr('sys.argv', ['summarize_benchmark', '--report', str(source), '--output', str(output)])
    summary_script.main()
    assert json.loads(output.read_text()) == summary_script.public_summary(report)
