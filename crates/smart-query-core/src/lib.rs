pub mod collection;
pub mod corpus;
pub mod embedding;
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
pub use crate::embedding::{
    CollectionEmbeddingFreshness, CollectionEmbeddingState, CollectionEmbeddingSummary,
    DEFAULT_EMBEDDING_DIMENSIONS, DEFAULT_EMBEDDING_MODEL, DEFAULT_EMBEDDING_PROVIDER,
    EMBEDDING_CHUNKING_STRATEGY, EMBEDDING_STATE_DIR, EMBEDDING_STATE_VERSION, EmbeddedChunk,
    EmbeddedDocument, EmbeddingBuildOptions, EmbeddingRunReport, EmbeddingSourceSnapshot,
    compare_embedding_summary_to_scan, embed_collection, embedding_state_path,
    load_collection_embedding_state, vector_search,
};
pub use crate::error::{Result, SmartQueryError};
pub use crate::query::{
    DEFAULT_SEARCH_LIMIT, MVP_COMMANDS, QueryRoutingPlan, SearchMode, SearchRequest,
    canonicalize_search_term, expand_default_vsearch_query_variants, expand_vector_query_variants,
    expand_vector_query_variants_with_intent, expand_vsearch_query_variants, is_search_filler_term,
    plan_query_routing,
};
pub use crate::result::{DocumentSlice, HitDisplayAnchor, HitSource, RawHit, SourceRange};
pub use crate::retrieval::{
    CorpusStats, ParsedTargetReference, corpus_stats, get_slice, lexical_search,
    list_collection_paths, list_document_paths,
};
