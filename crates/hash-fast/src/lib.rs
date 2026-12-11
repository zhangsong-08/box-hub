use pyo3::prelude::*;
use sha2::{Digest, Sha256};
use std::fs::File;
use std::io::{BufReader, Read};

const BUF_SIZE: usize = 1024 * 1024; // 1MB

#[pyfunction]
fn sha256_file(path: &str) -> PyResult<String> {
    let f = File::open(path).map_err(|e| pyo3::exceptions::PyIOError::new_err(e.to_string()))?;
    let mut reader = BufReader::with_capacity(BUF_SIZE, f);
    let mut hasher = Sha256::new();
    let mut buf = [0u8; BUF_SIZE];
    loop {
        let n = reader.read(&mut buf).map_err(|e| pyo3::exceptions::PyIOError::new_err(e.to_string()))?;
        if n == 0 { break; }
        hasher.update(&buf[..n]);
    }
    Ok(hex::encode(hasher.finalize()))
}

#[pymodule]
fn hash_fast(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(sha256_file, m)?)?;
    Ok(())
}
