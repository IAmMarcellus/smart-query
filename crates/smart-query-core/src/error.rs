use std::{io, path::PathBuf};

use thiserror::Error;

#[derive(Debug, Error)]
pub enum SmartQueryError {
    #[error("document path has no valid UTF-8 representation: {0:?}")]
    NonUtf8Path(PathBuf),
    #[error("failed to read corpus path {path:?}: {source}")]
    Io {
        path: PathBuf,
        #[source]
        source: io::Error,
    },
    #[error(
        "requested line range {requested_start}..={requested_end} is outside document with {total_lines} lines"
    )]
    InvalidLineRange {
        requested_start: usize,
        requested_end: usize,
        total_lines: usize,
    },
    #[error("invalid target reference `{0}`; expected `path` or `path:start_line`")]
    InvalidTargetReference(String),
    #[error("invalid qmd target `{0}`; expected `qmd://<collection>/<path>`")]
    InvalidQmdTarget(String),
    #[error("invalid query document: {message}")]
    InvalidQueryDocument { message: String },
    #[error("document not found in corpus: {path}")]
    DocumentNotFound { path: String },
    #[error("collection already exists: {name}")]
    CollectionAlreadyExists { name: String },
    #[error("collection not found: {name}")]
    CollectionNotFound { name: String },
    #[error("invalid glob `{glob}` for collection `{name}`: {message}")]
    InvalidCollectionGlob {
        name: String,
        glob: String,
        message: String,
    },
    #[error("collection registry at {path:?} is invalid: {source}")]
    InvalidRegistryState {
        path: PathBuf,
        #[source]
        source: serde_json::Error,
    },
    #[error("embedding state at {path:?} is invalid: {source}")]
    InvalidEmbeddingState {
        path: PathBuf,
        #[source]
        source: serde_json::Error,
    },
    #[error("embedding provider `{provider}` with model `{model}` is not supported")]
    UnsupportedEmbeddingProvider { provider: String, model: String },
    #[error("embedding dimensions must be greater than zero, got {dimensions}")]
    InvalidEmbeddingDimensions { dimensions: usize },
    #[error("search mode `{mode}` is not supported by this retrieval path")]
    UnsupportedSearchMode { mode: String },
}

pub type Result<T> = std::result::Result<T, SmartQueryError>;
