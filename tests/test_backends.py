from io import BytesIO

import pytest
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject

from pdf_bench.backends import load_backend


def fixture_pdf() -> bytes:
    writer = PdfWriter()
    for text in ["First page", "", "Third page"]:
        page = writer.add_blank_page(width=400, height=400)
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                 NameObject("/Subtype"): NameObject("/Type1"),
                                 NameObject("/BaseFont"): NameObject("/Helvetica")})
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})})
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 20 300 Td ({text}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


@pytest.mark.parametrize("name", ["pypdf", "pdfium", "rust"])
def test_preserves_page_boundaries_and_rejects_invalid_pdf(name):
    module = {"pypdf": "pypdf", "pdfium": "pypdfium2", "rust": "pdf_extract_rs"}[name]
    pytest.importorskip(module)
    backend = load_backend(name)
    result = backend.extract(fixture_pdf())
    assert [text.strip() for text in result.pages] == ["First page", "", "Third page"]
    assert result.total_ms > 0
    if name != "rust":
        assert result.open_ms >= 0
        assert result.extract_ms >= 0
        assert len(result.page_ms) == 3
    with pytest.raises(Exception):
        backend.extract(b"not a pdf")
