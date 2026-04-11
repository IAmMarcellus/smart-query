pub mod collection;
pub mod corpus;
pub mod error;
pub mod query;
pub mod result;
pub mod retrieval;

pub use crate::collection::{
    CollectionFileFreshness, CollectionFileFreshnessState, CollectionFileSummary,
    CollectionFreshnessReport, CollectionRecord, CollectionRegistry, CollectionScanSummary,
    ResolvedCollection, compare_collection_snapshot_to_live, qmd_glob_matches,
    scan_collection_record,
};
pub use crate::corpus::{LineMap, TextDocument, load_text_documents, load_text_documents_matching};
pub use crate::error::{Result, SmartQueryError};
pub use crate::query::{
    DEFAULT_SEARCH_LIMIT, MVP_COMMANDS, SearchMode, SearchRequest, canonicalize_search_term,
    is_search_filler_term,
};
pub use crate::result::{DocumentSlice, HitDisplayAnchor, HitSource, RawHit, SourceRange};
pub use crate::retrieval::{
    CorpusStats, ParsedTargetReference, corpus_stats, get_slice, lexical_search,
    list_collection_paths, list_document_paths,
};
