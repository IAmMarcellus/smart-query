use std::path::PathBuf;

use thiserror::Error;

#[derive(Debug, Error)]
pub enum SmartQueryError {
    #[error("document path has no valid UTF-8 representation: {0:?}")]
    NonUtf8Path(PathBuf),
    #[error(
        "requested line range {requested_start}..={requested_end} is outside document with {total_lines} lines"
    )]
    InvalidLineRange {
        requested_start: usize,
        requested_end: usize,
        total_lines: usize,
    },
}

pub type Result<T> = std::result::Result<T, SmartQueryError>;
