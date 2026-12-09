"""Generated ToUnicode PDFs: no private text, fonts, or PDF fixtures required."""
from io import BytesIO

import pytest
from pypdf import PdfWriter
from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, NumberObject

import pdf_extract_rs as rs
from pdf_fixture import make_pdf


def unicode_pdf(parts, *, logical_positions=False, logical_parts=()):
    """Explicit Unicode mappings and glyph positions; Helvetica is a stand-in font.

    The CMap defines extraction semantics. No external font program is embedded.
    parts contains (text, x, y) text-show operations.
    """
    writer = PdfWriter()
    page = writer.add_blank_page(width=600, height=800)
    characters = sorted({c for text, _, _ in parts for c in text if ord(c) >= 128})
    encoding = {chr(n): n for n in range(32, 127)}
    encoding.update({c: n for n, c in enumerate(characters, 128)})
    entries = [f'<{code:02X}> <{c.encode("utf-16-be").hex()}>' for c, code in encoding.items()]
    blocks = []
    for offset in range(0, len(entries), 100):
        block = entries[offset:offset + 100]
        blocks.append(f'{len(block)} beginbfchar\n' + '\n'.join(block) + '\nendbfchar')
    mappings = '\n'.join(blocks)
    cmap = DecodedStreamObject()
    cmap.set_data(f'''/CIDInit /ProcSet findresource begin
12 dict begin begincmap
/CIDSystemInfo << /Registry (Test) /Ordering (Unicode) /Supplement 0 >> def
/CMapName /GeneratedUnicode def /CMapType 2 def
1 begincodespacerange <00> <FF> endcodespacerange
{mappings}
endcmap CMapName currentdict /CMap defineresource pop end end
'''.encode('ascii'))
    font = DictionaryObject({
        NameObject('/Type'): NameObject('/Font'), NameObject('/Subtype'): NameObject('/Type1'),
        NameObject('/BaseFont'): NameObject('/Helvetica'),
        NameObject('/Encoding'): NameObject('/WinAnsiEncoding'),
        NameObject('/FirstChar'): NumberObject(0), NameObject('/LastChar'): NumberObject(255),
        NameObject('/Widths'): ArrayObject([NumberObject(600) for _ in range(256)]),
        NameObject('/ToUnicode'): writer._add_object(cmap),
    })
    page[NameObject('/Resources')] = DictionaryObject({
        NameObject('/Font'): DictionaryObject({NameObject('/F1'): writer._add_object(font)}),
    })
    operations = []
    for part_index, (text, x, y) in enumerate(parts):
        if logical_positions or part_index in logical_parts:
            for i, c in enumerate(text):
                operations.append(f'BT /F1 12 Tf 1 0 0 1 {x - i * 7.2} {y} Tm <{encoding[c]:02X}> Tj ET')
        else:
            encoded = bytes(encoding[c] for c in text).hex()
            operations.append(f'BT /F1 12 Tf 1 0 0 1 {x} {y} Tm <{encoded}> Tj ET')
    content = DecodedStreamObject()
    content.set_data('\n'.join(operations).encode('ascii'))
    page[NameObject('/Contents')] = writer._add_object(content)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def test_visual_hebrew_is_corrected_only_when_requested():
    payload = unicode_pdf([('םלוע םולש', 20, 700)])
    assert rs.extract_text(payload).strip() == 'םלוע םולש'
    assert rs.extract_text(payload, rtl_mode='preserve') == rs.extract_text(payload)
    assert rs.extract_text(payload, rtl_mode='normalize').strip() == 'שלום עולם'


def test_already_logical_rtl_positions_are_preserved():
    payload = unicode_pdf([('שלום עולם', 350, 700)], logical_positions=True)
    assert rs.extract_text(payload).strip() == 'שלום עולם'
    assert rs.extract_text(payload, rtl_mode='normalize') == rs.extract_text(payload)


def test_logical_and_visual_hebrew_can_coexist_on_one_page():
    payload = unicode_pdf([('שלום', 350, 700), ('םלוע', 20, 650)], logical_parts=(0,))
    assert rs.extract_text(payload, rtl_mode='normalize').split() == ['שלום', 'עולם']


def test_english_numbers_units_dates_and_punctuation_are_preserved():
    payload = unicode_pdf([('MRI: םולש 123.45 mg/ml (09/12/2026)', 20, 700)])
    assert rs.extract_text(payload, rtl_mode='normalize').strip() == 'MRI: שלום 123.45 mg/ml (09/12/2026)'


def test_brackets_and_hebrew_vowel_points_remain_attached():
    payload = unicode_pdf([('(םוֹלשָׁ)', 20, 700)])
    assert rs.extract_text(payload, rtl_mode='normalize').strip() == '(שָׁלוֹם)'


def test_separate_words_drawn_in_logical_order_keep_their_word_order():
    payload = unicode_pdf([('םולש', 250, 700), (' םלוע', 210, 700)])
    assert rs.extract_text(payload, rtl_mode='normalize').split() == ['שלום', 'עולם']


def test_generic_hebrew_field_label_retains_logical_word_order():
    payload = unicode_pdf([('םש', 250, 700), (' החפשמ', 210, 700)])
    assert rs.extract_text(payload, rtl_mode='normalize').split() == ['שם', 'משפחה']


def test_independent_columns_are_not_reordered():
    payload = unicode_pdf([('םולש', 20, 700), (' םלוע', 300, 700)])
    assert rs.extract_text(payload, rtl_mode='normalize').split() == ['שלום', 'עולם']


def test_blank_pages_and_ltr_documents_are_unchanged():
    payload = make_pdf(['First page (123.45)', '', 'Third page 09/12/2026'])
    assert rs.extract_pages(payload, rtl_mode='normalize') == rs.extract_pages(payload)
    assert rs.extract_text(payload, rtl_mode='normalize') == '\n'.join(rs.extract_pages(payload))


@pytest.mark.parametrize('extract', [rs.extract_pages, rs.extract_text])
def test_unknown_mode_is_an_error(extract):
    with pytest.raises(ValueError, match='rtl_mode'):
        extract(make_pdf(['Example']), rtl_mode='unknown')
