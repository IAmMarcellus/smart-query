pub mod collection;
pub mod corpus;
pub mod error;
pub mod query;
pub mod result;
pub mod retrieval;

pub use crate::collection::{
    CollectionFileSummary, CollectionRecord, CollectionRegistry, CollectionScanSummary,
    ResolvedCollection,
};
pub use crate::corpus::{LineMap, TextDocument, load_text_documents};
pub use crate::error::{Result, SmartQueryError};
pub use crate::query::{MVP_COMMANDS, SearchMode, SearchRequest};
pub use crate::result::{DocumentSlice, HitSource, RawHit, SourceRange};
pub use crate::retrieval::{
    CorpusStats, corpus_stats, get_slice, lexical_search, list_collection_paths,
    list_document_paths,
};
