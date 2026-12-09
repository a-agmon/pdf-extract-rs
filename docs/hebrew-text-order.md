# Hebrew text order: development correction

The published version 0.1.0 passes through `pdf-extract`'s drawing order. Many of the local PDFs paint Hebrew glyphs from left to right in visual order. Returning that sequence as a Unicode string reverses Hebrew words relative to logical reading order. pypdf performs its own RTL handling; other engines also differ in whitespace, columns and table order.

The `fix/hebrew-text-order` branch adds `rtl_mode="normalize"` to both `extract_pages` and `extract_text`. The default is `"preserve"`, retaining the published output. This is a development prototype, not a PyPI release.

```python
from pdf_extract_rs import extract_pages, extract_text

pages = extract_pages(payload, rtl_mode="normalize")
text = extract_text(payload, rtl_mode="normalize")
```

## What the correction does

The extractor records each glyph's output range, position, text orientation and text-show boundary while the existing one-pass engine writes each page. Horizontal Hebrew runs with increasing glyph positions are restored to logical glyph order. Runs with decreasing positions, equal/insufficient position evidence, different baselines, distant columns or unsupported orientations are preserved or kept separate. A new text-show operation moving left starts a separate run, preserving producers that paint words in logical order but letters in visual order.

English letters and numbers delimit RTL runs. The algorithm does not reverse entire lines or pages. It retains combining vowel points on their base glyph, treats multi-character ToUnicode mappings as atomic units, preserves boundary punctuation, and mirrors only balanced bracket pairs involved in reversal. No external font, language model, OCR or Python extraction fallback is used.

This is deliberately conservative rather than a general inverse Unicode BiDi algorithm. Geometry cannot prove every font/producer's intended logical order. Full paragraph and column order, table associations and unsupported rotations remain outside this correction. Arabic and other RTL scripts are not normalized by this mode.

## Local evaluation

Twenty measured repetitions after three warmups were run per document/mode, with pypdf timed in the same sequential seeded-shuffle harness. PDFs remained local; no text, filenames or private fingerprints are written to the public report. F1 and ordered-token scores measure agreement with pypdf, not ground-truth extraction accuracy.

| Anonymous PDF | Original Hebrew-word F1 | Normalized Hebrew-word F1 | Normalized ordered-token similarity |
|---|---:|---:|---:|
| 1 | 0.004 | 0.946 | 0.456 |
| 2 | 0.009 | 0.969 | 0.406 |
| 3 | 0.000 | 0.934 | 0.429 |
| 4 | 0.008 | 0.984 | 0.974 |
| 5 | 0.000 | 0.843 | 0.830 |
| 6 | 0.000 | 0.867 | 0.818 |

All six files retained exactly the same page counts, character multisets, English-word sequence and numeric-token sequence. Word/column order still differs substantially on documents 1–3. These scores do not establish which order is correct; pypdf is not a golden reference. Validate representative phrases and field associations against the source pages. Retaining values does not establish that every value is associated with the correct label.

Normalized extraction took 0.430–12.368 ms per PDF in this run, compared with 3.411–98.551 ms for pypdf (5.4–8.3x faster). The new mode added approximately 0.04–0.55 ms compared with preserved drawing order. These are small-corpus measurements, not a production latency guarantee. See [all anonymous metrics and timing statistics](../benchmarks/rtl-normalization.json).

Reproduce with a local manifest and the development wheel installed:

```sh
python scripts/evaluate_rtl.py --manifest corpus.local.json \
  --repeats 20 --warmups 3 --output results/rtl-normalization.json
```

## Regression coverage and adoption

Generated PDF tests cover visual-order Hebrew, already-logical RTL positions, separate text-show operations, independent columns, blank pages, English, decimal values, units, dates, brackets and vowel points. Rust tests also cover ambiguous geometry and multi-character Unicode mappings. The release wheel test job runs both the existing library contract and the new RTL fixtures.

Before enabling this by default or publishing a release, inspect representative Hebrew phrases, mixed-script fields and label/value associations against the rendered source. Keep preservation mode or an established extractor for document producers whose output has not been validated. The PyPI release remains unchanged until a separate version is released.
