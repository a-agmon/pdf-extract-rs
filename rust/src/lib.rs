//! Experimental extraction bindings. Layout and reading order come from pdf-extract.
use pdf_extract::{
    output_doc, ConvertToFmt, Document, MediaBox, OutputDev, OutputError, PlainTextOutput,
    Transform,
};
use pyo3::exceptions::{PyRuntimeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::PyBytes;
use std::cell::RefCell;
use std::fmt;
use std::panic::{catch_unwind, AssertUnwindSafe};
use std::rc::Rc;

#[derive(Debug)]
enum ExtractFailure {
    InvalidPdf,
    PasswordRequired,
    Page(usize),
}

impl From<ExtractFailure> for PyErr {
    fn from(failure: ExtractFailure) -> Self {
        PyValueError::new_err(match failure {
            ExtractFailure::InvalidPdf => "Could not parse PDF".to_owned(),
            ExtractFailure::PasswordRequired => {
                "PDF requires a password; only an empty password is supported".to_owned()
            }
            ExtractFailure::Page(page) => {
                format!("Could not extract PDF page {page}; no partial result was returned")
            }
        })
    }
}

/// Page strings shared between the splitter and the writer of the current page.
#[derive(Clone, Default)]
struct Pages(Rc<RefCell<Vec<String>>>);

impl fmt::Write for Pages {
    fn write_str(&mut self, text: &str) -> fmt::Result {
        self.0
            .borrow_mut()
            .last_mut()
            .ok_or(fmt::Error)?
            .push_str(text);
        Ok(())
    }
}

impl ConvertToFmt for Pages {
    type Writer = Self;
    fn convert(self) -> Self {
        self
    }
}

/// Starts a new string and a fresh `PlainTextOutput` on every page, so a single
/// `output_doc` traversal yields one string per page. `output_doc_page` would
/// rebuild the whole page map for each page, which is quadratic in page count.
struct PageSplitter {
    pages: Pages,
    current: PlainTextOutput<Pages>,
}

impl OutputDev for PageSplitter {
    fn begin_page(
        &mut self,
        page_number: u32,
        media_box: &MediaBox,
        art_box: Option<(f64, f64, f64, f64)>,
    ) -> Result<(), OutputError> {
        self.pages.0.borrow_mut().push(String::new());
        self.current = PlainTextOutput::new(self.pages.clone());
        self.current.begin_page(page_number, media_box, art_box)
    }
    fn end_page(&mut self) -> Result<(), OutputError> {
        self.current.end_page()
    }
    fn output_character(
        &mut self,
        trm: &Transform,
        width: f64,
        spacing: f64,
        font_size: f64,
        char: &str,
    ) -> Result<(), OutputError> {
        self.current
            .output_character(trm, width, spacing, font_size, char)
    }
    fn begin_word(&mut self) -> Result<(), OutputError> {
        self.current.begin_word()
    }
    fn end_word(&mut self) -> Result<(), OutputError> {
        self.current.end_word()
    }
    fn end_line(&mut self) -> Result<(), OutputError> {
        self.current.end_line()
    }
}

fn extract_impl(payload: &[u8]) -> Result<Vec<String>, ExtractFailure> {
    let document = Document::load_mem(payload).map_err(|_| ExtractFailure::InvalidPdf)?;
    // lopdf decrypts empty-password documents while loading; anything still
    // encrypted needs a real password.
    if document.is_encrypted() {
        return Err(ExtractFailure::PasswordRequired);
    }
    let pages = Pages::default();
    let mut splitter = PageSplitter {
        pages: pages.clone(),
        current: PlainTextOutput::new(pages.clone()),
    };
    output_doc(&document, &mut splitter)
        .map_err(|_| ExtractFailure::Page(pages.0.borrow().len()))?;
    Ok(pages.0.take())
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
    let pages = py
        .detach(|| catch_unwind(AssertUnwindSafe(|| extract_impl(input))))
        .map_err(|_| {
            PyRuntimeError::new_err("Rust PDF extractor panicked while processing this document")
        })??;
    Ok(pages)
}

#[pymodule]
fn _native(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_function(wrap_pyfunction!(extract_pages, module)?)?;
    module.add("__version__", env!("CARGO_PKG_VERSION"))?;
    module.add(
        "__backend__",
        concat!(
            "pdf-extract ",
            env!("PDF_EXTRACT_VERSION"),
            " / lopdf ",
            env!("LOPDF_VERSION")
        ),
    )?;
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

    /// The previous extraction path is an independent compatibility oracle for
    /// the single-traversal splitter, including every whitespace byte.
    fn per_page_reference(payload: &[u8]) -> Vec<String> {
        let document = Document::load_mem(payload).expect("parse comparison fixture");
        document
            .get_pages()
            .keys()
            .map(|page_number| {
                let mut text = String::new();
                let mut output = PlainTextOutput::new(&mut text);
                pdf_extract::output_doc_page(&document, &mut output, *page_number)
                    .expect("extract comparison page");
                text
            })
            .collect()
    }

    fn varied_pages_pdf() -> Vec<u8> {
        let mut document = Document::with_version("1.5");
        let pages_id = document.new_object_id();
        let normal_font = document.add_object(dictionary! {
            "Type" => "Font", "Subtype" => "Type1", "BaseFont" => "Helvetica",
        });
        let remapped_font = document.add_object(dictionary! {
            "Type" => "Font", "Subtype" => "Type1", "BaseFont" => "Helvetica",
            "Encoding" => dictionary! {
                "Type" => "Encoding", "BaseEncoding" => "WinAnsiEncoding",
                "Differences" => vec![65.into(), "Z".into()],
            },
        });
        let shared_resources = document.add_object(dictionary! {
            "Font" => dictionary! {"F1" => normal_font},
        });
        let local_resources = document.add_object(dictionary! {
            "Font" => dictionary! {"F1" => remapped_font},
        });
        let mut kids = Vec::new();
        for page_index in 0..6 {
            let mut page = dictionary! {"Type" => "Page", "Parent" => pages_id};
            if matches!(page_index, 1 | 3 | 4) {
                let operations = if page_index == 1 {
                    vec![
                        Operation::new("BT", vec![]),
                        Operation::new("Tf", vec!["F1".into(), 12.into()]),
                        Operation::new("Td", vec![40.into(), 700.into()]),
                        Operation::new("Tj", vec![Object::string_literal("ABC first line")]),
                        Operation::new("Td", vec![150.into(), 0.into()]),
                        Operation::new("Tj", vec![Object::string_literal("alongside")]),
                        Operation::new("Td", vec![(-150).into(), (-24).into()]),
                        Operation::new("Tj", vec![Object::string_literal("Next line")]),
                        Operation::new("ET", vec![]),
                    ]
                } else {
                    vec![
                        Operation::new("BT", vec![]),
                        Operation::new("Tf", vec!["F1".into(), 18.into()]),
                        Operation::new("Td", vec![80.into(), 300.into()]),
                        Operation::new("Tj", vec![Object::string_literal("ABC")]),
                        Operation::new("ET", vec![]),
                    ]
                };
                let content = Content { operations }.encode().expect("fixture content");
                page.set(
                    "Contents",
                    document.add_object(Stream::new(dictionary! {}, content)),
                );
            }
            match page_index {
                2 => {
                    // A different-sized blank middle page, with an empty stream.
                    page.set("MediaBox", vec![0.into(), 0.into(), 300.into(), 400.into()]);
                    page.set(
                        "Contents",
                        document.add_object(Stream::new(dictionary! {}, Vec::new())),
                    );
                }
                3 => {
                    // /F1 now names another font. Its 'A' decodes to 'Z'.
                    page.set("Resources", local_resources);
                    page.set(
                        "MediaBox",
                        vec![20.into(), 20.into(), 400.into(), 500.into()],
                    );
                }
                4 => {
                    // Return to the font resources shared with the first text page.
                    page.set("Resources", shared_resources);
                    page.set("ArtBox", vec![0.into(), 0.into(), 200.into(), 350.into()]);
                }
                _ => {}
            }
            kids.push(document.add_object(page).into());
        }
        document.objects.insert(
            pages_id,
            dictionary! {
                "Type" => "Pages", "Kids" => kids, "Count" => 6,
                "Resources" => shared_resources,
                "MediaBox" => vec![0.into(), 0.into(), 595.into(), 842.into()],
            }
            .into(),
        );
        let catalog = document.add_object(dictionary! {"Type" => "Catalog", "Pages" => pages_id});
        document.trailer.set("Root", catalog);
        let mut bytes = Vec::new();
        document.save_to(&mut bytes).expect("save varied fixture");
        bytes
    }

    #[test]
    fn single_traversal_matches_per_page_output_with_varied_pages() {
        let payload = varied_pages_pdf();
        let expected = per_page_reference(&payload);
        let actual = extract_impl(&payload).expect("extract varied fixture");
        assert_eq!(actual, expected);
        assert_eq!(actual.len(), 6);
        for index in [0, 2, 5] {
            assert_eq!(actual[index], "", "blank page {}", index + 1);
        }
        assert!(actual[1].contains("ABC first line"));
        assert!(
            actual[1].contains('\n'),
            "fixture must exercise line breaks"
        );
        assert_eq!(actual[3].trim(), "ZBC");
        assert_eq!(actual[4].trim(), "ABC");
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
