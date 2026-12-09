//! Exposes the locked engine versions to the crate, so `__backend__` cannot drift from Cargo.lock.
use std::fs;

fn locked_version<'a>(lock: &'a str, package: &str) -> &'a str {
    let header = format!("name = \"{package}\"");
    let mut lines = lock.lines();
    lines
        .find(|line| *line == header)
        .and_then(|_| {
            lines
                .next()?
                .strip_prefix("version = \"")?
                .strip_suffix('"')
        })
        .unwrap_or_else(|| panic!("{package} is missing from Cargo.lock"))
}

fn main() {
    println!("cargo:rerun-if-changed=Cargo.lock");
    let lock = fs::read_to_string("Cargo.lock").expect("Cargo.lock is readable");
    for (variable, package) in [
        ("PDF_EXTRACT_VERSION", "pdf-extract"),
        ("LOPDF_VERSION", "lopdf"),
    ] {
        println!(
            "cargo:rustc-env={variable}={}",
            locked_version(&lock, package)
        );
    }
}
