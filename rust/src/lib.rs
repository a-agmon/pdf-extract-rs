//! Experimental extraction bindings. Layout and reading order come from pdf-extract.
use pdf_extract::{Document, PlainTextOutput};
use pyo3::exceptions::{PyRuntimeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::PyBytes;
use std::panic::{catch_unwind, AssertUnwindSafe};

#[derive(Debug)]
enum ExtractFailure {
    InvalidPdf,
    PasswordRequired,
    Page(u32),
}

fn extract_impl(payload: &[u8]) -> Result<Vec<String>, ExtractFailure> {
    let mut document = Document::load_mem(payload).map_err(|_| ExtractFailure::InvalidPdf)?;
    if document.is_encrypted() {
        document
            .decrypt("")
            .map_err(|_| ExtractFailure::PasswordRequired)?;
    }
    let page_numbers: Vec<u32> = document.get_pages().keys().copied().collect();
    let mut pages = Vec::with_capacity(page_numbers.len());
    for page_number in page_numbers {
        let mut text = String::new();
        {
            let mut output = PlainTextOutput::new(&mut text);
            pdf_extract::output_doc_page(&document, &mut output, page_number)
                .map_err(|_| ExtractFailure::Page(page_number))?;
        }
        pages.push(text);
    }
    Ok(pages)
}

/// Extract every PDF page from immutable in-memory bytes in document order.
///
/// Each call reparses the document. The GIL is released during Rust processing;
/// the input is borrowed without copying because Python bytes are immutable.
/// No OCR, layout normalization, or Hebrew direction correction is performed.
/// Invalid PDFs raise ValueError; upstream extraction panics raise RuntimeError.
#[pyfunction]
fn extract_pages(py: Python<'_>, payload: &Bound<'_, PyBytes>) -> PyResult<Vec<String>> {
    let input = payload.as_bytes();
    let result = py.detach(|| catch_unwind(AssertUnwindSafe(|| extract_impl(input))));
    match result {
        Ok(Ok(pages)) => Ok(pages),
        Ok(Err(ExtractFailure::InvalidPdf)) => Err(PyValueError::new_err("Could not parse PDF")),
        Ok(Err(ExtractFailure::PasswordRequired)) => Err(PyValueError::new_err(
            "PDF requires a password; only an empty password is supported",
        )),
        Ok(Err(ExtractFailure::Page(page))) => Err(PyValueError::new_err(format!(
            "Could not extract PDF page {page}; no partial result was returned"
        ))),
        Err(_) => Err(PyRuntimeError::new_err(
            "Rust PDF extractor panicked while processing this document",
        )),
    }
}

#[pymodule]
fn _native(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_function(wrap_pyfunction!(extract_pages, module)?)?;
    module.add("__version__", env!("CARGO_PKG_VERSION"))?;
    module.add("__backend__", "pdf-extract 0.12.1 (lopdf)")?;
    module.add("__release_build__", !cfg!(debug_assertions))?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use pdf_extract::content::{Content, Operation};
    use pdf_extract::{dictionary, Object, Stream};

    fn fixture_pdf(texts: &[&str]) -> Vec<u8> {
        let mut document = Document::with_version("1.5");
        let pages_id = document.new_object_id();
        let font_id = document.add_object(dictionary! {
            "Type" => "Font", "Subtype" => "Type1", "BaseFont" => "Helvetica",
        });
        let resources_id =
            document.add_object(dictionary! { "Font" => dictionary! {"F1" => font_id} });
        let mut kids = Vec::new();
        for text in texts {
            let content = Content {
                operations: vec![
                    Operation::new("BT", vec![]),
                    Operation::new("Tf", vec!["F1".into(), 12.into()]),
                    Operation::new("Td", vec![40.into(), 700.into()]),
                    Operation::new("Tj", vec![Object::string_literal(*text)]),
                    Operation::new("ET", vec![]),
                ],
            }
            .encode()
            .expect("fixture content");
            let content_id = document.add_object(Stream::new(dictionary! {}, content));
            let page_id = document.add_object(dictionary! {
                "Type" => "Page", "Parent" => pages_id, "Contents" => content_id,
            });
            kids.push(page_id.into());
        }
        document.objects.insert(pages_id, dictionary! {
            "Type" => "Pages", "Kids" => kids, "Count" => texts.len() as i64,
            "Resources" => resources_id, "MediaBox" => vec![0.into(), 0.into(), 595.into(), 842.into()],
        }.into());
        let catalog_id =
            document.add_object(dictionary! {"Type" => "Catalog", "Pages" => pages_id});
        document.trailer.set("Root", catalog_id);
        let mut bytes = Vec::new();
        document.save_to(&mut bytes).expect("fixture save");
        bytes
    }

    #[test]
    fn rejects_invalid_bytes() {
        assert!(matches!(
            extract_impl(b"not a PDF"),
            Err(ExtractFailure::InvalidPdf)
        ));
    }

    #[test]
    fn preserves_page_boundaries_and_order() {
        let payload = fixture_pdf(&["Page one", "Page two"]);
        let pages = extract_impl(&payload).expect("extract fixture");
        assert_eq!(pages.len(), 2);
        assert_eq!(pages[0].trim(), "Page one");
        assert_eq!(pages[1].trim(), "Page two");
    }

    #[test]
    fn keeps_blank_pages_in_the_result() {
        let payload = fixture_pdf(&["First", "", "Third"]);
        let pages = extract_impl(&payload).expect("extract fixture");
        assert_eq!(pages.len(), 3);
        assert_eq!(pages[0].trim(), "First");
        assert!(pages[1].trim().is_empty());
        assert_eq!(pages[2].trim(), "Third");
    }
}
