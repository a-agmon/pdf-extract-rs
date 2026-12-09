"""Public-wheel contract tests; independent of the benchmark package.

Fixtures are generated in memory. CI can run this file with only the installed
release wheel, pytest and pypdf, without shipping any local PDF corpus.
"""

from importlib import metadata
from io import BytesIO

import pytest
from pypdf.generic import NameObject

import pdf_extract_rs
from pdf_fixture import make_pdf, page_writer, write


def encrypted_pdf(user_password: str) -> bytes:
    writer = page_writer(["Protected page"])
    writer.encrypt(user_password=user_password, owner_password="owner", algorithm="RC4-128")
    return write(writer)


def test_extract_pages_returns_strings_in_page_order_including_blank_pages():
    pages = pdf_extract_rs.extract_pages(make_pdf(["First page", "", "Third page"]))
    assert [page.strip() for page in pages] == ["First page", "", "Third page"]


def test_extract_text_joins_page_strings_with_one_newline():
    payload = make_pdf(["", "Middle page", ""])
    assert pdf_extract_rs.extract_text(payload) == "\n".join(pdf_extract_rs.extract_pages(payload))


def test_empty_user_password_is_decrypted_transparently():
    pages = pdf_extract_rs.extract_pages(encrypted_pdf(""))
    assert [page.strip() for page in pages] == ["Protected page"]


def test_nonempty_user_password_raises_value_error():
    with pytest.raises(ValueError, match="requires a password"):
        pdf_extract_rs.extract_pages(encrypted_pdf("secret"))


def test_engine_panic_becomes_runtime_error_without_partial_result():
    writer = page_writer(["Good page", "Page without a media box"])
    del writer.pages[1][NameObject("/MediaBox")]  # pdf-extract 0.12.1 panics on this.
    with pytest.raises(RuntimeError, match="panicked"):
        pdf_extract_rs.extract_pages(write(writer))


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
    assert pdf_extract_rs.__version__ == metadata.version("pdf-extract-rs")
    assert pdf_extract_rs.__backend__.startswith("pdf-extract ")
    assert pdf_extract_rs.__release_build__ is True
