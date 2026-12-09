import pytest

from pdf_bench.backends import BACKENDS, load_backend
from pdf_fixture import make_pdf


@pytest.mark.parametrize("name", BACKENDS)
def test_preserves_page_boundaries_and_rejects_invalid_pdf(name):
    try:
        backend = load_backend(name)
    except ImportError:
        pytest.skip(f"{name} is not installed")
    result = backend.extract(make_pdf(["First page", "", "Third page"]))
    assert [text.strip() for text in result.pages] == ["First page", "", "Third page"]
    assert result.total_ms > 0
    if name != "rust":
        assert result.open_ms >= 0
        assert result.extract_ms >= 0
        assert len(result.page_ms) == 3
    # Each engine raises its own type; the harness records any Exception as a failed sample.
    with pytest.raises(Exception):  # noqa: B017
        backend.extract(b"not a pdf")
