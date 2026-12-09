"""Public-wheel contract tests; independent of the benchmark package.

Fixtures are generated in memory. CI can run this file with only the installed
release wheel, pytest and pypdf, without shipping any local PDF corpus.
"""

from importlib import metadata
from io import BytesIO

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

import pdf_extract_rs


def make_pdf(texts: list[str]) -> bytes:
    writer = PdfWriter()
    for text in texts:
        page = writer.add_blank_page(width=400, height=400)
        font = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        })
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({
                NameObject("/F1"): writer._add_object(font),
            }),
        })
        # These fixture strings are ASCII; escape PDF literal-string syntax.
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 20 300 Td ({escaped}) Tj ET".encode("ascii"))
        page[NameObject("/Contents")] = writer._add_object(stream)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def test_extract_pages_returns_strings_in_page_order_including_blank_pages():
    pages = pdf_extract_rs.extract_pages(make_pdf(["First page", "", "Third page"]))
    assert isinstance(pages, list)
    assert all(isinstance(page, str) for page in pages)
    assert [page.strip() for page in pages] == ["First page", "", "Third page"]


def test_extract_text_preserves_page_strings_and_joins_with_one_newline():
    payload = make_pdf(["", "Middle page", ""])
    pages = pdf_extract_rs.extract_pages(payload)
    text = pdf_extract_rs.extract_text(payload)
    assert isinstance(text, str)
    assert text == pages[0] + "\n" + pages[1] + "\n" + pages[2]


def test_extract_text_single_page_does_not_add_a_separator():
    payload = make_pdf(["Only page"])
    assert pdf_extract_rs.extract_text(payload) == pdf_extract_rs.extract_pages(payload)[0]


def test_successive_calls_use_their_own_document_and_return_independent_lists():
    first_payload = make_pdf(["Original first", "Original second"])
    second_payload = make_pdf(["Other document"])
    first = pdf_extract_rs.extract_pages(first_payload)
    original = first.copy()
    first[0] = "Caller mutation"
    first.append("Caller extra page")

    assert [page.strip() for page in pdf_extract_rs.extract_pages(second_payload)] == ["Other document"]
    repeated = pdf_extract_rs.extract_pages(first_payload)
    assert repeated == original
    assert repeated is not first


@pytest.mark.parametrize("extract", [pdf_extract_rs.extract_pages, pdf_extract_rs.extract_text])
@pytest.mark.parametrize("payload", [b"", b"not a PDF: private fixture text"])
def test_invalid_pdf_bytes_raise_value_error_without_returning_partial_text(extract, payload):
    with pytest.raises(ValueError) as error:
        extract(payload)
    assert "private fixture text" not in str(error.value)


@pytest.mark.parametrize("extract", [pdf_extract_rs.extract_pages, pdf_extract_rs.extract_text])
@pytest.mark.parametrize("payload", [None, "not bytes", bytearray(b"bytes"),
                                      memoryview(b"bytes"), BytesIO(b"bytes"), 123])
def test_non_bytes_input_is_rejected_with_type_error(extract, payload):
    with pytest.raises(TypeError):
        extract(payload)


def test_public_metadata_matches_the_installed_release_distribution():
    assert isinstance(pdf_extract_rs.__version__, str)
    assert pdf_extract_rs.__version__ == metadata.version("pdf-extract-rs")
    assert isinstance(pdf_extract_rs.__backend__, str)
    assert "pdf-extract" in pdf_extract_rs.__backend__
    assert pdf_extract_rs.__release_build__ is True
