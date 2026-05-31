use std::{fs, path::Path};

use clap::{CommandFactory, Parser};
use serde_json::Value;
use tempfile::tempdir;

use smart_query_core::{
    CollectionEmbeddingSummary, CollectionFileFreshness, CollectionFileFreshnessState,
    CollectionFileSummary, CollectionFreshnessReport, CollectionRecord, CollectionRegistry,
    CollectionScanSummary, DEFAULT_SEARCH_LIMIT, DocumentSlice, EmbeddingBuildOptions,
    EmbeddingSourceSnapshot, HitDisplayAnchor, HitSource, ParsedTargetReference, RawHit,
    SearchMode, SourceRange, TextDocument, embed_collection, expand_vector_query_variants,
    plan_query_routing,
};

use super::cli::{
    ChunkStrategy, Cli, Commands, CorpusArgs, DEFAULT_JSON_SEARCH_LIMIT,
    DEFAULT_MULTI_GET_MAX_BYTES, MultiGetOutputFormat, SearchOutputFormat,
};
use super::collection::{describe_update_embedding_state, describe_update_embedding_transition};
use super::corpus::{infer_single_collection_name_for_corpus_root, load_corpus_from};
use super::formatting::{PathFormatter, human_size};
use super::get::render_get_output;
use super::ls::{LsEntry, ls_entries_from_scan, render_ls_output};
use super::multi_get::{
    MultiGetRenderEntry, ResolvedMultiGetPlan, ResolvedMultiGetTarget,
    collect_missing_multi_get_targets, collection_name_from_target, collection_name_from_targets,
    expand_multi_get_targets, filter_runnable_multi_get_targets, multi_get_skip_reason,
    plan_multi_get_targets, plan_multi_get_targets_for_requested_targets,
    render_multi_get_csv_entries, render_multi_get_files, render_multi_get_files_entries,
    render_multi_get_json_entries, render_multi_get_markdown, render_multi_get_markdown_entries,
    render_multi_get_xml_entries, resolve_multi_get_targets,
};
use super::search::{
    build_search_hit_output, canonicalize_search_term, estimate_search_score,
    normalized_display_terms, render_search_output, round_qmd_score, score_percent_from_score,
};
use super::status::{
    CollectionFreshnessStatus, StatusCollection, StatusCollectionFile, StatusCollectionFreshness,
    StatusDevice, StatusIndex, StatusModels, StatusOutput, StatusRegistry, StatusRegistryHealth,
    build_status_collection, build_status_registry, collection_freshness_status,
    render_status_output,
};
use super::{QueryArgs, SearchArgs};
use super::{
    SearchHitOutput, compare_raw_hits_by_routing_score, expand_lexical_query_variants,
    merge_query_hits, ordered_missing_multi_get_targets, render_search_mode_from,
    render_vsearch_from, rerank_expand_single_term_hits,
    rerank_intent_structured_single_term_lexical_hits,
    rerank_intent_structured_single_term_lexical_hits_no_rerank,
    rerank_structured_single_term_lexical_hits,
    rerank_structured_single_term_lexical_hits_no_rerank, structured_multi_term_query_quality,
    vector_query_variants_for_execution, vsearch_query_variants_for_execution,
};
use super::{VsearchArgs, expand_lexical_query_variants_for_execution};

#[test]
fn root_help_describes_current_command_surface() {
    let mut command = Cli::command();
    let mut help = Vec::new();
    command
        .write_long_help(&mut help)
        .expect("root help should render");
    let help = String::from_utf8(help).expect("help should be valid utf-8");

    assert!(help.contains("Front-door query surface"));
    assert!(help.contains("Persisted-state vector search"));
    assert!(help.contains("Repair or remove untrusted persisted embedding state"));
}

#[test]
fn cleanup_help_request_routes_to_root_help() {
    assert!(super::cli::cleanup_help_routes_to_root_help(&[
        "smart-query".to_owned(),
        "cleanup".to_owned(),
        "--help".to_owned(),
    ]));
    assert!(super::cli::cleanup_help_routes_to_root_help(&[
        "smart-query".to_owned(),
        "cleanup".to_owned(),
        "-h".to_owned(),
    ]));
    assert!(!super::cli::cleanup_help_routes_to_root_help(&[
        "smart-query".to_owned(),
        "cleanup".to_owned(),
    ]));
    assert!(!super::cli::cleanup_help_routes_to_root_help(&[
        "smart-query".to_owned(),
        "search".to_owned(),
        "--help".to_owned(),
    ]));

    assert!(super::cli::query_help_routes_to_detailed_help(&[
        "smart-query".to_owned(),
        "query".to_owned(),
        "--help".to_owned(),
    ]));
    assert!(super::cli::query_help_routes_to_detailed_help(&[
        "smart-query".to_owned(),
        "query".to_owned(),
        "trustworthy retrieval".to_owned(),
        "-h".to_owned(),
    ]));
    assert!(!super::cli::query_help_routes_to_detailed_help(&[
        "smart-query".to_owned(),
        "search".to_owned(),
        "--help".to_owned(),
    ]));
}

#[test]
fn rendered_root_help_still_lists_cleanup_surface() {
    let help = super::cli::render_root_help().expect("root help should render");

    assert!(help.contains("Usage: smart-query <COMMAND>"));
    assert!(help.contains("cleanup     Repair or remove untrusted persisted embedding state"));
}

#[test]
fn query_help_describes_routed_retrieval_surface() {
    let help = super::cli::render_query_help().expect("query help should render");

    assert!(help.contains("merges in current persisted vector hits"));
    assert!(help.contains("Primary commands:"));
    assert!(help.contains("Collections & context:"));
    assert!(help.contains("Maintenance:"));
    assert!(help.contains("AI agents & integrations:"));
    assert!(help.contains("Global options:"));
    assert!(help.contains("Search options:"));
    assert!(help.contains("Embed/query options:"));
    assert!(help.contains("Multi-get options:"));
    assert!(
        help.contains(
            "qmd-specific mcp, skill, and bench CLI surfaces are not implemented here yet."
        )
    );
    assert!(help.contains("qmd-style --index and QMD_EDITOR_URI surfaces are not exposed"));
    assert!(help.contains("--collection <COLLECTION>"));
    assert!(help.contains("--chunk-strategy <CHUNK_STRATEGY>"));
    assert!(help.contains("--max-docs-per-batch <MAX_DOCS_PER_BATCH>"));
    assert!(help.contains("--max-batch-mb <MAX_BATCH_MB>"));
    assert!(help.contains("keep the merged rank score without the routed source bonus"));
    assert!(help.contains("Query syntax (smart-query query):"));
    assert!(help.contains("Examples:"));
    assert!(help.contains("Constraints:"));
    assert!(help.contains("Standalone expand queries cannot mix with typed lines."));
    assert!(help.contains("Each typed line must be single-line text with balanced quotes."));
}

#[test]
fn query_cli_accepts_batch_memory_compatibility_flags() {
    let cli = Cli::try_parse_from([
        "smart-query",
        "query",
        "trustworthy retrieval",
        "--max-docs-per-batch",
        "25",
        "--max-batch-mb",
        "64",
    ])
    .expect("query batch compatibility flags should parse");

    let Commands::Query(QueryArgs { search }) = cli.command else {
        panic!("expected query command");
    };

    assert_eq!(search.max_docs_per_batch, Some(25));
    assert_eq!(search.max_batch_mb, Some(64));
}

#[test]
fn search_help_surfaces_batch_memory_compatibility_flags() {
    let mut command = Cli::command();
    let search = command
        .find_subcommand_mut("search")
        .expect("search subcommand should exist");
    let mut help = Vec::new();
    search
        .write_long_help(&mut help)
        .expect("search help should render");
    let help = String::from_utf8(help).expect("help should be valid utf-8");

    assert!(help.contains("--max-docs-per-batch <MAX_DOCS_PER_BATCH>"));
    assert!(help.contains("--max-batch-mb <MAX_BATCH_MB>"));
}

#[test]
fn search_cli_accepts_batch_memory_compatibility_flags() {
    let cli = Cli::try_parse_from([
        "smart-query",
        "search",
        "trustworthy retrieval",
        "--max-docs-per-batch",
        "25",
        "--max-batch-mb",
        "64",
    ])
    .expect("search batch compatibility flags should parse");

    let Commands::Search(search) = cli.command else {
        panic!("expected search command");
    };

    assert_eq!(search.max_docs_per_batch, Some(25));
    assert_eq!(search.max_batch_mb, Some(64));
}

#[test]
fn cleanup_help_describes_safe_contract() {
    let mut command = Cli::command();
    let cleanup = command
        .find_subcommand_mut("cleanup")
        .expect("cleanup subcommand should exist");
    let mut help = Vec::new();
    cleanup
        .write_long_help(&mut help)
        .expect("cleanup help should render");
    let help = String::from_utf8(help).expect("help should be valid utf-8");

    assert!(help.contains("Without this flag, cleanup only reports what it would change"));
    assert!(help.contains("--apply"));
    assert!(help.contains("--collection <COLLECTION>"));
}

#[test]
fn search_help_documents_shared_corpus_flags() {
    let mut command = Cli::command();
    let search = command
        .find_subcommand_mut("search")
        .expect("search subcommand should exist");
    let mut help = Vec::new();
    search
        .write_long_help(&mut help)
        .expect("search help should render");
    let help = String::from_utf8(help).expect("help should be valid utf-8");

    assert!(help.contains("Read documents from this corpus root"));
    assert!(help.contains("Filter by one registered collection name"));
}

#[test]
fn embed_help_requires_registered_collection_and_omits_corpus_root() {
    let mut command = Cli::command();
    let embed = command
        .find_subcommand_mut("embed")
        .expect("embed subcommand should exist");
    let mut help = Vec::new();
    embed
        .write_long_help(&mut help)
        .expect("embed help should render");
    let help = String::from_utf8(help).expect("help should be valid utf-8");

    assert!(help.contains("Build embeddings for one registered collection"));
    assert!(help.contains("-f, --force"));
    assert!(help.contains("--chunk-strategy <CHUNK_STRATEGY>"));
    assert!(help.contains("possible values: auto, regex"));
    assert!(help.contains("--max-docs-per-batch <MAX_DOCS_PER_BATCH>"));
    assert!(help.contains("--max-batch-mb <MAX_BATCH_MB>"));
    assert!(!help.contains("--corpus-root"));

    let error = Cli::try_parse_from(["smart-query", "embed"])
        .expect_err("embed should require an explicit collection");
    let rendered = error.to_string();
    assert!(rendered.contains("--collection <COLLECTION>"));
}

#[test]
fn embed_cli_accepts_chunk_strategy_and_batch_memory_compatibility_flags() {
    let cli = Cli::try_parse_from([
        "smart-query",
        "embed",
        "-c",
        "sq-fixtures",
        "--chunk-strategy",
        "auto",
        "--max-docs-per-batch",
        "25",
        "--max-batch-mb",
        "64",
    ])
    .expect("embed chunk-strategy and batch compatibility flags should parse");

    let Commands::Embed(embed) = cli.command else {
        panic!("expected embed command");
    };

    assert_eq!(embed.chunk_strategy, Some(ChunkStrategy::Auto));
    assert_eq!(embed.max_docs_per_batch, Some(25));
    assert_eq!(embed.max_batch_mb, Some(64));
}

#[test]
fn vsearch_help_requires_registered_collection_and_omits_corpus_root() {
    let mut command = Cli::command();
    let vsearch = command
        .find_subcommand_mut("vsearch")
        .expect("vsearch subcommand should exist");
    let mut help = Vec::new();
    vsearch
        .write_long_help(&mut help)
        .expect("vsearch help should render");
    let help = String::from_utf8(help).expect("help should be valid utf-8");

    assert!(help.contains("Search one registered collection"));
    assert!(help.contains("--max-docs-per-batch <MAX_DOCS_PER_BATCH>"));
    assert!(help.contains("--max-batch-mb <MAX_BATCH_MB>"));
    assert!(!help.contains("--corpus-root"));

    let error = Cli::try_parse_from(["smart-query", "vsearch", "trustworthy retrieval"])
        .expect_err("vsearch should require an explicit collection");
    let rendered = error.to_string();
    assert!(rendered.contains("--collection <COLLECTION>"));
}

#[test]
fn vsearch_cli_accepts_batch_memory_compatibility_flags() {
    let cli = Cli::try_parse_from([
        "smart-query",
        "vsearch",
        "trustworthy retrieval",
        "-c",
        "sq-fixtures",
        "--max-docs-per-batch",
        "25",
        "--max-batch-mb",
        "64",
    ])
    .expect("vsearch batch compatibility flags should parse");

    let Commands::Vsearch(vsearch) = cli.command else {
        panic!("expected vsearch command");
    };

    assert_eq!(vsearch.max_docs_per_batch, Some(25));
    assert_eq!(vsearch.max_batch_mb, Some(64));
}

#[test]
fn vsearch_requires_current_collection_embeddings() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory\ntrustworthy retrieval\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    let error = render_vsearch_from(
        repo.path(),
        VsearchArgs {
            query: "trustworthy retrieval".to_owned(),
            limit: None,
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            collection: "sq-fixtures".to_owned(),
        },
    )
    .unwrap_err();

    assert!(error.contains("smart-query embed -c sq-fixtures"));
}

#[test]
fn query_without_current_embeddings_stays_lexical() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory\ntrustworthy retrieval\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "trustworthy retrieval".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    assert!(output.contains("\"hit_source\": \"Lexical\""));
    assert!(!output.contains("\"hit_source\": \"Hybrid\""));
}

#[test]
fn query_with_current_embeddings_merges_hits_as_hybrid() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory\ntrustworthy retrieval\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "trustworthy retrieval".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    assert!(output.contains("\"hit_source\": \"Hybrid\""));
}

#[test]
fn query_accepts_non_leading_mixed_case_intent_and_typed_prefixes_like_qmd_runtime() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory\nCell wants trustworthy retrieval over vague synthesis.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/release-checklist.md"),
        "# Release Checklist\nShip the Cargo workspace scaffold.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let lowercase = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "vec: trustworthy retrieval\nintent: comparison\nhyde: cargo".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let mixed_case = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "VeC: trustworthy retrieval\nINTENT: comparison\nHyDe: cargo".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    assert_eq!(mixed_case, lowercase);
}

#[test]
fn query_accepts_uppercase_expand_prefix_like_qmd_runtime() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory\ntrustworthy retrieval\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let lowercase = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "expand: retrieval".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let uppercase = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "EXPAND: retrieval".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    assert_eq!(uppercase, lowercase);
}

#[test]
fn query_rejects_empty_expand_prefix_like_qmd_runtime() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory\ntrustworthy retrieval\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    let error = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "expand:   ".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap_err();

    assert!(error.contains("expand: query must include text."));
}

#[test]
fn query_candidate_limit_caps_pre_merge_candidates_with_current_embeddings() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory\nCell wants trustworthy retrieval over vague synthesis.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/release-checklist.md"),
        "# Release Checklist\nShip the Cargo workspace scaffold.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/semantic-notes.md"),
        "# Semantic Notes\nReliable ranking matters when retrieval trust is thin.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let unlimited = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "expand: retrieval".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();
    let capped = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "expand: retrieval".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: Some(1),
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let unlimited_hits = serde_json::from_str::<Value>(&unlimited)
        .unwrap()
        .as_array()
        .cloned()
        .unwrap();
    let capped_hits = serde_json::from_str::<Value>(&capped)
        .unwrap()
        .as_array()
        .cloned()
        .unwrap();

    assert_eq!(unlimited_hits.len(), 2);
    assert_eq!(capped_hits.len(), 1);
    assert_eq!(unlimited_hits[0]["file"], capped_hits[0]["file"]);
    assert_eq!(
        unlimited_hits[0]["file"],
        "qmd://sq-fixtures/semantic-notes.md"
    );
    assert_eq!(
        unlimited_hits[1]["file"],
        "qmd://sq-fixtures/memory-notes.md"
    );
    assert_eq!(unlimited_hits[0]["hit_source"], "Hybrid");
    assert_eq!(capped_hits[0]["hit_source"], "Hybrid");
}

#[test]
fn query_typed_lex_and_vec_candidate_limit_caps_merged_hits_to_the_top_result() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/release-checklist.md"),
        "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "**/*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let capped = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "lex: ship\nvec: trustworthy retrieval".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: Some(1),
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let capped_hits = serde_json::from_str::<Value>(&capped)
        .unwrap()
        .as_array()
        .cloned()
        .unwrap();

    assert_eq!(capped_hits.len(), 1);
    assert_eq!(
        capped_hits[0]["file"],
        "qmd://sq-fixtures/release-checklist.md"
    );
    assert_eq!(capped_hits[0]["hit_source"], "Lexical");
}

#[test]
fn query_without_selected_collection_stays_lexical_even_when_embeddings_exist() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory\ntrustworthy retrieval\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "trustworthy retrieval".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: None,
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    assert!(output.contains("\"hit_source\": \"Lexical\""));
    assert!(!output.contains("\"hit_source\": \"Hybrid\""));
}

#[test]
fn query_falls_back_to_lexical_when_embeddings_are_stale() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory\ntrustworthy retrieval\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory\ntrustworthy retrieval\nnew drift line\n",
    )
    .unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "trustworthy retrieval".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    assert!(output.contains("\"hit_source\": \"Lexical\""));
    assert!(!output.contains("\"hit_source\": \"Hybrid\""));
}

#[test]
fn query_falls_back_to_lexical_when_embedding_summary_freshness_is_unknown() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory\ntrustworthy retrieval\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    let mut summary = registry.show("sq-fixtures").unwrap().embedding.unwrap();
    summary.source_snapshot = None;
    registry
        .set_embedding_summary("sq-fixtures", Some(summary))
        .unwrap();
    registry.save().unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "trustworthy retrieval".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    assert!(output.contains("\"hit_source\": \"Lexical\""));
    assert!(!output.contains("\"hit_source\": \"Hybrid\""));
}

#[test]
fn expand_query_lexical_variants_follow_current_qmd_like_single_term_family() {
    assert_eq!(
        expand_lexical_query_variants("retrieval"),
        vec![
            "retrieval".to_owned(),
            "definition of retrieval".to_owned(),
            "importance of retrieval".to_owned(),
            "ranking retrieval".to_owned(),
        ]
    );
}

#[test]
fn broader_expand_query_lexical_execution_variants_use_qmd_revealed_definition_branch() {
    assert_eq!(
        expand_lexical_query_variants_for_execution("retrieval", 6),
        vec!["definition of retrieval".to_owned()]
    );
}

#[test]
fn small_corpus_expand_query_lexical_execution_variants_keep_local_family() {
    assert_eq!(
        expand_lexical_query_variants_for_execution("retrieval", 3),
        vec![
            "retrieval".to_owned(),
            "definition of retrieval".to_owned(),
            "importance of retrieval".to_owned(),
            "ranking retrieval".to_owned(),
        ]
    );
}

#[test]
fn expand_query_vector_variants_follow_core_routing_plan_family() {
    assert_eq!(
        expand_vector_query_variants("retrieval"),
        vec![
            "retrieval".to_owned(),
            "definition of retrieval in various contexts".to_owned(),
            "importance of effective retrieval in research and development".to_owned(),
            "The topic of retrieval covers importance of effective retrieval in research and development"
                .to_owned(),
        ]
    );
}

#[test]
fn expand_query_execution_variants_reuse_the_routing_plan_family() {
    let query_plan = plan_query_routing("expand: retrieval").expect("expand query should parse");

    assert_eq!(
        vector_query_variants_for_execution(&query_plan, true),
        query_plan.vector_queries
    );
}

#[test]
fn query_expand_document_prunes_weak_secondary_only_vector_tails_with_current_embeddings() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory\nCell wants trustworthy retrieval over vague synthesis.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/release-checklist.md"),
        "# Release Checklist\nShip the Cargo workspace scaffold.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/semantic-notes.md"),
        "# Semantic Notes\nReliable ranking matters when retrieval trust is thin.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "expand: retrieval".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");

    assert_eq!(hits.len(), 2);
    assert_eq!(hits[0]["file"], "qmd://sq-fixtures/semantic-notes.md");
    assert_eq!(hits[0]["hit_source"], "Hybrid");
    assert_eq!(hits[1]["file"], "qmd://sq-fixtures/memory-notes.md");
    assert_eq!(hits[1]["hit_source"], "Hybrid");
}

#[test]
fn query_single_term_typed_vec_document_stays_on_the_primary_vector_hit() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory\nCell wants trustworthy retrieval over vague synthesis.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/release-checklist.md"),
        "# Release Checklist\nShip the Cargo workspace scaffold.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "vec: retrieval".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");

    assert_eq!(hits.len(), 1);
    assert_eq!(hits[0]["file"], "qmd://sq-fixtures/memory-notes.md");
    assert_eq!(hits[0]["hit_source"], "Vector");
}

#[test]
fn query_typed_lex_document_stays_lexical_even_with_current_embeddings() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory\ntrustworthy retrieval\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "lex: trustworthy retrieval".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    assert!(output.contains("\"hit_source\": \"Lexical\""));
    assert!(!output.contains("\"hit_source\": \"Hybrid\""));
    assert!(!output.contains("\"hit_source\": \"Vector\""));
}

#[test]
fn query_typed_vec_document_surfaces_vector_hits_with_current_embeddings() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory\ntrustworthy retrieval\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "vec: trustworthy retrieval".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    assert!(output.contains("\"hit_source\": \"Vector\""));
    assert!(!output.contains("\"hit_source\": \"Hybrid\""));
    assert!(!output.contains("\"hit_source\": \"Lexical\""));
}

#[test]
fn query_typed_multi_term_vec_all_prunes_weaker_secondary_only_tail_hits() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval stays visible\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\nimportance of effective trustworthy retrieval in research and development\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nrelease checklist and deployment chores\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "vec: trustworthy retrieval".to_owned(),
            limit: Some(5),
            all: true,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");
    let hit_files = hits
        .iter()
        .filter_map(|hit| hit["file"].as_str())
        .collect::<Vec<_>>();

    assert_eq!(hits.len(), 2);
    assert!(hit_files.contains(&"qmd://sq-fixtures/alpha.md"));
    assert!(hit_files.contains(&"qmd://sq-fixtures/beta.md"));
    assert!(!hit_files.contains(&"qmd://sq-fixtures/gamma.md"));
    assert_eq!(
        hit_files.iter().take(2).copied().collect::<Vec<_>>(),
        vec!["qmd://sq-fixtures/alpha.md", "qmd://sq-fixtures/beta.md"]
    );
}

#[test]
fn query_typed_multi_term_vec_default_rerank_matches_qmd_like_scores() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/release-checklist.md"),
        "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "**/*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "vec: path line mapping".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let hits: Value = serde_json::from_str(&output).unwrap();
    let hits = hits.as_array().expect("query json should be an array");

    assert_eq!(hits.len(), 2);
    assert_eq!(hits[0]["file"], "qmd://sq-fixtures/memory-notes.md");
    assert!((hits[0]["score"].as_f64().unwrap() - 0.93).abs() < 0.0001);
    assert_eq!(hits[1]["file"], "qmd://sq-fixtures/release-checklist.md");
    assert!((hits[1]["score"].as_f64().unwrap() - 0.51).abs() < 0.0001);
    assert_eq!(hits[0]["raw_score"].as_f64().unwrap(), 0.36927447);
    assert_eq!(hits[1]["raw_score"].as_f64().unwrap(), 0.2407717);
}

#[test]
fn query_typed_multi_term_vec_all_matches_qmd_like_scores() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/release-checklist.md"),
        "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "**/*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "vec: path line mapping".to_owned(),
            limit: Some(5),
            all: true,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let hits: Value = serde_json::from_str(&output).unwrap();
    let hits = hits.as_array().expect("query json should be an array");

    assert_eq!(hits.len(), 2);
    assert_eq!(hits[0]["file"], "qmd://sq-fixtures/memory-notes.md");
    assert!((hits[0]["score"].as_f64().unwrap() - 0.93).abs() < 0.0001);
    assert_eq!(hits[1]["file"], "qmd://sq-fixtures/release-checklist.md");
    assert!((hits[1]["score"].as_f64().unwrap() - 0.51).abs() < 0.0001);
    assert_eq!(hits[0]["raw_score"].as_f64().unwrap(), 0.36927447);
    assert_eq!(hits[1]["raw_score"].as_f64().unwrap(), 0.2407717);
}

#[test]
fn query_typed_multi_term_vec_and_hyde_default_rerank_matches_qmd_like_scores() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/release-checklist.md"),
        "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "**/*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "vec: trustworthy retrieval\nhyde: cargo".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let hits: Value = serde_json::from_str(&output).unwrap();
    let hits = hits.as_array().expect("query json should be an array");

    assert_eq!(hits.len(), 2);
    assert_eq!(hits[0]["file"], "qmd://sq-fixtures/memory-notes.md");
    assert!((hits[0]["score"].as_f64().unwrap() - 0.93).abs() < 0.0001);
    assert_eq!(hits[1]["file"], "qmd://sq-fixtures/release-checklist.md");
    assert!((hits[1]["score"].as_f64().unwrap() - 0.5).abs() < 0.0001);
    assert_eq!(hits[0]["raw_score"].as_f64().unwrap(), 0.50000775);
    assert_eq!(hits[1]["raw_score"].as_f64().unwrap(), 0.2085144);
}

#[test]
fn query_typed_hyde_then_vec_preserves_secondary_matched_line() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/release-checklist.md"),
        "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "**/*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "hyde: cargo\nvec: trustworthy retrieval".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let hits: Value = serde_json::from_str(&output).unwrap();
    let hits = hits.as_array().expect("query json should be an array");

    assert_eq!(hits.len(), 2);
    assert_eq!(hits[0]["file"], "qmd://sq-fixtures/release-checklist.md");
    assert!((hits[0]["score"].as_f64().unwrap() - 0.88).abs() < 0.0001);
    assert_eq!(hits[0]["source"]["start_line"].as_u64().unwrap(), 1);
    assert_eq!(
        hits[0]["snippet"].as_str().unwrap(),
        "@@ -1,3 @@ (0 before, 3 after)\n# Release Checklist\n\nShip the Cargo workspace scaffold."
    );
    assert_eq!(hits[1]["file"], "qmd://sq-fixtures/memory-notes.md");
    assert!((hits[1]["score"].as_f64().unwrap() - 0.56).abs() < 0.0001);
    assert_eq!(hits[1]["source"]["start_line"].as_u64().unwrap(), 3);
    assert!(
        hits[1]["raw_snippet"]
            .as_str()
            .unwrap_or_default()
            .contains("Cell wants trustworthy retrieval over vague synthesis.")
    );
    assert_eq!(hits[0]["raw_score"].as_f64().unwrap(), 0.2085144);
    assert_eq!(hits[1]["raw_score"].as_f64().unwrap(), 0.50000775);
}

#[test]
fn query_typed_multi_term_vec_and_hyde_all_matches_qmd_like_scores() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/release-checklist.md"),
        "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "**/*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "vec: trustworthy retrieval\nhyde: cargo".to_owned(),
            limit: Some(5),
            all: true,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let hits: Value = serde_json::from_str(&output).unwrap();
    let hits = hits.as_array().expect("query json should be an array");

    assert_eq!(hits.len(), 2);
    assert_eq!(hits[0]["file"], "qmd://sq-fixtures/memory-notes.md");
    assert!((hits[0]["score"].as_f64().unwrap() - 0.93).abs() < 0.0001);
    assert_eq!(hits[1]["file"], "qmd://sq-fixtures/release-checklist.md");
    assert!((hits[1]["score"].as_f64().unwrap() - 0.5).abs() < 0.0001);
    assert_eq!(hits[0]["raw_score"].as_f64().unwrap(), 0.50000775);
    assert_eq!(hits[1]["raw_score"].as_f64().unwrap(), 0.2085144);
}

#[test]
fn query_intent_typed_vec_and_hyde_default_rerank_matches_qmd_like_scores() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/release-checklist.md"),
        "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "**/*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "intent: comparison\nvec: trustworthy retrieval\nhyde: cargo".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let hits: Value = serde_json::from_str(&output).unwrap();
    let hits = hits.as_array().expect("query json should be an array");

    assert_eq!(hits.len(), 2);
    assert_eq!(hits[0]["file"], "qmd://sq-fixtures/memory-notes.md");
    assert!((hits[0]["score"].as_f64().unwrap() - 0.93).abs() < 0.0001);
    assert_eq!(hits[1]["file"], "qmd://sq-fixtures/release-checklist.md");
    assert!((hits[1]["score"].as_f64().unwrap() - 0.5).abs() < 0.0001);
    assert_eq!(hits[0]["raw_score"].as_f64().unwrap(), 0.50000775);
    assert_eq!(hits[1]["raw_score"].as_f64().unwrap(), 0.2085144);
}

#[test]
fn query_intent_lex_and_vec_default_rerank_matches_qmd_like_scores() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/release-checklist.md"),
        "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "**/*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "intent: comparison\nlex: cargo\nvec: trustworthy retrieval".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let hits: Value = serde_json::from_str(&output).unwrap();
    let hits = hits.as_array().expect("query json should be an array");

    assert_eq!(hits.len(), 2);
    assert_eq!(hits[0]["file"], "qmd://sq-fixtures/release-checklist.md");
    assert_eq!(hits[0]["hit_source"], "Lexical");
    assert!((hits[0]["score"].as_f64().unwrap() - 0.88).abs() < 0.0001);
    assert_eq!(hits[1]["file"], "qmd://sq-fixtures/memory-notes.md");
    assert_eq!(hits[1]["hit_source"], "Vector");
    assert!((hits[1]["score"].as_f64().unwrap() - 0.5).abs() < 0.0001);
}

#[test]
fn query_typed_document_routes_lexical_and_vector_branches_independently() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory\nCell wants trustworthy retrieval over vague synthesis.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/release-checklist.md"),
        "# Release Checklist\nShip the Cargo workspace scaffold.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "lex: ship\nvec: trustworthy retrieval".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");

    assert_eq!(hits.len(), 2);
    assert_eq!(hits[0]["file"], "qmd://sq-fixtures/release-checklist.md");
    assert_eq!(hits[0]["hit_source"], "Lexical");
    assert_eq!(hits[1]["file"], "qmd://sq-fixtures/memory-notes.md");
    assert_eq!(hits[1]["hit_source"], "Vector");
}

#[test]
fn query_multi_line_vector_document_prefers_primary_vector_line_when_ranks_tie() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/release-checklist.md"),
        "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "vec: retrieval\nvec: cargo".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");

    assert_eq!(hits.len(), 2);
    assert_eq!(hits[0]["file"], "qmd://sq-fixtures/memory-notes.md");
    assert_eq!(hits[0]["hit_source"], "Vector");
    assert_eq!(hits[1]["file"], "qmd://sq-fixtures/release-checklist.md");
    assert_eq!(hits[1]["hit_source"], "Vector");
}

#[test]
fn query_multi_line_hyde_document_preserves_secondary_matched_line() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/release-checklist.md"),
        "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "**/*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "hyde: retrieval\nhyde: cargo".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");

    assert_eq!(hits.len(), 2);
    assert_eq!(hits[0]["file"], "qmd://sq-fixtures/memory-notes.md");
    assert_eq!(hits[1]["file"], "qmd://sq-fixtures/release-checklist.md");
    assert_eq!(hits[1]["source"]["start_line"], 3);
    assert!(
        hits[1]["raw_snippet"]
            .as_str()
            .unwrap_or_default()
            .contains("Ship the Cargo workspace scaffold.")
    );
}

#[test]
fn query_multi_line_vector_document_candidate_limit_caps_merged_hits_to_the_top_result() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/release-checklist.md"),
        "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "**/*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "vec: retrieval\nvec: cargo".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: Some(1),
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");

    assert_eq!(hits.len(), 1);
    assert_eq!(hits[0]["file"], "qmd://sq-fixtures/memory-notes.md");
    assert_eq!(hits[0]["hit_source"], "Vector");
}

#[test]
fn query_multi_line_hyde_document_candidate_limit_caps_merged_hits_to_the_top_result() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/release-checklist.md"),
        "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "**/*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "hyde: retrieval\nhyde: cargo".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: Some(1),
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");

    assert_eq!(hits.len(), 1);
    assert_eq!(hits[0]["file"], "qmd://sq-fixtures/memory-notes.md");
    assert_eq!(hits[0]["hit_source"], "Vector");
}

#[test]
fn query_multi_line_hyde_document_no_rerank_uses_final_merged_rank_scores() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/release-checklist.md"),
        "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "**/*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let default_output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "hyde: retrieval\nhyde: cargo".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();
    let no_rerank_output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "hyde: retrieval\nhyde: cargo".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: true,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let default_hits: Value = serde_json::from_str(&default_output).unwrap();
    let no_rerank_hits: Value = serde_json::from_str(&no_rerank_output).unwrap();
    let default_hits = default_hits
        .as_array()
        .expect("query json should be an array");
    let no_rerank_hits = no_rerank_hits
        .as_array()
        .expect("query json should be an array");

    assert_eq!(default_hits.len(), 2);
    assert_eq!(no_rerank_hits.len(), 2);
    assert_eq!(default_hits[0]["file"], no_rerank_hits[0]["file"]);
    assert_eq!(default_hits[1]["file"], no_rerank_hits[1]["file"]);
    assert!(default_hits[0]["score"].as_f64().unwrap() < 1.0);
    assert_eq!(no_rerank_hits[0]["score"].as_f64().unwrap(), 1.0);
    assert_eq!(no_rerank_hits[1]["score"].as_f64().unwrap(), 0.5);
    assert_eq!(default_hits[0]["raw_score"], no_rerank_hits[0]["raw_score"]);
    assert_eq!(default_hits[1]["raw_score"], no_rerank_hits[1]["raw_score"]);
    assert_eq!(
        no_rerank_hits[1]["source"]["start_line"].as_u64().unwrap(),
        3
    );
}

#[test]
fn query_structured_hybrid_hit_stays_ahead_of_vector_only_hits_after_multi_line_vector_merge() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/release-checklist.md"),
        "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "lex: cargo workspace\nvec: retrieval\nvec: cargo".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");

    assert_eq!(hits.len(), 2);
    assert_eq!(hits[0]["file"], "qmd://sq-fixtures/release-checklist.md");
    assert_eq!(hits[0]["hit_source"], "Hybrid");
    assert_eq!(hits[1]["file"], "qmd://sq-fixtures/memory-notes.md");
    assert_eq!(hits[1]["hit_source"], "Vector");
}

fn query_merge_test_hit(
    path: &str,
    start_line: usize,
    score: f32,
    snippet: &str,
    hit_source: HitSource,
    display_anchor: HitDisplayAnchor,
) -> RawHit {
    RawHit {
        source: SourceRange {
            path: path.to_owned(),
            start_line,
            end_line: start_line,
        },
        score,
        routing_score: None,
        snippet: snippet.to_owned(),
        hit_source,
        display_anchor,
    }
}

#[test]
fn query_merge_uses_rank_based_ordering_across_hybrid_and_single_source_hits() {
    let merged = merge_query_hits(
        vec![
            query_merge_test_hit(
                "fixtures/corpus/bravo.md",
                1,
                10.0,
                "lexical bravo",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
            query_merge_test_hit(
                "fixtures/corpus/charlie.md",
                1,
                9.0,
                "lexical charlie",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
            query_merge_test_hit(
                "fixtures/corpus/alpha.md",
                7,
                8.0,
                "lexical alpha",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
        ],
        vec![
            query_merge_test_hit(
                "fixtures/corpus/alpha.md",
                2,
                0.7,
                "vector alpha",
                HitSource::Vector,
                HitDisplayAnchor::BodyStart,
            ),
            query_merge_test_hit(
                "fixtures/corpus/delta.md",
                1,
                0.6,
                "vector delta",
                HitSource::Vector,
                HitDisplayAnchor::MatchedLine,
            ),
            query_merge_test_hit(
                "fixtures/corpus/echo.md",
                1,
                0.5,
                "vector echo",
                HitSource::Vector,
                HitDisplayAnchor::MatchedLine,
            ),
        ],
        false,
    );

    assert_eq!(merged.len(), 5);
    assert_eq!(merged[0].source.path, "fixtures/corpus/bravo.md");
    assert_eq!(merged[1].source.path, "fixtures/corpus/alpha.md");
    assert_eq!(merged[1].hit_source, HitSource::Hybrid);
    assert_eq!(merged[2].source.path, "fixtures/corpus/charlie.md");
    assert_eq!(merged[3].source.path, "fixtures/corpus/delta.md");
}

#[test]
fn query_merge_preserves_lexical_anchor_for_hybrid_hits() {
    let merged = merge_query_hits(
        vec![query_merge_test_hit(
            "fixtures/corpus/alpha.md",
            7,
            8.0,
            "lexical alpha",
            HitSource::Lexical,
            HitDisplayAnchor::MatchedLine,
        )],
        vec![query_merge_test_hit(
            "fixtures/corpus/alpha.md",
            2,
            0.7,
            "vector alpha",
            HitSource::Vector,
            HitDisplayAnchor::BodyStart,
        )],
        false,
    );

    assert_eq!(merged.len(), 1);
    assert_eq!(merged[0].hit_source, HitSource::Hybrid);
    assert_eq!(merged[0].source.start_line, 7);
    assert_eq!(merged[0].display_anchor, HitDisplayAnchor::MatchedLine);
    assert_eq!(merged[0].snippet, "lexical alpha");
    assert!((merged[0].score - 8.0).abs() < f32::EPSILON);
    assert!((merged[0].routing_score.unwrap_or_default() - 0.88).abs() < f32::EPSILON);
}

#[test]
fn query_merge_no_rerank_preserves_fused_rank_score() {
    let merged = merge_query_hits(
        vec![query_merge_test_hit(
            "fixtures/corpus/alpha.md",
            7,
            8.0,
            "lexical alpha",
            HitSource::Lexical,
            HitDisplayAnchor::MatchedLine,
        )],
        vec![query_merge_test_hit(
            "fixtures/corpus/alpha.md",
            2,
            0.7,
            "vector alpha",
            HitSource::Vector,
            HitDisplayAnchor::BodyStart,
        )],
        true,
    );

    assert_eq!(merged.len(), 1);
    assert_eq!(merged[0].hit_source, HitSource::Hybrid);
    assert!((merged[0].routing_score.unwrap_or_default() - 1.0).abs() < f32::EPSILON);
}

#[test]
fn query_merge_no_rerank_uses_reciprocal_final_rank_scores_for_mixed_routes() {
    let merged = merge_query_hits(
        vec![
            query_merge_test_hit(
                "fixtures/corpus/alpha.md",
                2,
                9.0,
                "lexical alpha",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
            query_merge_test_hit(
                "fixtures/corpus/beta.md",
                4,
                6.0,
                "lexical beta",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
        ],
        vec![
            query_merge_test_hit(
                "fixtures/corpus/alpha.md",
                2,
                0.95,
                "vector alpha",
                HitSource::Vector,
                HitDisplayAnchor::BodyStart,
            ),
            query_merge_test_hit(
                "fixtures/corpus/gamma.md",
                3,
                0.8,
                "vector gamma",
                HitSource::Vector,
                HitDisplayAnchor::BodyStart,
            ),
        ],
        true,
    );

    assert_eq!(merged.len(), 3);
    assert_eq!(merged[0].source.path, "fixtures/corpus/alpha.md");
    assert_eq!(merged[1].source.path, "fixtures/corpus/beta.md");
    assert_eq!(merged[2].source.path, "fixtures/corpus/gamma.md");
    assert_eq!(merged[0].routing_score, Some(1.0));
    assert_eq!(merged[1].routing_score, Some(0.5));
    assert_eq!(merged[2].routing_score, Some(0.33));
}

#[test]
fn query_intent_single_term_lexical_rerank_matches_maintained_qmd_like_order_and_scores() {
    let reranked = rerank_intent_structured_single_term_lexical_hits(
        vec![
            query_merge_test_hit(
                "fixtures/corpus-vsearch-query-shaped/zeta.md",
                2,
                0.87,
                "trustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
            query_merge_test_hit(
                "fixtures/corpus-vsearch-query-shaped/delta.md",
                2,
                0.87,
                "The topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
            query_merge_test_hit(
                "fixtures/corpus-vsearch-query-shaped/epsilon.md",
                2,
                0.87,
                "trustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
            query_merge_test_hit(
                "fixtures/corpus-vsearch-query-shaped/alpha.md",
                2,
                0.87,
                "trustworthy retrieval keeps primary intent obvious.",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
            query_merge_test_hit(
                "fixtures/corpus-vsearch-query-shaped/beta.md",
                2,
                0.87,
                "definition of trustworthy retrieval in research contexts with retrieval notes.",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
            query_merge_test_hit(
                "fixtures/corpus-vsearch-query-shaped/gamma.md",
                2,
                0.87,
                "importance of effective trustworthy in research and development.",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
        ],
        "trustworthy",
    );

    let hit_paths = reranked
        .iter()
        .map(|hit| hit.source.path.as_str())
        .collect::<Vec<_>>();
    let hit_scores = reranked
        .iter()
        .map(|hit| hit.routing_score.expect("reranked score should be present"))
        .collect::<Vec<_>>();

    assert_eq!(
        hit_paths,
        vec![
            "fixtures/corpus-vsearch-query-shaped/zeta.md",
            "fixtures/corpus-vsearch-query-shaped/epsilon.md",
            "fixtures/corpus-vsearch-query-shaped/alpha.md",
            "fixtures/corpus-vsearch-query-shaped/delta.md",
            "fixtures/corpus-vsearch-query-shaped/gamma.md",
            "fixtures/corpus-vsearch-query-shaped/beta.md",
        ]
    );
    assert_eq!(hit_scores, vec![0.93, 0.55, 0.43, 0.39, 0.33, 0.33]);
}

#[test]
fn query_intent_single_term_lexical_no_rerank_matches_maintained_qmd_like_order_and_scores() {
    let reranked = rerank_intent_structured_single_term_lexical_hits_no_rerank(
        vec![
            query_merge_test_hit(
                "fixtures/corpus-vsearch-query-shaped/zeta.md",
                2,
                0.87,
                "trustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
            query_merge_test_hit(
                "fixtures/corpus-vsearch-query-shaped/delta.md",
                2,
                0.87,
                "The topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
            query_merge_test_hit(
                "fixtures/corpus-vsearch-query-shaped/epsilon.md",
                2,
                0.87,
                "trustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
            query_merge_test_hit(
                "fixtures/corpus-vsearch-query-shaped/alpha.md",
                2,
                0.87,
                "trustworthy retrieval keeps primary intent obvious.",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
            query_merge_test_hit(
                "fixtures/corpus-vsearch-query-shaped/beta.md",
                2,
                0.87,
                "definition of trustworthy retrieval in research contexts with retrieval notes.",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
            query_merge_test_hit(
                "fixtures/corpus-vsearch-query-shaped/gamma.md",
                2,
                0.87,
                "importance of effective trustworthy in research and development.",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
        ],
        "trustworthy",
    );

    let hit_paths = reranked
        .iter()
        .map(|hit| hit.source.path.as_str())
        .collect::<Vec<_>>();
    let hit_scores = reranked
        .iter()
        .map(|hit| hit.routing_score.expect("reranked score should be present"))
        .collect::<Vec<_>>();

    assert_eq!(
        hit_paths,
        vec![
            "fixtures/corpus-vsearch-query-shaped/zeta.md",
            "fixtures/corpus-vsearch-query-shaped/epsilon.md",
            "fixtures/corpus-vsearch-query-shaped/delta.md",
            "fixtures/corpus-vsearch-query-shaped/alpha.md",
            "fixtures/corpus-vsearch-query-shaped/gamma.md",
            "fixtures/corpus-vsearch-query-shaped/beta.md",
        ]
    );
    assert_eq!(hit_scores, vec![1.0, 0.5, 0.33, 0.25, 0.2, 0.17]);
}

#[test]
fn query_structured_single_term_lexical_rerank_matches_maintained_qmd_like_order_and_scores() {
    let reranked = rerank_structured_single_term_lexical_hits(
        vec![
            query_merge_test_hit(
                "fixtures/corpus-vsearch-query-shaped/zeta.md",
                2,
                0.87,
                "trustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
            query_merge_test_hit(
                "fixtures/corpus-vsearch-query-shaped/delta.md",
                2,
                0.87,
                "The topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
            query_merge_test_hit(
                "fixtures/corpus-vsearch-query-shaped/epsilon.md",
                2,
                0.87,
                "trustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
            query_merge_test_hit(
                "fixtures/corpus-vsearch-query-shaped/alpha.md",
                2,
                0.87,
                "trustworthy retrieval keeps primary intent obvious.",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
            query_merge_test_hit(
                "fixtures/corpus-vsearch-query-shaped/beta.md",
                2,
                0.87,
                "definition of trustworthy retrieval in research contexts with retrieval notes.",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
            query_merge_test_hit(
                "fixtures/corpus-vsearch-query-shaped/gamma.md",
                2,
                0.87,
                "importance of effective trustworthy in research and development.",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
        ],
        "trustworthy",
    );

    let hit_paths = reranked
        .iter()
        .map(|hit| hit.source.path.as_str())
        .collect::<Vec<_>>();
    let hit_scores = reranked
        .iter()
        .map(|hit| hit.routing_score.expect("reranked score should be present"))
        .collect::<Vec<_>>();

    assert_eq!(
        hit_paths,
        vec![
            "fixtures/corpus-vsearch-query-shaped/zeta.md",
            "fixtures/corpus-vsearch-query-shaped/epsilon.md",
            "fixtures/corpus-vsearch-query-shaped/alpha.md",
            "fixtures/corpus-vsearch-query-shaped/delta.md",
            "fixtures/corpus-vsearch-query-shaped/gamma.md",
            "fixtures/corpus-vsearch-query-shaped/beta.md",
        ]
    );
    assert_eq!(hit_scores, vec![0.93, 0.56, 0.44, 0.42, 0.39, 0.38]);
}

#[test]
fn query_structured_single_term_lexical_no_rerank_matches_maintained_qmd_like_order_and_scores() {
    let reranked = rerank_structured_single_term_lexical_hits_no_rerank(
        vec![
            query_merge_test_hit(
                "fixtures/corpus-vsearch-query-shaped/zeta.md",
                2,
                0.87,
                "trustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
            query_merge_test_hit(
                "fixtures/corpus-vsearch-query-shaped/delta.md",
                2,
                0.87,
                "The topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
            query_merge_test_hit(
                "fixtures/corpus-vsearch-query-shaped/epsilon.md",
                2,
                0.87,
                "trustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
            query_merge_test_hit(
                "fixtures/corpus-vsearch-query-shaped/alpha.md",
                2,
                0.87,
                "trustworthy retrieval keeps primary intent obvious.",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
            query_merge_test_hit(
                "fixtures/corpus-vsearch-query-shaped/beta.md",
                2,
                0.87,
                "definition of trustworthy retrieval in research contexts with retrieval notes.",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
            query_merge_test_hit(
                "fixtures/corpus-vsearch-query-shaped/gamma.md",
                2,
                0.87,
                "importance of effective trustworthy in research and development.",
                HitSource::Lexical,
                HitDisplayAnchor::MatchedLine,
            ),
        ],
        "trustworthy",
    );

    let hit_paths = reranked
        .iter()
        .map(|hit| hit.source.path.as_str())
        .collect::<Vec<_>>();
    let hit_scores = reranked
        .iter()
        .map(|hit| hit.routing_score.expect("reranked score should be present"))
        .collect::<Vec<_>>();

    assert_eq!(
        hit_paths,
        vec![
            "fixtures/corpus-vsearch-query-shaped/zeta.md",
            "fixtures/corpus-vsearch-query-shaped/epsilon.md",
            "fixtures/corpus-vsearch-query-shaped/delta.md",
            "fixtures/corpus-vsearch-query-shaped/alpha.md",
            "fixtures/corpus-vsearch-query-shaped/gamma.md",
            "fixtures/corpus-vsearch-query-shaped/beta.md",
        ]
    );
    assert_eq!(hit_scores, vec![1.0, 0.5, 0.33, 0.25, 0.2, 0.17]);
}

#[test]
fn query_merge_keeps_vector_only_hits_alongside_lexical_only_hits() {
    let merged = merge_query_hits(
        vec![query_merge_test_hit(
            "fixtures/corpus/alpha.md",
            4,
            6.0,
            "lexical alpha",
            HitSource::Lexical,
            HitDisplayAnchor::MatchedLine,
        )],
        vec![query_merge_test_hit(
            "fixtures/corpus/beta.md",
            2,
            0.8,
            "vector beta",
            HitSource::Vector,
            HitDisplayAnchor::BodyStart,
        )],
        false,
    );

    assert_eq!(merged.len(), 2);
    assert_eq!(merged[0].source.path, "fixtures/corpus/alpha.md");
    assert_eq!(merged[0].hit_source, HitSource::Lexical);
    assert_eq!(merged[1].source.path, "fixtures/corpus/beta.md");
    assert_eq!(merged[1].hit_source, HitSource::Vector);
    assert_eq!(merged[1].source.start_line, 2);
    assert_eq!(merged[1].display_anchor, HitDisplayAnchor::BodyStart);
}

#[test]
fn query_front_door_preserves_hybrid_and_vector_only_hits_with_current_embeddings() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval stays visible\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ntrustworthy release notes stay readable\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nretrieval quality matters in practice\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "trustworthy retrieval".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: serde_json::Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");

    assert_eq!(hits.len(), 3);
    assert_eq!(hits[0]["file"], "qmd://sq-fixtures/alpha.md");
    assert_eq!(hits[0]["hit_source"], "Hybrid");
    assert_eq!(hits[0]["source"]["start_line"], 2);
    assert!(
        hits[0]["snippet"]
            .as_str()
            .unwrap_or_default()
            .contains("trustworthy retrieval stays visible")
    );

    let hits_by_file = hits
        .iter()
        .map(|hit| {
            (
                hit["file"].as_str().unwrap().to_owned(),
                hit["hit_source"].as_str().unwrap().to_owned(),
            )
        })
        .collect::<std::collections::BTreeMap<_, _>>();
    assert_eq!(
        hits_by_file
            .get("qmd://sq-fixtures/alpha.md")
            .map(String::as_str),
        Some("Hybrid")
    );
    assert_eq!(
        hits_by_file
            .get("qmd://sq-fixtures/beta.md")
            .map(String::as_str),
        Some("Vector")
    );
    assert_eq!(
        hits_by_file
            .get("qmd://sq-fixtures/gamma.md")
            .map(String::as_str),
        Some("Vector")
    );
}

#[test]
fn query_structured_vector_scores_use_routed_ordering_while_preserving_raw_vector_scores() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/release-checklist.md"),
        "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "vec: retrieval\nvec: cargo".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");

    assert_eq!(hits.len(), 2);
    assert!(hits[0]["score"].as_f64().unwrap() > hits[0]["raw_score"].as_f64().unwrap());
    assert!(hits[1]["score"].as_f64().unwrap() > hits[1]["raw_score"].as_f64().unwrap());
    assert!(hits[0]["score"].as_f64().unwrap() > hits[1]["score"].as_f64().unwrap());
}

#[test]
fn query_hybrid_scores_use_routed_ordering_while_preserving_underlying_raw_scores() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval stays visible\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ntrustworthy release notes stay readable\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nretrieval quality matters in practice\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "trustworthy retrieval".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");
    let hybrid = hits
        .iter()
        .find(|hit| hit["hit_source"] == "Hybrid")
        .expect("hybrid hit should exist");

    assert_ne!(
        hybrid["score"].as_f64().unwrap(),
        hybrid["raw_score"].as_f64().unwrap()
    );
}

#[test]
fn query_no_rerank_uses_unadjusted_rank_scores_for_routed_hits() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory\nCell wants trustworthy retrieval over vague synthesis.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/release-checklist.md"),
        "# Release Checklist\nShip the Cargo workspace scaffold.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/semantic-notes.md"),
        "# Semantic Notes\nReliable ranking matters when retrieval trust is thin.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let default_output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "expand: retrieval".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();
    let no_rerank_output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "expand: retrieval".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: true,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let default_hits: Value = serde_json::from_str(&default_output).unwrap();
    let no_rerank_hits: Value = serde_json::from_str(&no_rerank_output).unwrap();
    let default_hits = default_hits
        .as_array()
        .expect("query json should be an array");
    let no_rerank_hits = no_rerank_hits
        .as_array()
        .expect("query json should be an array");

    assert_eq!(default_hits.len(), 2);
    assert_eq!(no_rerank_hits.len(), 2);
    assert_eq!(
        default_hits[0]["file"],
        "qmd://sq-fixtures/semantic-notes.md"
    );
    assert_eq!(default_hits[1]["file"], "qmd://sq-fixtures/memory-notes.md");
    assert_eq!(no_rerank_hits[0]["file"], default_hits[0]["file"]);
    assert_eq!(no_rerank_hits[1]["file"], default_hits[1]["file"]);
    assert_eq!(default_hits[0]["score"].as_f64().unwrap(), 0.88);
    assert_eq!(default_hits[1]["score"].as_f64().unwrap(), 0.5);
    assert_eq!(no_rerank_hits[0]["score"].as_f64().unwrap(), 1.0);
    assert_eq!(no_rerank_hits[1]["score"].as_f64().unwrap(), 0.5);
    assert_eq!(default_hits[0]["raw_score"], no_rerank_hits[0]["raw_score"]);
}

#[test]
fn query_typed_lex_and_vec_no_rerank_uses_final_merged_rank_scores() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/release-checklist.md"),
        "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "**/*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let no_rerank_output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "lex: ship\nvec: trustworthy retrieval".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: true,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let no_rerank_hits: Value = serde_json::from_str(&no_rerank_output).unwrap();
    let no_rerank_hits = no_rerank_hits
        .as_array()
        .expect("query json should be an array");

    assert_eq!(no_rerank_hits.len(), 2);
    assert_eq!(
        no_rerank_hits[0]["file"],
        "qmd://sq-fixtures/release-checklist.md"
    );
    assert_eq!(
        no_rerank_hits[1]["file"],
        "qmd://sq-fixtures/memory-notes.md"
    );
    assert_eq!(no_rerank_hits[0]["score"].as_f64().unwrap(), 1.0);
    assert_eq!(no_rerank_hits[1]["score"].as_f64().unwrap(), 0.5);
}

#[test]
fn query_typed_lex_vec_and_hyde_no_rerank_uses_final_merged_rank_scores() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/release-checklist.md"),
        "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "**/*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let no_rerank_output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "lex: trustworthy\nvec: retrieval\nhyde: cargo".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: true,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let no_rerank_hits: Value = serde_json::from_str(&no_rerank_output).unwrap();
    let no_rerank_hits = no_rerank_hits
        .as_array()
        .expect("query json should be an array");

    assert_eq!(no_rerank_hits.len(), 2);
    assert_eq!(
        no_rerank_hits[0]["file"],
        "qmd://sq-fixtures/memory-notes.md"
    );
    assert_eq!(
        no_rerank_hits[1]["file"],
        "qmd://sq-fixtures/release-checklist.md"
    );
    assert_eq!(no_rerank_hits[0]["hit_source"], "Hybrid");
    assert_eq!(no_rerank_hits[1]["hit_source"], "Vector");
    assert_eq!(no_rerank_hits[0]["score"].as_f64().unwrap(), 1.0);
    assert_eq!(no_rerank_hits[1]["score"].as_f64().unwrap(), 0.5);
}

#[test]
fn query_typed_lex_and_vec_default_rerank_scales_single_source_scores_by_final_merged_rank() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/release-checklist.md"),
        "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "**/*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "lex: cargo workspace\nvec: retrieval".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let hits: Value = serde_json::from_str(&output).unwrap();
    let hits = hits.as_array().expect("query json should be an array");

    assert_eq!(hits.len(), 2);
    assert_eq!(hits[0]["file"], "qmd://sq-fixtures/release-checklist.md");
    assert_eq!(hits[0]["hit_source"], "Lexical");
    assert!((hits[0]["score"].as_f64().unwrap() - 0.88).abs() < f64::EPSILON);
    assert_eq!(hits[1]["file"], "qmd://sq-fixtures/memory-notes.md");
    assert_eq!(hits[1]["hit_source"], "Vector");
    assert!((hits[1]["score"].as_f64().unwrap() - 0.5).abs() < f64::EPSILON);
    assert_eq!(hits[0]["raw_score"].as_f64().unwrap(), 224.0);
    assert_eq!(hits[1]["raw_score"].as_f64().unwrap(), 0.42640144);
}

#[test]
fn query_typed_lex_vec_and_hyde_default_rerank_matches_qmd_like_scores() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/release-checklist.md"),
        "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "**/*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "lex: trustworthy\nvec: retrieval\nhyde: cargo".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let hits: Value = serde_json::from_str(&output).unwrap();
    let hits = hits.as_array().expect("query json should be an array");

    assert_eq!(hits.len(), 2);
    assert_eq!(hits[0]["file"], "qmd://sq-fixtures/memory-notes.md");
    assert_eq!(hits[0]["hit_source"], "Hybrid");
    assert!((hits[0]["score"].as_f64().unwrap() - 0.88).abs() < f64::EPSILON);
    assert_eq!(hits[1]["file"], "qmd://sq-fixtures/release-checklist.md");
    assert_eq!(hits[1]["hit_source"], "Vector");
    assert!((hits[1]["score"].as_f64().unwrap() - 0.5).abs() < f64::EPSILON);
    assert_eq!(hits[0]["raw_score"].as_f64().unwrap(), 110.0);
    assert_eq!(hits[1]["raw_score"].as_f64().unwrap(), 0.2085144);
}

#[test]
fn vsearch_renders_vector_hits_from_persisted_state() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\nregistry health snapshot\ntrust line mapping\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\nrelease checklist\nvector retrieval remains future work\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_vsearch_from(
        repo.path(),
        VsearchArgs {
            query: "registry trust release".to_owned(),
            limit: Some(2),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            collection: "sq-fixtures".to_owned(),
        },
    )
    .unwrap();

    assert!(output.contains("\"hit_source\": \"Vector\""));
    assert!(output.contains("qmd://sq-fixtures/alpha.md"));
    assert!(output.contains("qmd://sq-fixtures/beta.md"));
}

#[test]
fn vsearch_query_expansion_surfaces_semantic_tail_hits() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\nretrieval remains the core user need\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\nimportance of effective retrieval in research and development\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_vsearch_from(
        repo.path(),
        VsearchArgs {
            query: "retrieval".to_owned(),
            limit: Some(5),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            collection: "sq-fixtures".to_owned(),
        },
    )
    .unwrap();

    let parsed: serde_json::Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("vsearch json should be an array");

    assert!(
        hits.iter()
            .any(|hit| hit["file"] == "qmd://sq-fixtures/alpha.md")
    );
    assert!(
        hits.iter()
            .any(|hit| hit["file"] == "qmd://sq-fixtures/beta.md")
    );
}

#[test]
fn vsearch_multi_term_query_expansion_surfaces_semantic_tail_hits_when_all_hits_are_requested() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval stays visible\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\nimportance of effective trustworthy retrieval in research and development\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nrelease checklist and deployment chores\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_vsearch_from(
        repo.path(),
        VsearchArgs {
            query: "trustworthy retrieval".to_owned(),
            limit: Some(5),
            all: true,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            collection: "sq-fixtures".to_owned(),
        },
    )
    .unwrap();

    let parsed: serde_json::Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("vsearch json should be an array");

    let hit_files = hits
        .iter()
        .filter_map(|hit| hit["file"].as_str())
        .collect::<Vec<_>>();

    assert!(hit_files.contains(&"qmd://sq-fixtures/alpha.md"));
    assert!(hit_files.contains(&"qmd://sq-fixtures/beta.md"));
}

#[test]
fn vsearch_default_variant_selection_stays_split_from_routed_query_breadth() {
    assert_eq!(
        vsearch_query_variants_for_execution("trustworthy retrieval", false, 2),
        vec!["trustworthy retrieval".to_owned()]
    );
    assert_eq!(
        vsearch_query_variants_for_execution("trustworthy retrieval", false, 6),
        vec![
            "trustworthy retrieval".to_owned(),
            "definition of trustworthy retrieval and its significance".to_owned(),
            "importance of reliability in data retrieval processes".to_owned(),
            "The topic of trustworthy retrieval covers definition of trustworthy retrieval and its significance"
                .to_owned(),
        ]
    );
    assert_eq!(
        vsearch_query_variants_for_execution("trustworthy retrieval", true, 6),
        vec![
            "trustworthy retrieval".to_owned(),
            "definition of trustworthy retrieval and its significance".to_owned(),
            "importance of reliability in data retrieval processes".to_owned(),
            "The topic of trustworthy retrieval covers definition of trustworthy retrieval and its significance"
                .to_owned(),
        ]
    );
    assert_eq!(
        expand_vector_query_variants("trustworthy retrieval"),
        vec!["trustworthy retrieval".to_owned()]
    );
}

#[test]
fn vsearch_all_preserves_primary_ordering_ahead_of_semantic_tail_hits() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval keeps primary intent obvious.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ndefinition of trustworthy in various contexts with retrieval notes.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nimportance of effective trustworthy in research and development.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/delta.md"),
        "# Delta\nThe topic of trustworthy covers importance of effective trustworthy in research and development.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/epsilon.md"),
        "# Epsilon\ntrustworthy retrieval and definition of trustworthy in various contexts both matter.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/zeta.md"),
        "# Zeta\ntrustworthy retrieval, definition of trustworthy in various contexts, and importance of effective trustworthy in research and development all align here.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_vsearch_from(
        repo.path(),
        VsearchArgs {
            query: "trustworthy retrieval".to_owned(),
            limit: Some(10),
            all: true,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            collection: "sq-fixtures".to_owned(),
        },
    )
    .unwrap();

    let parsed: serde_json::Value = serde_json::from_str(&output).unwrap();
    let hit_files = parsed
        .as_array()
        .expect("vsearch json should be an array")
        .iter()
        .filter_map(|hit| hit["file"].as_str())
        .collect::<Vec<_>>();

    assert_eq!(
        hit_files,
        vec![
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/gamma.md",
        ]
    );
}

#[test]
fn vsearch_query_shaped_variant_corpus_tracks_qmd_like_default_and_all_order() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval keeps primary intent obvious.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ndefinition of trustworthy retrieval in research contexts with retrieval notes.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nimportance of effective trustworthy in research and development.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/delta.md"),
        "# Delta\nThe topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/epsilon.md"),
        "# Epsilon\ntrustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/zeta.md"),
        "# Zeta\ntrustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let default_expected = vec![
        "qmd://sq-fixtures/alpha.md",
        "qmd://sq-fixtures/epsilon.md",
        "qmd://sq-fixtures/zeta.md",
        "qmd://sq-fixtures/beta.md",
        "qmd://sq-fixtures/delta.md",
        "qmd://sq-fixtures/gamma.md",
    ];
    let exhaustive_expected = vec![
        "qmd://sq-fixtures/alpha.md",
        "qmd://sq-fixtures/epsilon.md",
        "qmd://sq-fixtures/zeta.md",
        "qmd://sq-fixtures/beta.md",
        "qmd://sq-fixtures/delta.md",
        "qmd://sq-fixtures/gamma.md",
    ];

    for all in [false, true] {
        let output = render_vsearch_from(
            repo.path(),
            VsearchArgs {
                query: "trustworthy retrieval".to_owned(),
                limit: Some(10),
                all,
                min_score: None,
                full: false,
                candidate_limit: None,
                no_rerank: false,
                line_numbers: false,
                explain: false,
                max_docs_per_batch: None,
                max_batch_mb: None,
                json: true,
                files: false,
                csv: false,
                md: false,
                xml: false,
                collection: "sq-fixtures".to_owned(),
            },
        )
        .unwrap();

        let parsed: serde_json::Value = serde_json::from_str(&output).unwrap();
        let hit_files = parsed
            .as_array()
            .expect("vsearch json should be an array")
            .iter()
            .filter_map(|hit| hit["file"].as_str())
            .collect::<Vec<_>>();

        let expected = if all {
            &exhaustive_expected
        } else {
            &default_expected
        };

        assert_eq!(
            hit_files.as_slice(),
            expected.as_slice(),
            "unexpected vsearch order for all={all}"
        );

        let hit_scores = parsed
            .as_array()
            .unwrap()
            .iter()
            .filter_map(|hit| hit["score"].as_f64())
            .collect::<Vec<_>>();

        if !all {
            for (i, score) in hit_scores.iter().enumerate() {
                let rounded = (*score * 100.0).round() / 100.0;
                assert!(
                    (score - rounded).abs() < 1e-6,
                    "vsearch score at position {i} should be rounded to 2 decimal places, got {score}"
                );
            }

            for window in hit_scores.windows(2) {
                assert!(
                    window[0] >= window[1],
                    "vsearch scores should be monotonically non-increasing: {hit_scores:?}"
                );
            }
        }
    }
}

fn setup_broader_query_shaped_repo() -> tempfile::TempDir {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval keeps primary intent obvious.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ndefinition of trustworthy retrieval in research contexts with retrieval notes.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nimportance of effective trustworthy in research and development.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/delta.md"),
        "# Delta\nThe topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/epsilon.md"),
        "# Epsilon\ntrustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/zeta.md"),
        "# Zeta\ntrustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    repo
}

fn render_query_json_from_broader_query_shaped_repo(
    repo: &tempfile::TempDir,
    query: &str,
    candidate_limit: Option<usize>,
    no_rerank: bool,
) -> Value {
    serde_json::from_str(
        &render_search_mode_from(
            repo.path(),
            SearchArgs {
                query: query.to_owned(),
                limit: Some(10),
                all: false,
                min_score: None,
                full: false,
                candidate_limit,
                no_rerank,
                line_numbers: false,
                explain: false,
                chunk_strategy: None,
                max_docs_per_batch: None,
                max_batch_mb: None,
                json: true,
                files: false,
                csv: false,
                md: false,
                xml: false,
                corpus: CorpusArgs {
                    corpus_root: "fixtures/corpus".into(),
                    collection: Some("sq-fixtures".to_owned()),
                },
            },
            SearchMode::Query,
        )
        .unwrap(),
    )
    .unwrap()
}

fn broader_query_shaped_hit_files(parsed: &Value) -> Vec<&str> {
    parsed
        .as_array()
        .expect("query json should be an array")
        .iter()
        .filter_map(|hit| hit["file"].as_str())
        .collect::<Vec<_>>()
}

fn broader_query_shaped_hit_scores(parsed: &Value) -> Vec<f32> {
    parsed
        .as_array()
        .expect("query json should be an array")
        .iter()
        .filter_map(|hit| hit["score"].as_f64())
        .map(|score| score as f32)
        .collect::<Vec<_>>()
}

// These broader six-doc standalone `expand:` guards still stay local and deterministic rather
// than claiming live host closure. The default and candidate-limit paths keep the current
// qmd-like pure-definition-first top window, while no-rerank currently reproduces the live-qmd
// direct order on this local shaped corpus even though the host-data seam remains open.

#[test]
fn query_expand_on_broader_query_shaped_corpus_tracks_qmd_like_default_top_window() {
    let repo = setup_broader_query_shaped_repo();
    let parsed =
        render_query_json_from_broader_query_shaped_repo(&repo, "expand: retrieval", None, false);

    assert_eq!(
        broader_query_shaped_hit_files(&parsed),
        vec![
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/gamma.md",
        ]
    );
    assert_eq!(
        broader_query_shaped_hit_scores(&parsed),
        vec![0.88, 0.50, 0.38, 0.35, 0.32, 0.30]
    );
}

#[test]
fn query_expand_candidate_limit_on_broader_query_shaped_corpus_tracks_live_qmd_top_pair() {
    let repo = setup_broader_query_shaped_repo();
    let parsed = render_query_json_from_broader_query_shaped_repo(
        &repo,
        "expand: retrieval",
        Some(2),
        false,
    );

    assert_eq!(
        broader_query_shaped_hit_files(&parsed),
        vec!["qmd://sq-fixtures/epsilon.md", "qmd://sq-fixtures/beta.md"]
    );
    assert_eq!(broader_query_shaped_hit_scores(&parsed), vec![0.88, 0.50]);
}

#[test]
fn query_expand_no_rerank_on_broader_query_shaped_corpus_tracks_qmd_like_default_top_window() {
    let repo = setup_broader_query_shaped_repo();
    let parsed =
        render_query_json_from_broader_query_shaped_repo(&repo, "expand: retrieval", None, true);

    assert_eq!(
        broader_query_shaped_hit_files(&parsed),
        vec![
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/gamma.md",
        ]
    );
    assert_eq!(
        broader_query_shaped_hit_scores(&parsed),
        vec![1.0, 0.5, 0.33, 0.25, 0.2, 0.17]
    );
}

#[test]
fn structured_multi_lexical_query_variants_merge_hits_instead_of_requiring_cross_line_coverage() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\nretrieval setup basics for local projects.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\nretrieval configuration guide for local projects.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nsetup and configuration guide for local projects.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "lex: retrieval setup\nlex: retrieval configuration".to_owned(),
            limit: Some(10),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    assert_eq!(
        broader_query_shaped_hit_files(&parsed),
        vec!["qmd://sq-fixtures/alpha.md", "qmd://sq-fixtures/beta.md"]
    );
}

#[test]
fn query_typed_single_term_lex_on_broader_query_shaped_corpus_tracks_qmd_like_order_and_scores() {
    let repo = setup_broader_query_shaped_repo();
    let parsed =
        render_query_json_from_broader_query_shaped_repo(&repo, "lex: trustworthy", None, false);

    assert_eq!(
        broader_query_shaped_hit_files(&parsed),
        vec![
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/gamma.md",
            "qmd://sq-fixtures/beta.md",
        ]
    );
    assert_eq!(
        broader_query_shaped_hit_scores(&parsed),
        vec![0.93, 0.56, 0.44, 0.42, 0.39, 0.38]
    );
}

#[test]
fn query_typed_single_term_lex_on_broader_query_shaped_corpus_no_rerank_tracks_qmd_like_order_and_scores()
 {
    let repo = setup_broader_query_shaped_repo();
    let parsed =
        render_query_json_from_broader_query_shaped_repo(&repo, "lex: trustworthy", None, true);

    assert_eq!(
        broader_query_shaped_hit_files(&parsed),
        vec![
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/gamma.md",
            "qmd://sq-fixtures/beta.md",
        ]
    );
    assert_eq!(
        broader_query_shaped_hit_scores(&parsed),
        vec![1.0, 0.5, 0.33, 0.25, 0.2, 0.17]
    );
}

#[test]
fn query_typed_multi_term_lex_on_broader_query_shaped_corpus_tracks_qmd_like_order_and_scores() {
    let repo = setup_broader_query_shaped_repo();
    let parsed = render_query_json_from_broader_query_shaped_repo(
        &repo,
        "lex: definition of retrieval",
        None,
        false,
    );

    assert_eq!(
        broader_query_shaped_hit_files(&parsed),
        vec![
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/zeta.md",
        ]
    );
    assert_eq!(
        broader_query_shaped_hit_scores(&parsed),
        vec![0.93, 0.54, 0.42]
    );
}

#[test]
fn query_typed_multi_term_vec_on_broader_query_shaped_corpus_prunes_zero_overlap_tail_hit() {
    let repo = setup_broader_query_shaped_repo();
    let parsed = render_query_json_from_broader_query_shaped_repo(
        &repo,
        "vec: definition of retrieval in data processing",
        None,
        false,
    );

    assert_eq!(
        broader_query_shaped_hit_files(&parsed),
        vec![
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/delta.md",
        ]
    );
    assert_eq!(
        broader_query_shaped_hit_scores(&parsed),
        vec![0.93, 0.76, 0.59, 0.43, 0.26]
    );
}

#[test]
fn query_typed_multi_term_lex_and_vec_on_broader_query_shaped_corpus_prunes_zero_overlap_tail_hit()
{
    let repo = setup_broader_query_shaped_repo();
    let parsed = render_query_json_from_broader_query_shaped_repo(
        &repo,
        "lex: definition of retrieval\nvec: definition of retrieval in data processing",
        None,
        false,
    );

    assert_eq!(
        broader_query_shaped_hit_files(&parsed),
        vec![
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/delta.md",
        ]
    );
    assert_eq!(
        broader_query_shaped_hit_scores(&parsed),
        vec![0.93, 0.54, 0.42, 0.36, 0.33]
    );
}

#[test]
fn query_typed_multi_term_lex_and_vec_on_broader_query_shaped_corpus_no_rerank_prunes_zero_overlap_tail_hit()
 {
    let repo = setup_broader_query_shaped_repo();
    let parsed = render_query_json_from_broader_query_shaped_repo(
        &repo,
        "lex: definition of retrieval\nvec: definition of retrieval in data processing",
        None,
        true,
    );

    assert_eq!(
        broader_query_shaped_hit_files(&parsed),
        vec![
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/delta.md",
        ]
    );
    assert_eq!(
        broader_query_shaped_hit_scores(&parsed),
        vec![1.0, 0.5, 0.33, 0.25, 0.2]
    );
}

#[test]
fn query_typed_multi_term_lex_and_vec_on_broader_query_shaped_corpus_revealed_importance_replay_tracks_qmd_like_tail_order()
 {
    let repo = setup_broader_query_shaped_repo();
    let parsed = render_query_json_from_broader_query_shaped_repo(
        &repo,
        "lex: definition of retrieval\nvec: definition of retrieval and its importance",
        None,
        false,
    );

    assert_eq!(
        broader_query_shaped_hit_files(&parsed),
        vec![
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/gamma.md",
        ]
    );
}

#[test]
fn query_typed_multi_term_vec_variants_keep_secondary_stronger_tail_hit() {
    let repo = setup_broader_query_shaped_repo();
    let parsed = render_query_json_from_broader_query_shaped_repo(
        &repo,
        "vec: definition of retrieval in data processing\nvec: importance of effective retrieval for research projects",
        None,
        false,
    );

    assert_eq!(
        broader_query_shaped_hit_files(&parsed),
        vec![
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/gamma.md",
        ]
    );
}

#[test]
fn query_typed_replay_multi_branch_keeps_secondary_stronger_tail_hit() {
    let repo = setup_broader_query_shaped_repo();
    let parsed = render_query_json_from_broader_query_shaped_repo(
        &repo,
        "lex: definition of retrieval\nlex: importance of effective retrieval\nvec: definition of retrieval in data processing\nvec: importance of effective retrieval for research projects\nhyde: The topic of expand: retrieval covers debates surrounding the ethical implications of data retrieval practices. Proper implementation follows established patterns and best practices.",
        None,
        false,
    );

    assert_eq!(
        broader_query_shaped_hit_files(&parsed),
        vec![
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/gamma.md",
        ]
    );
}

#[test]
fn query_typed_replay_with_trailing_close_think_suffix_matches_suffixless_results() {
    let repo = setup_broader_query_shaped_repo();
    let suffixless = render_query_json_from_broader_query_shaped_repo(
        &repo,
        "lex: definition of retrieval\nlex: importance of effective retrieval\nvec: definition of retrieval in data processing\nvec: importance of effective retrieval for research projects\nhyde: The topic of expand: retrieval covers debates surrounding the ethical implications of data retrieval practices. Proper implementation follows established patterns and best practices.",
        None,
        false,
    );
    let with_suffix = render_query_json_from_broader_query_shaped_repo(
        &repo,
        "lex: definition of retrieval\nlex: importance of effective retrieval\nvec: definition of retrieval in data processing\nvec: importance of effective retrieval for research projects\nhyde: The topic of expand: retrieval covers debates surrounding the ethical implications of data retrieval practices. Proper implementation follows established patterns and best practices.</think>",
        None,
        false,
    );

    assert_eq!(with_suffix, suffixless);
}

#[test]
fn query_typed_replay_vec_plus_hyde_reacts_to_hyde_query_signature_shift() {
    let repo = setup_broader_query_shaped_repo();
    let active = render_query_json_from_broader_query_shaped_repo(
        &repo,
        "vec: definition of retrieval and its importance\nhyde: The topic of expand: retrieval covers debates surrounding the ethics of data retrieval practices. Proper implementation follows established patterns and best practices.</think>",
        None,
        false,
    );
    let frozen = render_query_json_from_broader_query_shaped_repo(
        &repo,
        "vec: definition of retrieval and its importance\nhyde: The topic of expand: retrieval covers definition of retrieval and its importance. Proper implementation follows established patterns and best practices.",
        None,
        false,
    );

    assert_eq!(
        broader_query_shaped_hit_files(&active)[..4],
        [
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/beta.md",
        ]
    );
    assert_eq!(
        broader_query_shaped_hit_files(&frozen)[..4],
        [
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/beta.md",
        ]
    );
}

#[test]
fn query_typed_replay_hybrid_active_hyde_signature_can_promote_epsilon_head() {
    let repo = setup_broader_query_shaped_repo();
    let active = render_query_json_from_broader_query_shaped_repo(
        &repo,
        "lex: definition of retrieval\nvec: definition of retrieval and its importance\nhyde: The topic of expand: retrieval covers debates surrounding the ethics of data retrieval practices. Proper implementation follows established patterns and best practices.</think>",
        None,
        false,
    );

    assert_eq!(
        broader_query_shaped_hit_files(&active)[..3],
        [
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/zeta.md",
        ]
    );
}

#[test]
fn query_typed_replay_hybrid_frozen_hyde_signature_keeps_beta_head() {
    let repo = setup_broader_query_shaped_repo();
    let frozen = render_query_json_from_broader_query_shaped_repo(
        &repo,
        "lex: definition of retrieval\nvec: definition of retrieval and its importance\nhyde: The topic of expand: retrieval covers definition of retrieval and its importance. Proper implementation follows established patterns and best practices.",
        None,
        false,
    );

    assert_eq!(
        broader_query_shaped_hit_files(&frozen)[..3],
        [
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/zeta.md",
        ]
    );
}

#[test]
fn query_typed_replay_hybrid_live_topic_signature_with_two_vec_terms_promotes_epsilon_head() {
    let repo = setup_broader_query_shaped_repo();
    let active = render_query_json_from_broader_query_shaped_repo(
        &repo,
        "lex: definition of retrieval\nvec: definition of retrieval in data processing\nvec: importance of efficient retrieval methods\nhyde: Understanding expand: retrieval is essential for modern development. Key aspects include debates surrounding retrieval vs. querying. This knowledge helps in building robust applications.",
        None,
        false,
    );

    assert_eq!(
        broader_query_shaped_hit_files(&active)[..3],
        [
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/zeta.md",
        ]
    );
}

#[test]
fn query_typed_replay_vec_only_live_topic_signature_with_two_vec_terms_promotes_epsilon_head() {
    let repo = setup_broader_query_shaped_repo();
    let active = render_query_json_from_broader_query_shaped_repo(
        &repo,
        "vec: definition of retrieval in data processing\nvec: importance of efficient retrieval methods\nhyde: Understanding expand: retrieval is essential for modern development. Key aspects include debates surrounding retrieval vs. querying. This knowledge helps in building robust applications.",
        None,
        false,
    );

    assert_eq!(
        broader_query_shaped_hit_files(&active)[..2],
        ["qmd://sq-fixtures/epsilon.md", "qmd://sq-fixtures/beta.md",]
    );
}

#[test]
fn query_typed_replay_live_topic_signature_with_two_vec_terms_keeps_mixed_vec_hyde_plan() {
    let plan = plan_query_routing(
        "lex: definition of retrieval\nvec: definition of retrieval in data processing\nvec: importance of efficient retrieval methods\nhyde: Understanding expand: retrieval is essential for modern development. Key aspects include debates surrounding retrieval vs. querying. This knowledge helps in building robust applications.",
    )
    .expect("query should parse");

    assert!(plan.mixed_vector_kinds);
    assert_eq!(
        plan.vector_queries,
        vec![
            "definition of retrieval in data processing".to_owned(),
            "importance of efficient retrieval methods".to_owned(),
            "Understanding expand: retrieval is essential for modern development. Key aspects include debates surrounding retrieval vs. querying. This knowledge helps in building robust applications.".to_owned(),
        ]
    );
}

#[test]
fn query_typed_multi_term_lex_and_vec_on_broader_query_shaped_corpus_revealed_query_family_prefers_retrieval_topic_tail()
 {
    let repo = setup_broader_query_shaped_repo();
    let parsed = render_query_json_from_broader_query_shaped_repo(
        &repo,
        "lex: definition of retrieval\nlex: importance of retrieval\nvec: definition of retrieval in research contexts\nvec: importance of retrieval for scientific understanding",
        None,
        false,
    );

    assert_eq!(
        broader_query_shaped_hit_files(&parsed),
        vec![
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/gamma.md",
        ]
    );
    assert_eq!(
        broader_query_shaped_hit_scores(&parsed),
        vec![0.92, 0.55, 0.42, 0.36, 0.33, 0.30]
    );
}

#[test]
fn compare_raw_hits_by_routing_score_prefers_hybrid_hit_when_display_scores_tie() {
    let beta = RawHit {
        source: SourceRange {
            path: "qmd://sq-fixtures/beta.md".to_owned(),
            start_line: 2,
            end_line: 2,
        },
        score: 0.55,
        snippet: "definition of trustworthy retrieval in research contexts with retrieval notes."
            .to_owned(),
        hit_source: HitSource::Lexical,
        routing_score: Some(0.55),
        display_anchor: HitDisplayAnchor::MatchedLine,
    };
    let epsilon = RawHit {
        source: SourceRange {
            path: "qmd://sq-fixtures/epsilon.md".to_owned(),
            start_line: 2,
            end_line: 2,
        },
        score: 0.55,
        snippet:
            "trustworthy retrieval and definition of trustworthy retrieval in research contexts both matter."
                .to_owned(),
        hit_source: HitSource::Hybrid,
        routing_score: Some(0.55),
        display_anchor: HitDisplayAnchor::MatchedLine,
    };

    let mut hits = vec![beta, epsilon];
    hits.sort_by(compare_raw_hits_by_routing_score);

    assert_eq!(
        hits.iter()
            .map(|hit| hit.source.path.as_str())
            .collect::<Vec<_>>(),
        vec!["qmd://sq-fixtures/epsilon.md", "qmd://sq-fixtures/beta.md"]
    );
}

#[test]
fn structured_multi_term_query_quality_demotes_late_single_token_matches() {
    let query = "definition of retrieval and its importance";
    let alpha = structured_multi_term_query_quality(
        "Trustworthy retrieval keeps primary intent obvious.",
        query,
    );
    let delta = structured_multi_term_query_quality(
        "Efficient retrieval reduces latency across retrieval-focused pipelines.",
        query,
    );
    let gamma = structured_multi_term_query_quality(
        "The importance of citation and provenance grows with corpus size.",
        query,
    );

    assert!(
        alpha > delta,
        "expected alpha-style retrieval witness to outrank delta-style retrieval witness: alpha={alpha}, delta={delta}"
    );
    assert!(
        delta > gamma,
        "expected retrieval-only witness to outrank late importance-only witness: delta={delta}, gamma={gamma}"
    );
}

#[test]
fn expand_single_term_candidate_limit_prefers_definition_witnesses_over_importance_blends() {
    let query = "retrieval";
    let epsilon = RawHit {
        source: SourceRange {
            path: "qmd://sq-fixtures/epsilon.md".to_owned(),
            start_line: 1,
            end_line: 1,
        },
        score: 0.62,
        snippet:
            "trustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.".to_owned(),
        hit_source: HitSource::Hybrid,
        routing_score: None,
        display_anchor: HitDisplayAnchor::DocumentStart,
    };
    let beta = RawHit {
        source: SourceRange {
            path: "qmd://sq-fixtures/beta.md".to_owned(),
            start_line: 1,
            end_line: 1,
        },
        score: 0.51,
        snippet: "definition of trustworthy retrieval in research contexts with retrieval notes."
            .to_owned(),
        hit_source: HitSource::Lexical,
        routing_score: None,
        display_anchor: HitDisplayAnchor::DocumentStart,
    };
    let zeta = RawHit {
        source: SourceRange {
            path: "qmd://sq-fixtures/zeta.md".to_owned(),
            start_line: 1,
            end_line: 1,
        },
        score: 0.88,
        snippet: "trustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.".to_owned(),
        hit_source: HitSource::Vector,
        routing_score: None,
        display_anchor: HitDisplayAnchor::DocumentStart,
    };

    let mut hits = vec![zeta, beta, epsilon];
    rerank_expand_single_term_hits(&mut hits, query, false, true);

    assert_eq!(
        hits.iter()
            .map(|hit| hit.source.path.as_str())
            .collect::<Vec<_>>(),
        vec![
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/zeta.md",
        ]
    );
    assert_eq!(
        hits.iter()
            .map(|hit| hit.routing_score.unwrap_or_default())
            .collect::<Vec<_>>(),
        vec![0.88, 0.50, 0.38]
    );
}

#[test]
fn query_candidate_limit_on_broader_query_shaped_corpus_tracks_qmd_like_single_term_and_hybrid_orders()
 {
    let repo = setup_broader_query_shaped_repo();

    let pure_lex =
        render_query_json_from_broader_query_shaped_repo(&repo, "lex: trustworthy", Some(2), false);
    assert_eq!(
        broader_query_shaped_hit_files(&pure_lex),
        vec!["qmd://sq-fixtures/zeta.md", "qmd://sq-fixtures/epsilon.md"]
    );
    assert_eq!(broader_query_shaped_hit_scores(&pure_lex), vec![0.93, 0.56]);

    let intent_lex = render_query_json_from_broader_query_shaped_repo(
        &repo,
        "intent: compare\nlex: trustworthy",
        Some(2),
        false,
    );
    assert_eq!(
        broader_query_shaped_hit_files(&intent_lex),
        vec!["qmd://sq-fixtures/zeta.md", "qmd://sq-fixtures/epsilon.md"]
    );
    assert_eq!(
        broader_query_shaped_hit_scores(&intent_lex),
        vec![0.93, 0.55]
    );

    let pure_vec =
        render_query_json_from_broader_query_shaped_repo(&repo, "vec: retrieval", Some(2), false);
    assert_eq!(
        broader_query_shaped_hit_files(&pure_vec),
        vec!["qmd://sq-fixtures/alpha.md", "qmd://sq-fixtures/beta.md"]
    );
    assert_eq!(broader_query_shaped_hit_scores(&pure_vec), vec![0.90, 0.55]);

    let intent_vec = render_query_json_from_broader_query_shaped_repo(
        &repo,
        "intent: compare\nvec: retrieval",
        Some(2),
        false,
    );
    assert_eq!(
        broader_query_shaped_hit_files(&intent_vec),
        vec!["qmd://sq-fixtures/alpha.md", "qmd://sq-fixtures/beta.md"]
    );
    assert_eq!(
        broader_query_shaped_hit_scores(&intent_vec),
        vec![0.88, 0.50]
    );

    let pure_hyde =
        render_query_json_from_broader_query_shaped_repo(&repo, "hyde: retrieval", Some(2), false);
    assert_eq!(
        broader_query_shaped_hit_files(&pure_hyde),
        vec!["qmd://sq-fixtures/alpha.md", "qmd://sq-fixtures/beta.md"]
    );
    assert_eq!(
        broader_query_shaped_hit_scores(&pure_hyde),
        vec![0.90, 0.55]
    );

    let intent_hyde = render_query_json_from_broader_query_shaped_repo(
        &repo,
        "intent: compare\nhyde: retrieval",
        Some(2),
        false,
    );
    assert_eq!(
        broader_query_shaped_hit_files(&intent_hyde),
        vec!["qmd://sq-fixtures/alpha.md", "qmd://sq-fixtures/beta.md"]
    );
    assert_eq!(
        broader_query_shaped_hit_scores(&intent_hyde),
        vec![0.88, 0.50]
    );

    let lex_vec = render_query_json_from_broader_query_shaped_repo(
        &repo,
        "lex: trustworthy\nvec: retrieval",
        Some(2),
        false,
    );
    assert_eq!(
        broader_query_shaped_hit_files(&lex_vec),
        vec!["qmd://sq-fixtures/zeta.md", "qmd://sq-fixtures/alpha.md"]
    );
    assert_eq!(broader_query_shaped_hit_scores(&lex_vec), vec![0.93, 0.56]);

    let lex_hyde = render_query_json_from_broader_query_shaped_repo(
        &repo,
        "lex: trustworthy\nhyde: cargo",
        Some(2),
        false,
    );
    assert_eq!(
        broader_query_shaped_hit_files(&lex_hyde),
        vec!["qmd://sq-fixtures/alpha.md", "qmd://sq-fixtures/zeta.md"]
    );
    assert_eq!(broader_query_shaped_hit_scores(&lex_hyde), vec![0.93, 0.56]);

    let intent_lex_vec = render_query_json_from_broader_query_shaped_repo(
        &repo,
        "intent: compare\nlex: trustworthy\nvec: retrieval",
        Some(2),
        false,
    );
    assert_eq!(
        broader_query_shaped_hit_files(&intent_lex_vec),
        vec!["qmd://sq-fixtures/zeta.md", "qmd://sq-fixtures/alpha.md"]
    );
    assert_eq!(
        broader_query_shaped_hit_scores(&intent_lex_vec),
        vec![0.93, 0.55]
    );

    let intent_lex_hyde = render_query_json_from_broader_query_shaped_repo(
        &repo,
        "intent: compare\nlex: trustworthy\nhyde: cargo",
        Some(2),
        false,
    );
    assert_eq!(
        broader_query_shaped_hit_files(&intent_lex_hyde),
        vec!["qmd://sq-fixtures/alpha.md", "qmd://sq-fixtures/zeta.md"]
    );
    assert_eq!(
        broader_query_shaped_hit_scores(&intent_lex_hyde),
        vec![0.92, 0.55]
    );
}

#[test]
fn query_typed_vec_on_broader_query_shaped_corpus_tracks_qmd_like_default_and_all_order() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval keeps primary intent obvious.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ndefinition of trustworthy retrieval in research contexts with retrieval notes.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nimportance of effective trustworthy in research and development.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/delta.md"),
        "# Delta\nThe topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/epsilon.md"),
        "# Epsilon\ntrustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/zeta.md"),
        "# Zeta\ntrustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let expected_files = vec![
        "qmd://sq-fixtures/alpha.md",
        "qmd://sq-fixtures/epsilon.md",
        "qmd://sq-fixtures/beta.md",
        "qmd://sq-fixtures/zeta.md",
        "qmd://sq-fixtures/delta.md",
        "qmd://sq-fixtures/gamma.md",
    ];
    let expected_scores = vec![0.93, 0.56, 0.44, 0.43, 0.41, 0.30];

    for all in [false, true] {
        let output = render_search_mode_from(
            repo.path(),
            SearchArgs {
                query: "vec: trustworthy retrieval".to_owned(),
                limit: Some(10),
                all,
                min_score: None,
                full: false,
                candidate_limit: None,
                no_rerank: false,
                line_numbers: false,
                explain: false,
                chunk_strategy: None,
                max_docs_per_batch: None,
                max_batch_mb: None,
                json: true,
                files: false,
                csv: false,
                md: false,
                xml: false,
                corpus: CorpusArgs {
                    corpus_root: "fixtures/corpus".into(),
                    collection: Some("sq-fixtures".to_owned()),
                },
            },
            SearchMode::Query,
        )
        .unwrap();

        let parsed: Value = serde_json::from_str(&output).unwrap();
        let hits = parsed.as_array().expect("query json should be an array");
        let hit_files = hits
            .iter()
            .filter_map(|hit| hit["file"].as_str())
            .collect::<Vec<_>>();
        let hit_scores = hits
            .iter()
            .filter_map(|hit| hit["score"].as_f64())
            .map(|score| score as f32)
            .collect::<Vec<_>>();

        assert_eq!(hit_files, expected_files);
        assert_eq!(hit_scores, expected_scores);
    }
}

#[test]
fn query_typed_intent_and_single_term_lex_on_broader_query_shaped_corpus_no_rerank_tracks_qmd_like_order_and_scores()
 {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval keeps primary intent obvious.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ndefinition of trustworthy retrieval in research contexts with retrieval notes.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nimportance of effective trustworthy in research and development.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/delta.md"),
        "# Delta\nThe topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/epsilon.md"),
        "# Epsilon\ntrustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/zeta.md"),
        "# Zeta\ntrustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "intent: compare\nlex: trustworthy".to_owned(),
            limit: Some(10),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: true,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");
    let hit_files = hits
        .iter()
        .filter_map(|hit| hit["file"].as_str())
        .collect::<Vec<_>>();
    let hit_scores = hits
        .iter()
        .filter_map(|hit| hit["score"].as_f64())
        .map(|score| score as f32)
        .collect::<Vec<_>>();

    assert_eq!(
        hit_files,
        vec![
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/gamma.md",
            "qmd://sq-fixtures/beta.md",
        ]
    );
    assert_eq!(hit_scores, vec![1.0, 0.5, 0.33, 0.25, 0.2, 0.17]);
}

#[test]
fn query_typed_intent_and_vec_on_broader_query_shaped_corpus_tracks_qmd_like_order_and_scores() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval keeps primary intent obvious.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ndefinition of trustworthy retrieval in research contexts with retrieval notes.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nimportance of effective trustworthy in research and development.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/delta.md"),
        "# Delta\nThe topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/epsilon.md"),
        "# Epsilon\ntrustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/zeta.md"),
        "# Zeta\ntrustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "intent: compare\nvec: trustworthy retrieval".to_owned(),
            limit: Some(10),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");
    let hit_files = hits
        .iter()
        .filter_map(|hit| hit["file"].as_str())
        .collect::<Vec<_>>();
    let hit_scores = hits
        .iter()
        .filter_map(|hit| hit["score"].as_f64())
        .map(|score| score as f32)
        .collect::<Vec<_>>();

    assert_eq!(
        hit_files,
        vec![
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/gamma.md",
        ]
    );
    assert_eq!(hit_scores, vec![0.93, 0.56, 0.44, 0.43, 0.41, 0.30]);
}

#[test]
fn query_typed_single_term_vec_on_broader_query_shaped_corpus_tracks_qmd_like_order_and_scores() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval keeps primary intent obvious.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ndefinition of trustworthy retrieval in research contexts with retrieval notes.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nimportance of effective trustworthy in research and development.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/delta.md"),
        "# Delta\nThe topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/epsilon.md"),
        "# Epsilon\ntrustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/zeta.md"),
        "# Zeta\ntrustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "vec: retrieval".to_owned(),
            limit: Some(10),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");
    let hit_files = hits
        .iter()
        .filter_map(|hit| hit["file"].as_str())
        .collect::<Vec<_>>();
    let hit_scores = hits
        .iter()
        .filter_map(|hit| hit["score"].as_f64())
        .map(|score| score as f32)
        .collect::<Vec<_>>();

    assert_eq!(
        hit_files,
        vec![
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/gamma.md",
        ]
    );
    assert_eq!(hit_scores, vec![0.9, 0.55, 0.42, 0.41, 0.38, 0.3]);
}

#[test]
fn query_typed_intent_and_hyde_on_broader_query_shaped_corpus_tracks_qmd_like_order_and_scores() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval keeps primary intent obvious.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ndefinition of trustworthy retrieval in research contexts with retrieval notes.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nimportance of effective trustworthy in research and development.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/delta.md"),
        "# Delta\nThe topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/epsilon.md"),
        "# Epsilon\ntrustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/zeta.md"),
        "# Zeta\ntrustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "intent: compare\nhyde: retrieval".to_owned(),
            limit: Some(10),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");
    let hit_files = hits
        .iter()
        .filter_map(|hit| hit["file"].as_str())
        .collect::<Vec<_>>();
    let hit_scores = hits
        .iter()
        .filter_map(|hit| hit["score"].as_f64())
        .map(|score| score as f32)
        .collect::<Vec<_>>();

    assert_eq!(
        hit_files,
        vec![
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/gamma.md",
        ]
    );
    assert_eq!(hit_scores, vec![0.88, 0.50, 0.38, 0.35, 0.32, 0.30]);
}

#[test]
fn query_typed_single_term_vec_on_broader_query_shaped_corpus_no_rerank_tracks_qmd_like_order_and_scores()
 {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval keeps primary intent obvious.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ndefinition of trustworthy retrieval in research contexts with retrieval notes.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nimportance of effective trustworthy in research and development.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/delta.md"),
        "# Delta\nThe topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/epsilon.md"),
        "# Epsilon\ntrustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/zeta.md"),
        "# Zeta\ntrustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "vec: retrieval".to_owned(),
            limit: Some(10),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: true,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");
    let hit_files = hits
        .iter()
        .filter_map(|hit| hit["file"].as_str())
        .collect::<Vec<_>>();
    let hit_scores = hits
        .iter()
        .filter_map(|hit| hit["score"].as_f64())
        .map(|score| score as f32)
        .collect::<Vec<_>>();

    assert_eq!(
        hit_files,
        vec![
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/gamma.md",
        ]
    );
    assert_eq!(hit_scores, vec![1.0, 0.5, 0.33, 0.25, 0.2, 0.17]);
}

#[test]
fn query_typed_vec_on_broader_query_shaped_corpus_no_rerank_tracks_qmd_like_order_and_scores() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval keeps primary intent obvious.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ndefinition of trustworthy retrieval in research contexts with retrieval notes.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nimportance of effective trustworthy in research and development.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/delta.md"),
        "# Delta\nThe topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/epsilon.md"),
        "# Epsilon\ntrustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/zeta.md"),
        "# Zeta\ntrustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "vec: trustworthy retrieval".to_owned(),
            limit: Some(10),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: true,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");
    let hit_files = hits
        .iter()
        .filter_map(|hit| hit["file"].as_str())
        .collect::<Vec<_>>();
    let hit_scores = hits
        .iter()
        .filter_map(|hit| hit["score"].as_f64())
        .map(|score| score as f32)
        .collect::<Vec<_>>();

    assert_eq!(
        hit_files,
        vec![
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/gamma.md",
        ]
    );
    assert_eq!(hit_scores, vec![1.0, 0.5, 0.33, 0.25, 0.2, 0.17]);
}

#[test]
fn query_typed_lex_and_vec_on_broader_query_shaped_corpus_no_rerank_tracks_qmd_like_order_and_scores()
 {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval keeps primary intent obvious.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ndefinition of trustworthy retrieval in research contexts with retrieval notes.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nimportance of effective trustworthy in research and development.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/delta.md"),
        "# Delta\nThe topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/epsilon.md"),
        "# Epsilon\ntrustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/zeta.md"),
        "# Zeta\ntrustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "lex: trustworthy\nvec: retrieval".to_owned(),
            limit: Some(10),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: true,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");
    let hit_files = hits
        .iter()
        .filter_map(|hit| hit["file"].as_str())
        .collect::<Vec<_>>();
    let hit_scores = hits
        .iter()
        .filter_map(|hit| hit["score"].as_f64())
        .map(|score| score as f32)
        .collect::<Vec<_>>();

    assert_eq!(
        hit_files,
        vec![
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/gamma.md",
        ]
    );
    assert_eq!(hit_scores, vec![1.0, 0.5, 0.33, 0.25, 0.2, 0.17]);
}

#[test]
fn query_typed_lex_and_vec_on_broader_query_shaped_corpus_tracks_qmd_like_order_and_scores() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval keeps primary intent obvious.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ndefinition of trustworthy retrieval in research contexts with retrieval notes.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nimportance of effective trustworthy in research and development.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/delta.md"),
        "# Delta\nThe topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/epsilon.md"),
        "# Epsilon\ntrustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/zeta.md"),
        "# Zeta\ntrustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "lex: trustworthy\nvec: retrieval".to_owned(),
            limit: Some(10),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");
    let hit_files = hits
        .iter()
        .filter_map(|hit| hit["file"].as_str())
        .collect::<Vec<_>>();
    let hit_scores = hits
        .iter()
        .filter_map(|hit| hit["score"].as_f64())
        .map(|score| score as f32)
        .collect::<Vec<_>>();

    assert_eq!(
        hit_files,
        vec![
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/gamma.md",
        ]
    );
    assert_eq!(hit_scores, vec![0.93, 0.56, 0.43, 0.42, 0.40, 0.37]);
}

#[test]
fn query_typed_intent_lex_and_vec_on_broader_query_shaped_corpus_tracks_qmd_like_order_and_scores()
{
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval keeps primary intent obvious.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ndefinition of trustworthy retrieval in research contexts with retrieval notes.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nimportance of effective trustworthy in research and development.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/delta.md"),
        "# Delta\nThe topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/epsilon.md"),
        "# Epsilon\ntrustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/zeta.md"),
        "# Zeta\ntrustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "intent: compare\nlex: trustworthy\nvec: retrieval".to_owned(),
            limit: Some(10),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");
    let hit_files = hits
        .iter()
        .filter_map(|hit| hit["file"].as_str())
        .collect::<Vec<_>>();
    let hit_scores = hits
        .iter()
        .filter_map(|hit| hit["score"].as_f64())
        .map(|score| score as f32)
        .collect::<Vec<_>>();

    assert_eq!(
        hit_files,
        vec![
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/gamma.md",
        ]
    );
    assert_eq!(hit_scores, vec![0.93, 0.55, 0.43, 0.38, 0.35, 0.31]);
}

#[test]
fn query_typed_lex_and_hyde_on_broader_query_shaped_corpus_tracks_qmd_like_order_and_scores() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval keeps primary intent obvious.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ndefinition of trustworthy retrieval in research contexts with retrieval notes.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nimportance of effective trustworthy in research and development.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/delta.md"),
        "# Delta\nThe topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/epsilon.md"),
        "# Epsilon\ntrustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/zeta.md"),
        "# Zeta\ntrustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "lex: trustworthy\nhyde: cargo".to_owned(),
            limit: Some(10),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");
    let hit_files = hits
        .iter()
        .filter_map(|hit| hit["file"].as_str())
        .collect::<Vec<_>>();
    let hit_scores = hits
        .iter()
        .filter_map(|hit| hit["score"].as_f64())
        .map(|score| score as f32)
        .collect::<Vec<_>>();

    assert_eq!(
        hit_files,
        vec![
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/gamma.md",
            "qmd://sq-fixtures/beta.md",
        ]
    );
    assert_eq!(hit_scores, vec![0.93, 0.56, 0.43, 0.42, 0.39, 0.38]);
}

#[test]
fn query_typed_lex_and_hyde_on_broader_query_shaped_corpus_no_rerank_tracks_qmd_like_order_and_scores()
 {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval keeps primary intent obvious.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ndefinition of trustworthy retrieval in research contexts with retrieval notes.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nimportance of effective trustworthy in research and development.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/delta.md"),
        "# Delta\nThe topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/epsilon.md"),
        "# Epsilon\ntrustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/zeta.md"),
        "# Zeta\ntrustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "lex: trustworthy\nhyde: cargo".to_owned(),
            limit: Some(10),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: true,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");
    let hit_files = hits
        .iter()
        .filter_map(|hit| hit["file"].as_str())
        .collect::<Vec<_>>();
    let hit_scores = hits
        .iter()
        .filter_map(|hit| hit["score"].as_f64())
        .map(|score| score as f32)
        .collect::<Vec<_>>();

    assert_eq!(
        hit_files,
        vec![
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/gamma.md",
            "qmd://sq-fixtures/beta.md",
        ]
    );
    assert_eq!(hit_scores, vec![1.0, 0.5, 0.33, 0.25, 0.2, 0.17]);
}

#[test]
fn query_typed_intent_lex_and_hyde_on_broader_query_shaped_corpus_tracks_qmd_like_order_and_scores()
{
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval keeps primary intent obvious.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ndefinition of trustworthy retrieval in research contexts with retrieval notes.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nimportance of effective trustworthy in research and development.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/delta.md"),
        "# Delta\nThe topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/epsilon.md"),
        "# Epsilon\ntrustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/zeta.md"),
        "# Zeta\ntrustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "intent: compare\nlex: trustworthy\nhyde: cargo".to_owned(),
            limit: Some(10),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");
    let hit_files = hits
        .iter()
        .filter_map(|hit| hit["file"].as_str())
        .collect::<Vec<_>>();
    let hit_scores = hits
        .iter()
        .filter_map(|hit| hit["score"].as_f64())
        .map(|score| score as f32)
        .collect::<Vec<_>>();

    assert_eq!(
        hit_files,
        vec![
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/gamma.md",
            "qmd://sq-fixtures/beta.md",
        ]
    );
    assert_eq!(hit_scores, vec![0.92, 0.55, 0.43, 0.38, 0.33, 0.33]);
}

#[test]
fn query_typed_intent_lex_and_hyde_on_broader_query_shaped_corpus_no_rerank_tracks_qmd_like_order_and_scores()
 {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval keeps primary intent obvious.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ndefinition of trustworthy retrieval in research contexts with retrieval notes.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nimportance of effective trustworthy in research and development.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/delta.md"),
        "# Delta\nThe topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/epsilon.md"),
        "# Epsilon\ntrustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/zeta.md"),
        "# Zeta\ntrustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "intent: compare\nlex: trustworthy\nhyde: cargo".to_owned(),
            limit: Some(10),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: true,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");
    let hit_files = hits
        .iter()
        .filter_map(|hit| hit["file"].as_str())
        .collect::<Vec<_>>();
    let hit_scores = hits
        .iter()
        .filter_map(|hit| hit["score"].as_f64())
        .map(|score| score as f32)
        .collect::<Vec<_>>();

    assert_eq!(
        hit_files,
        vec![
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/gamma.md",
            "qmd://sq-fixtures/beta.md",
        ]
    );
    assert_eq!(hit_scores, vec![1.0, 0.5, 0.33, 0.25, 0.2, 0.17]);
}

#[test]
fn query_typed_intent_lex_vec_and_hyde_on_broader_query_shaped_corpus_tracks_qmd_like_order_and_scores()
 {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval keeps primary intent obvious.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ndefinition of trustworthy retrieval in research contexts with retrieval notes.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nimportance of effective trustworthy in research and development.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/delta.md"),
        "# Delta\nThe topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/epsilon.md"),
        "# Epsilon\ntrustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/zeta.md"),
        "# Zeta\ntrustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "intent: compare\nlex: trustworthy\nvec: retrieval\nhyde: cargo".to_owned(),
            limit: Some(10),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");
    let hit_files = hits
        .iter()
        .filter_map(|hit| hit["file"].as_str())
        .collect::<Vec<_>>();
    let hit_scores = hits
        .iter()
        .filter_map(|hit| hit["score"].as_f64())
        .map(|score| score as f32)
        .collect::<Vec<_>>();

    assert_eq!(
        hit_files,
        vec![
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/gamma.md",
        ]
    );
    assert_eq!(hit_scores, vec![0.92, 0.55, 0.43, 0.38, 0.35, 0.31]);
}

#[test]
fn query_typed_lex_vec_and_hyde_on_broader_query_shaped_corpus_tracks_qmd_like_order_and_scores() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval keeps primary intent obvious.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ndefinition of trustworthy retrieval in research contexts with retrieval notes.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nimportance of effective trustworthy in research and development.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/delta.md"),
        "# Delta\nThe topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/epsilon.md"),
        "# Epsilon\ntrustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/zeta.md"),
        "# Zeta\ntrustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "lex: trustworthy\nvec: retrieval\nhyde: cargo".to_owned(),
            limit: Some(10),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");
    let hit_files = hits
        .iter()
        .filter_map(|hit| hit["file"].as_str())
        .collect::<Vec<_>>();
    let hit_scores = hits
        .iter()
        .filter_map(|hit| hit["score"].as_f64())
        .map(|score| score as f32)
        .collect::<Vec<_>>();

    assert_eq!(
        hit_files,
        vec![
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/gamma.md",
        ]
    );
    assert_eq!(hit_scores, vec![0.93, 0.56, 0.43, 0.42, 0.40, 0.37]);
}

#[test]
fn query_typed_lex_vec_and_hyde_on_broader_query_shaped_corpus_no_rerank_tracks_qmd_like_order_and_scores()
 {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval keeps primary intent obvious.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ndefinition of trustworthy retrieval in research contexts with retrieval notes.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nimportance of effective trustworthy in research and development.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/delta.md"),
        "# Delta\nThe topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/epsilon.md"),
        "# Epsilon\ntrustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/zeta.md"),
        "# Zeta\ntrustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "lex: trustworthy\nvec: retrieval\nhyde: cargo".to_owned(),
            limit: Some(10),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: true,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");
    let hit_files = hits
        .iter()
        .filter_map(|hit| hit["file"].as_str())
        .collect::<Vec<_>>();
    let hit_scores = hits
        .iter()
        .filter_map(|hit| hit["score"].as_f64())
        .map(|score| score as f32)
        .collect::<Vec<_>>();

    assert_eq!(
        hit_files,
        vec![
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/gamma.md",
        ]
    );
    assert_eq!(hit_scores, vec![1.0, 0.5, 0.33, 0.25, 0.2, 0.17]);
}

#[test]
fn query_typed_hyde_on_broader_query_shaped_corpus_tracks_qmd_like_order_and_scores() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval keeps primary intent obvious.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ndefinition of trustworthy retrieval in research contexts with retrieval notes.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nimportance of effective trustworthy in research and development.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/delta.md"),
        "# Delta\nThe topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/epsilon.md"),
        "# Epsilon\ntrustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/zeta.md"),
        "# Zeta\ntrustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "hyde: retrieval".to_owned(),
            limit: Some(10),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");
    let hit_files = hits
        .iter()
        .filter_map(|hit| hit["file"].as_str())
        .collect::<Vec<_>>();
    let hit_scores = hits
        .iter()
        .filter_map(|hit| hit["score"].as_f64())
        .map(|score| score as f32)
        .collect::<Vec<_>>();

    assert_eq!(
        hit_files,
        vec![
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/gamma.md",
        ]
    );
    assert_eq!(hit_scores, vec![0.9, 0.55, 0.42, 0.41, 0.38, 0.3]);
}

#[test]
fn query_typed_hyde_on_broader_query_shaped_corpus_no_rerank_tracks_qmd_like_order_and_scores() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval keeps primary intent obvious.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ndefinition of trustworthy retrieval in research contexts with retrieval notes.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nimportance of effective trustworthy in research and development.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/delta.md"),
        "# Delta\nThe topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/epsilon.md"),
        "# Epsilon\ntrustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/zeta.md"),
        "# Zeta\ntrustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "hyde: retrieval".to_owned(),
            limit: Some(10),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: true,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");
    let hit_files = hits
        .iter()
        .filter_map(|hit| hit["file"].as_str())
        .collect::<Vec<_>>();
    let hit_scores = hits
        .iter()
        .filter_map(|hit| hit["score"].as_f64())
        .map(|score| score as f32)
        .collect::<Vec<_>>();

    assert_eq!(
        hit_files,
        vec![
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/gamma.md",
        ]
    );
    assert_eq!(hit_scores, vec![1.0, 0.5, 0.33, 0.25, 0.2, 0.17]);
}

#[test]
fn query_typed_hyde_and_hyde_on_broader_query_shaped_corpus_tracks_qmd_like_order_and_scores() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval keeps primary intent obvious.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ndefinition of trustworthy retrieval in research contexts with retrieval notes.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nimportance of effective trustworthy in research and development.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/delta.md"),
        "# Delta\nThe topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/epsilon.md"),
        "# Epsilon\ntrustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/zeta.md"),
        "# Zeta\ntrustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "hyde: retrieval\nhyde: cargo".to_owned(),
            limit: Some(10),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");
    let hit_files = hits
        .iter()
        .filter_map(|hit| hit["file"].as_str())
        .collect::<Vec<_>>();
    let hit_scores = hits
        .iter()
        .filter_map(|hit| hit["score"].as_f64())
        .map(|score| score as f32)
        .collect::<Vec<_>>();

    assert_eq!(
        hit_files,
        vec![
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/gamma.md",
        ]
    );
    assert_eq!(hit_scores, vec![0.9, 0.55, 0.42, 0.41, 0.38, 0.3]);
}

#[test]
fn query_typed_hyde_then_vec_on_broader_query_shaped_corpus_tracks_qmd_like_order_and_scores() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval keeps primary intent obvious.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ndefinition of trustworthy retrieval in research contexts with retrieval notes.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nimportance of effective trustworthy in research and development.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/delta.md"),
        "# Delta\nThe topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/epsilon.md"),
        "# Epsilon\ntrustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/zeta.md"),
        "# Zeta\ntrustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "hyde: cargo\nvec: trustworthy retrieval".to_owned(),
            limit: Some(10),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");
    let hit_files = hits
        .iter()
        .filter_map(|hit| hit["file"].as_str())
        .collect::<Vec<_>>();
    let hit_scores = hits
        .iter()
        .filter_map(|hit| hit["score"].as_f64())
        .map(|score| score as f32)
        .collect::<Vec<_>>();

    assert_eq!(
        hit_files,
        vec![
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/gamma.md",
        ]
    );
    assert_eq!(hit_scores, vec![0.93, 0.56, 0.44, 0.43, 0.41, 0.3]);
}

#[test]
fn query_typed_hyde_then_vec_on_broader_query_shaped_corpus_no_rerank_tracks_qmd_like_order_and_scores()
 {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval keeps primary intent obvious.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ndefinition of trustworthy retrieval in research contexts with retrieval notes.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nimportance of effective trustworthy in research and development.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/delta.md"),
        "# Delta\nThe topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/epsilon.md"),
        "# Epsilon\ntrustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/zeta.md"),
        "# Zeta\ntrustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "hyde: cargo\nvec: trustworthy retrieval".to_owned(),
            limit: Some(10),
            all: false,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: true,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");
    let hit_files = hits
        .iter()
        .filter_map(|hit| hit["file"].as_str())
        .collect::<Vec<_>>();
    let hit_scores = hits
        .iter()
        .filter_map(|hit| hit["score"].as_f64())
        .map(|score| score as f32)
        .collect::<Vec<_>>();

    assert_eq!(
        hit_files,
        vec![
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/gamma.md",
        ]
    );
    assert_eq!(hit_scores, vec![1.0, 0.5, 0.33, 0.25, 0.2, 0.17]);
}

#[test]
fn query_typed_vec_and_hyde_on_broader_query_shaped_corpus_tracks_qmd_like_order_and_close_scores()
{
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval keeps primary intent obvious.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ndefinition of trustworthy retrieval in research contexts with retrieval notes.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nimportance of effective trustworthy in research and development.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/delta.md"),
        "# Delta\nThe topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/epsilon.md"),
        "# Epsilon\ntrustworthy retrieval and definition of trustworthy retrieval in research contexts both matter.\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/zeta.md"),
        "# Zeta\ntrustworthy retrieval, definition of trustworthy retrieval in research contexts, and importance of effective trustworthy in research and development all align here.\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();

    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_search_mode_from(
        repo.path(),
        SearchArgs {
            query: "vec: trustworthy retrieval\nhyde: cargo".to_owned(),
            limit: Some(10),
            all: true,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            chunk_strategy: None,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            corpus: CorpusArgs {
                corpus_root: "fixtures/corpus".into(),
                collection: Some("sq-fixtures".to_owned()),
            },
        },
        SearchMode::Query,
    )
    .unwrap();

    let parsed: Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("query json should be an array");
    let hit_files = hits
        .iter()
        .filter_map(|hit| hit["file"].as_str())
        .collect::<Vec<_>>();
    let hit_scores = hits
        .iter()
        .filter_map(|hit| hit["score"].as_f64())
        .map(|score| score as f32)
        .collect::<Vec<_>>();

    assert_eq!(
        hit_files,
        vec![
            "qmd://sq-fixtures/alpha.md",
            "qmd://sq-fixtures/epsilon.md",
            "qmd://sq-fixtures/beta.md",
            "qmd://sq-fixtures/zeta.md",
            "qmd://sq-fixtures/delta.md",
            "qmd://sq-fixtures/gamma.md",
        ]
    );
    assert_eq!(hit_scores, vec![0.93, 0.56, 0.44, 0.43, 0.41, 0.30]);
}

#[test]
fn vsearch_json_contract_surfaces_all_collection_scoped_hits_when_requested() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/alpha.md"),
        "# Alpha\ntrustworthy retrieval stays visible\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/beta.md"),
        "# Beta\ntrustworthy release notes stay readable\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/gamma.md"),
        "# Gamma\nretrieval quality matters in practice\n",
    )
    .unwrap();

    let mut registry = CollectionRegistry::load(repo.path()).unwrap();
    registry
        .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
        .unwrap();
    registry.save().unwrap();
    embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

    let output = render_vsearch_from(
        repo.path(),
        VsearchArgs {
            query: "trustworthy retrieval".to_owned(),
            limit: None,
            all: true,
            min_score: None,
            full: false,
            candidate_limit: None,
            no_rerank: false,
            line_numbers: false,
            explain: false,
            max_docs_per_batch: None,
            max_batch_mb: None,
            json: true,
            files: false,
            csv: false,
            md: false,
            xml: false,
            collection: "sq-fixtures".to_owned(),
        },
    )
    .unwrap();

    let parsed: serde_json::Value = serde_json::from_str(&output).unwrap();
    let hits = parsed.as_array().expect("vsearch json should be an array");

    assert_eq!(hits.len(), 3);
    assert!(hits.iter().all(|hit| hit["hit_source"] == "Vector"));
    assert!(hits.iter().all(|hit| {
        hit["file"]
            .as_str()
            .unwrap_or_default()
            .starts_with("qmd://sq-fixtures/")
    }));

    let titles_by_file = hits
        .iter()
        .map(|hit| {
            (
                hit["file"].as_str().unwrap().to_owned(),
                hit["title"].as_str().unwrap().to_owned(),
            )
        })
        .collect::<std::collections::BTreeMap<_, _>>();
    assert_eq!(
        titles_by_file
            .get("qmd://sq-fixtures/alpha.md")
            .map(String::as_str),
        Some("Alpha")
    );
    assert_eq!(
        titles_by_file
            .get("qmd://sq-fixtures/beta.md")
            .map(String::as_str),
        Some("Beta")
    );
    assert_eq!(
        titles_by_file
            .get("qmd://sq-fixtures/gamma.md")
            .map(String::as_str),
        Some("Gamma")
    );
}

#[test]
fn update_embedding_state_reports_current_stale_and_unknown_snapshots() {
    let scan = CollectionScanSummary {
        document_count: 2,
        total_lines: 8,
        total_size_bytes: 256,
        latest_modified_unix_seconds: Some(1_775_796_600),
        last_scanned_unix_seconds: 1_775_796_610,
        files: vec![],
    };
    let current = CollectionEmbeddingSummary {
        provider: "local-hash".to_owned(),
        model: "hash-terms-v1".to_owned(),
        dimensions: 256,
        document_count: 2,
        chunk_count: 2,
        built_at_unix_seconds: 1_775_796_605,
        state_path: Path::new("state/embeddings/sq-fixtures.json").to_path_buf(),
        source_snapshot: Some(EmbeddingSourceSnapshot {
            document_count: 2,
            total_lines: 8,
            total_size_bytes: 256,
            latest_modified_unix_seconds: Some(1_775_796_600),
        }),
    };
    let stale = CollectionEmbeddingSummary {
        source_snapshot: Some(EmbeddingSourceSnapshot {
            total_lines: 7,
            ..current.source_snapshot.clone().unwrap()
        }),
        ..current.clone()
    };
    let unknown = CollectionEmbeddingSummary {
        source_snapshot: None,
        ..current.clone()
    };

    assert_eq!(
        describe_update_embedding_state(Some(&current), &scan).as_deref(),
        Some("embedding current for latest snapshot")
    );
    assert_eq!(
        describe_update_embedding_state(Some(&stale), &scan).as_deref(),
        Some("embedding stale vs latest snapshot")
    );
    assert_eq!(
        describe_update_embedding_state(Some(&unknown), &scan).as_deref(),
        Some("embedding freshness unknown")
    );
    assert!(describe_update_embedding_state(None, &scan).is_none());
}

#[test]
fn update_embedding_transition_reports_invalidation_after_snapshot_change() {
    let previous = CollectionRecord {
        name: "sq-fixtures".to_owned(),
        root: Path::new("fixtures/corpus").to_path_buf(),
        display_root: Path::new(".").to_path_buf(),
        glob: "*.md".to_owned(),
        embedding: Some(CollectionEmbeddingSummary {
            provider: "local-hash".to_owned(),
            model: "hash-terms-v1".to_owned(),
            dimensions: 256,
            document_count: 1,
            chunk_count: 1,
            built_at_unix_seconds: 1_775_796_605,
            state_path: Path::new("state/embeddings/sq-fixtures.json").to_path_buf(),
            source_snapshot: Some(EmbeddingSourceSnapshot {
                document_count: 1,
                total_lines: 4,
                total_size_bytes: 124,
                latest_modified_unix_seconds: Some(1_775_796_600),
            }),
        }),
        scan: Some(CollectionScanSummary {
            document_count: 1,
            total_lines: 4,
            total_size_bytes: 124,
            latest_modified_unix_seconds: Some(1_775_796_600),
            last_scanned_unix_seconds: 1_775_796_610,
            files: vec![],
        }),
    };
    let refreshed = CollectionRecord {
        embedding: None,
        scan: Some(CollectionScanSummary {
            document_count: 1,
            total_lines: 5,
            total_size_bytes: 155,
            latest_modified_unix_seconds: Some(1_775_796_601),
            last_scanned_unix_seconds: 1_775_796_620,
            files: vec![],
        }),
        ..previous.clone()
    };

    assert_eq!(
        describe_update_embedding_transition(
            Some(&previous),
            &refreshed,
            refreshed.scan.as_ref().unwrap(),
        )
        .as_deref(),
        Some(
            "embedding invalidated after snapshot change, rerun `smart-query embed -c sq-fixtures`"
        )
    );
}

#[test]
fn build_status_collection_reports_stale_embedding_lifecycle_state() {
    let repo = tempdir().unwrap();
    let record = CollectionRecord {
        name: "sq-fixtures".to_owned(),
        root: Path::new("fixtures/corpus").to_path_buf(),
        display_root: Path::new(".").to_path_buf(),
        glob: "*.md".to_owned(),
        embedding: Some(CollectionEmbeddingSummary {
            provider: "local-hash".to_owned(),
            model: "hash-terms-v1".to_owned(),
            dimensions: 256,
            document_count: 1,
            chunk_count: 1,
            built_at_unix_seconds: 1_775_796_605,
            state_path: Path::new("state/embeddings/sq-fixtures.json").to_path_buf(),
            source_snapshot: Some(EmbeddingSourceSnapshot {
                document_count: 1,
                total_lines: 4,
                total_size_bytes: 124,
                latest_modified_unix_seconds: Some(1_775_796_600),
            }),
        }),
        scan: Some(CollectionScanSummary {
            document_count: 1,
            total_lines: 5,
            total_size_bytes: 155,
            latest_modified_unix_seconds: Some(1_775_796_601),
            last_scanned_unix_seconds: 1_775_796_610,
            files: vec![],
        }),
    };

    let status_collection = build_status_collection(repo.path(), &record, None).unwrap();

    assert!(
        status_collection
            .lifecycle_state
            .contains("embedding stale vs latest snapshot")
    );
}

#[test]
fn search_cli_defaults_to_qmd_result_limit() {
    let cli = Cli::parse_from(["smart-query", "search", "trust"]);
    let query_cli = Cli::parse_from(["smart-query", "query", "trust"]);
    let json_cli = Cli::parse_from(["smart-query", "search", "trust", "--json"]);
    let files_cli = Cli::parse_from(["smart-query", "search", "trust", "--files"]);
    let explicit_cli = Cli::parse_from(["smart-query", "search", "trust", "--json", "-n", "7"]);
    let all_cli = Cli::parse_from(["smart-query", "search", "trust", "--all"]);

    match cli.command {
        Commands::Search(args) => {
            assert_eq!(args.limit, None);
            assert_eq!(args.resolved_limit(), DEFAULT_SEARCH_LIMIT);
            assert_eq!(args.resolved_limit(), 5);
        }
        command => panic!("expected search command, got {command:?}"),
    }

    match query_cli.command {
        Commands::Query(args) => {
            assert_eq!(args.limit, None);
            assert_eq!(args.resolved_limit(), DEFAULT_SEARCH_LIMIT);
            assert_eq!(args.resolved_limit(), 5);
        }
        command => panic!("expected query command, got {command:?}"),
    }

    match json_cli.command {
        Commands::Search(args) => {
            assert_eq!(args.limit, None);
            assert_eq!(args.resolved_limit(), DEFAULT_JSON_SEARCH_LIMIT);
            assert_eq!(args.resolved_limit(), 20);
            assert_eq!(args.output_format(), SearchOutputFormat::Json);
        }
        command => panic!("expected search command, got {command:?}"),
    }

    match files_cli.command {
        Commands::Search(args) => {
            assert_eq!(args.limit, None);
            assert_eq!(args.resolved_limit(), DEFAULT_JSON_SEARCH_LIMIT);
            assert_eq!(args.resolved_limit(), 20);
            assert_eq!(args.output_format(), SearchOutputFormat::Files);
        }
        command => panic!("expected search command, got {command:?}"),
    }

    match explicit_cli.command {
        Commands::Search(args) => {
            assert_eq!(args.limit, Some(7));
            assert_eq!(args.resolved_limit(), 7);
        }
        command => panic!("expected search command, got {command:?}"),
    }

    match all_cli.command {
        Commands::Search(args) => {
            assert!(args.all);
            assert_eq!(args.resolved_limit(), usize::MAX);
        }
        command => panic!("expected search command, got {command:?}"),
    }
}

#[test]
fn query_cli_accepts_search_compatibility_flags() {
    let cli = Cli::parse_from([
        "smart-query",
        "query",
        "trust",
        "--min-score",
        "0.88",
        "-C",
        "40",
        "--no-rerank",
        "--line-numbers",
        "--explain",
    ]);

    match cli.command {
        Commands::Query(args) => {
            assert_eq!(args.min_score, Some(0.88));
            assert_eq!(args.candidate_limit, Some(40));
            assert!(args.no_rerank);
            assert!(args.line_numbers);
            assert!(args.explain);
        }
        command => panic!("expected query command, got {command:?}"),
    }
}

#[test]
fn query_cli_accepts_chunk_strategy_compatibility_flag() {
    let cli = Cli::parse_from(["smart-query", "query", "trust", "--chunk-strategy", "auto"]);

    match cli.command {
        Commands::Query(args) => {
            assert_eq!(args.chunk_strategy, Some(ChunkStrategy::Auto));
        }
        command => panic!("expected query command, got {command:?}"),
    }
}

#[test]
fn search_cli_accepts_qmd_compatibility_flags() {
    let cli = Cli::parse_from([
        "smart-query",
        "search",
        "trust",
        "--min-score",
        "0.88",
        "-C",
        "40",
        "--no-rerank",
        "--line-numbers",
        "--explain",
    ]);

    match cli.command {
        Commands::Search(args) => {
            assert_eq!(args.min_score, Some(0.88));
            assert_eq!(args.candidate_limit, Some(40));
            assert!(args.no_rerank);
            assert!(args.line_numbers);
            assert!(args.explain);
        }
        command => panic!("expected search command, got {command:?}"),
    }
}

#[test]
fn query_output_format_matches_search_surface() {
    let json_cli = Cli::parse_from(["smart-query", "query", "trust", "--json"]);
    let files_cli = Cli::parse_from(["smart-query", "query", "trust", "--files"]);
    let csv_cli = Cli::parse_from(["smart-query", "query", "trust", "--csv"]);
    let md_cli = Cli::parse_from(["smart-query", "query", "trust", "--md"]);
    let xml_cli = Cli::parse_from(["smart-query", "query", "trust", "--xml"]);

    match json_cli.command {
        Commands::Query(args) => assert_eq!(args.output_format(), SearchOutputFormat::Json),
        command => panic!("expected query command, got {command:?}"),
    }
    match files_cli.command {
        Commands::Query(args) => assert_eq!(args.output_format(), SearchOutputFormat::Files),
        command => panic!("expected query command, got {command:?}"),
    }
    match csv_cli.command {
        Commands::Query(args) => assert_eq!(args.output_format(), SearchOutputFormat::Csv),
        command => panic!("expected query command, got {command:?}"),
    }
    match md_cli.command {
        Commands::Query(args) => assert_eq!(args.output_format(), SearchOutputFormat::Markdown),
        command => panic!("expected query command, got {command:?}"),
    }
    match xml_cli.command {
        Commands::Query(args) => assert_eq!(args.output_format(), SearchOutputFormat::Xml),
        command => panic!("expected query command, got {command:?}"),
    }
}

#[test]
fn search_cli_accepts_additional_qmd_output_modes() {
    let csv_cli = Cli::parse_from(["smart-query", "search", "trust", "--csv"]);
    let md_cli = Cli::parse_from(["smart-query", "search", "trust", "--md"]);
    let xml_cli = Cli::parse_from(["smart-query", "search", "trust", "--xml"]);

    match csv_cli.command {
        Commands::Search(args) => {
            assert_eq!(args.output_format(), SearchOutputFormat::Csv);
            assert_eq!(args.resolved_limit(), DEFAULT_SEARCH_LIMIT);
        }
        command => panic!("expected search command, got {command:?}"),
    }

    match md_cli.command {
        Commands::Search(args) => {
            assert_eq!(args.output_format(), SearchOutputFormat::Markdown);
            assert_eq!(args.resolved_limit(), DEFAULT_SEARCH_LIMIT);
        }
        command => panic!("expected search command, got {command:?}"),
    }

    match xml_cli.command {
        Commands::Search(args) => {
            assert_eq!(args.output_format(), SearchOutputFormat::Xml);
            assert_eq!(args.resolved_limit(), DEFAULT_SEARCH_LIMIT);
        }
        command => panic!("expected search command, got {command:?}"),
    }
}

#[test]
fn multi_get_output_format_defaults_to_json_with_explicit_aliases() {
    let default_cli = Cli::parse_from(["smart-query", "multi-get", "fixtures/corpus/*.md"]);
    let json_cli = Cli::parse_from(["smart-query", "multi-get", "fixtures/corpus/*.md", "--json"]);
    let files_cli = Cli::parse_from([
        "smart-query",
        "multi-get",
        "fixtures/corpus/*.md",
        "--files",
    ]);
    let md_cli = Cli::parse_from(["smart-query", "multi-get", "fixtures/corpus/*.md", "--md"]);
    let csv_cli = Cli::parse_from(["smart-query", "multi-get", "fixtures/corpus/*.md", "--csv"]);
    let xml_cli = Cli::parse_from(["smart-query", "multi-get", "fixtures/corpus/*.md", "--xml"]);

    for cli in [default_cli, json_cli] {
        match cli.command {
            Commands::MultiGet(args) => {
                assert_eq!(args.output_format(), MultiGetOutputFormat::Json);
            }
            command => panic!("expected multi-get command, got {command:?}"),
        }
    }

    match files_cli.command {
        Commands::MultiGet(args) => {
            assert_eq!(args.output_format(), MultiGetOutputFormat::Files);
        }
        command => panic!("expected multi-get command, got {command:?}"),
    }

    match md_cli.command {
        Commands::MultiGet(args) => {
            assert_eq!(args.output_format(), MultiGetOutputFormat::Markdown);
        }
        command => panic!("expected multi-get command, got {command:?}"),
    }

    match csv_cli.command {
        Commands::MultiGet(args) => {
            assert_eq!(args.output_format(), MultiGetOutputFormat::Csv);
        }
        command => panic!("expected multi-get command, got {command:?}"),
    }

    match xml_cli.command {
        Commands::MultiGet(args) => {
            assert_eq!(args.output_format(), MultiGetOutputFormat::Xml);
        }
        command => panic!("expected multi-get command, got {command:?}"),
    }
}

#[test]
fn multi_get_cli_defaults_and_accepts_qmd_max_bytes() {
    let default_cli = Cli::parse_from(["smart-query", "multi-get", "fixtures/corpus/*.md"]);
    let explicit_cli = Cli::parse_from([
        "smart-query",
        "multi-get",
        "fixtures/corpus/*.md",
        "--max-bytes",
        "130",
    ]);

    match default_cli.command {
        Commands::MultiGet(args) => {
            assert_eq!(args.max_bytes, DEFAULT_MULTI_GET_MAX_BYTES);
        }
        command => panic!("expected multi-get command, got {command:?}"),
    }

    match explicit_cli.command {
        Commands::MultiGet(args) => {
            assert_eq!(args.max_bytes, 130);
        }
        command => panic!("expected multi-get command, got {command:?}"),
    }
}

#[test]
fn multi_get_accepts_comma_separated_explicit_targets() {
    let target = "fixtures/corpus/memory-notes.md, fixtures/corpus/release-checklist.md, fixtures/corpus/memory-notes.md:3";

    assert_eq!(
        expand_multi_get_targets(target),
        vec![
            "fixtures/corpus/memory-notes.md".to_owned(),
            "fixtures/corpus/release-checklist.md".to_owned(),
            "fixtures/corpus/memory-notes.md:3".to_owned(),
        ]
    );
}

#[test]
fn multi_get_keeps_only_the_first_positional_target_in_the_documented_slot() {
    let cli = Cli::try_parse_from([
        "smart-query",
        "multi-get",
        "fixtures/corpus/memory-notes.md",
        "fixtures/corpus/release-checklist.md",
    ])
    .expect("multi-get should continue accepting qmd-like extra positional spillover");

    let Commands::MultiGet(args) = cli.command else {
        panic!("expected multi-get command");
    };

    assert_eq!(args.target, "fixtures/corpus/memory-notes.md");
    assert_eq!(
        args._extra_targets,
        vec!["fixtures/corpus/release-checklist.md".to_owned()]
    );
}

#[test]
fn multi_get_keeps_mixed_glob_and_explicit_comma_targets_as_one_pattern() {
    let target = "qmd://sq-fixtures/*.md,qmd://sq-fixtures/search-playbook.md";

    assert_eq!(
        expand_multi_get_targets(target),
        vec!["qmd://sq-fixtures/*.md,qmd://sq-fixtures/search-playbook.md".to_owned()]
    );
}

#[test]
fn path_formatter_emits_qmd_uris_when_collection_is_configured() {
    let documents = vec![TextDocument::new_with_collection_path(
        "fixtures/corpus/memory-notes.md",
        "memory-notes.md",
        "# Memory Notes\n",
    )];
    let formatter = PathFormatter::new(&documents, Some("sq-fixtures"));

    assert_eq!(
        formatter.display_document_path(&documents[0]),
        "qmd://sq-fixtures/memory-notes.md"
    );
    assert_eq!(
        formatter.display_path("fixtures/corpus/memory-notes.md"),
        "qmd://sq-fixtures/memory-notes.md"
    );
}

#[test]
fn qmd_targets_infer_collection_name() {
    assert_eq!(
        collection_name_from_target("qmd://sq-fixtures/memory-notes.md:3"),
        Some("sq-fixtures".to_owned())
    );
    assert_eq!(
        collection_name_from_target("fixtures/corpus/memory-notes.md"),
        None
    );
}

#[test]
fn multi_get_rejects_mixed_qmd_collections() {
    let targets = vec![
        "qmd://alpha/one.md".to_owned(),
        "qmd://beta/two.md".to_owned(),
    ];

    let error = collection_name_from_targets(&targets).unwrap_err();
    assert!(error.contains("one collection per command"));
}

#[test]
fn registered_collection_overrides_corpus_root_loading() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory\ntrust\n",
    )
    .unwrap();
    fs::create_dir_all(repo.path().join("state")).unwrap();
    fs::write(
        repo.path().join("state/collections.json"),
        r#"{
  "collections": [
    {
      "name": "sq-fixtures",
      "root": "fixtures/corpus",
      "display_root": "."
    }
  ]
}
"#,
    )
    .unwrap();

    let loaded = load_corpus_from(
        repo.path(),
        &CorpusArgs {
            corpus_root: Path::new("does/not/matter").to_path_buf(),
            collection: Some("sq-fixtures".to_owned()),
        },
        None,
    )
    .unwrap();

    assert_eq!(loaded.collection_name(), Some("sq-fixtures"));
    assert_eq!(loaded.documents.len(), 1);
    assert_eq!(
        loaded.documents[0].path().display().to_string(),
        "fixtures/corpus/memory-notes.md"
    );
}

#[test]
fn corpus_root_infers_single_matching_registered_collection_for_multi_get_style_loading() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::create_dir_all(repo.path().join("state")).unwrap();
    fs::write(
        repo.path().join("state/collections.json"),
        r#"{
  "collections": [
    {
      "name": "sq-fixtures",
      "root": "fixtures/corpus",
      "display_root": "."
    }
  ]
}
"#,
    )
    .unwrap();

    let inferred = infer_single_collection_name_for_corpus_root(
        repo.path(),
        &CorpusArgs {
            corpus_root: Path::new("fixtures/corpus").to_path_buf(),
            collection: None,
        },
    )
    .unwrap();

    assert_eq!(inferred.as_deref(), Some("sq-fixtures"));
}

#[test]
fn corpus_root_does_not_infer_collection_when_multiple_registered_roots_match() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::create_dir_all(repo.path().join("state")).unwrap();
    fs::write(
        repo.path().join("state/collections.json"),
        r#"{
  "collections": [
    {
      "name": "sq-fixtures-a",
      "root": "fixtures/corpus",
      "display_root": "."
    },
    {
      "name": "sq-fixtures-b",
      "root": "fixtures/corpus",
      "display_root": "."
    }
  ]
}
"#,
    )
    .unwrap();

    let inferred = infer_single_collection_name_for_corpus_root(
        repo.path(),
        &CorpusArgs {
            corpus_root: Path::new("fixtures/corpus").to_path_buf(),
            collection: None,
        },
    )
    .unwrap();

    assert_eq!(inferred, None);
}

#[test]
fn registered_collection_glob_filters_loaded_documents() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/memory-notes.md"),
        "# Memory\ntrust\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/ignore.txt"),
        "this should not load\n",
    )
    .unwrap();
    fs::create_dir_all(repo.path().join("state")).unwrap();
    fs::write(
        repo.path().join("state/collections.json"),
        r#"{
  "collections": [
    {
      "name": "sq-fixtures",
      "root": "fixtures/corpus",
      "display_root": ".",
      "glob": "*.md"
    }
  ]
}
"#,
    )
    .unwrap();

    let loaded = load_corpus_from(
        repo.path(),
        &CorpusArgs {
            corpus_root: Path::new("does/not/matter").to_path_buf(),
            collection: Some("sq-fixtures".to_owned()),
        },
        None,
    )
    .unwrap();

    assert_eq!(loaded.documents.len(), 1);
    assert_eq!(
        loaded.documents[0].collection_path(),
        Path::new("memory-notes.md")
    );
}

#[test]
fn multi_get_expands_plain_glob_targets_for_registered_collections() {
    let documents = vec![
        TextDocument::new_with_collection_path(
            "fixtures/corpus/memory-notes.md",
            "memory-notes.md",
            "# Memory Notes\ntrust\n",
        ),
        TextDocument::new_with_collection_path(
            "fixtures/corpus/release-checklist.md",
            "release-checklist.md",
            "# Release Checklist\nship\n",
        ),
    ];

    let targets = resolve_multi_get_targets(
        &documents,
        &["qmd://sq-fixtures/*.md".to_owned()],
        Some("sq-fixtures"),
    )
    .unwrap();

    assert_eq!(
        targets,
        vec![
            ResolvedMultiGetTarget {
                slice_target: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                markdown_heading: "memory-notes.md".to_owned(),
                files_entry: "memory-notes.md".to_owned(),
                was_explicit: false,
            },
            ResolvedMultiGetTarget {
                slice_target: "qmd://sq-fixtures/release-checklist.md".to_owned(),
                markdown_heading: "release-checklist.md".to_owned(),
                files_entry: "release-checklist.md".to_owned(),
                was_explicit: false,
            },
        ]
    );
}

#[test]
fn multi_get_rejects_line_suffixed_glob_targets_for_registered_collections() {
    let documents = vec![
        TextDocument::new_with_collection_path(
            "fixtures/corpus/memory-notes.md",
            "memory-notes.md",
            "# Memory Notes\ntrust\n",
        ),
        TextDocument::new_with_collection_path(
            "fixtures/corpus/release-checklist.md",
            "release-checklist.md",
            "# Release Checklist\nship\n",
        ),
    ];

    let error = resolve_multi_get_targets(
        &documents,
        &["qmd://sq-fixtures/*.md:2".to_owned()],
        Some("sq-fixtures"),
    )
    .unwrap_err();

    assert!(error.contains("No files matched pattern: qmd://sq-fixtures/*.md:2"));
}

#[test]
fn multi_get_rejects_missing_glob_targets_for_registered_collections() {
    let documents = vec![
        TextDocument::new_with_collection_path(
            "fixtures/corpus/memory-notes.md",
            "memory-notes.md",
            "# Memory Notes\ntrust\n",
        ),
        TextDocument::new_with_collection_path(
            "fixtures/corpus/release-checklist.md",
            "release-checklist.md",
            "# Release Checklist\nship\n",
        ),
    ];

    let error = resolve_multi_get_targets(
        &documents,
        &["qmd://sq-fixtures/missing*.md".to_owned()],
        Some("sq-fixtures"),
    )
    .unwrap_err();

    assert_eq!(
        error,
        "No files matched pattern: qmd://sq-fixtures/missing*.md"
    );
}

#[test]
fn multi_get_rejects_missing_bare_collection_relative_glob_targets() {
    let documents = vec![
        TextDocument::new_with_collection_path(
            "fixtures/corpus/memory-notes.md",
            "memory-notes.md",
            "# Memory Notes\ntrust\n",
        ),
        TextDocument::new_with_collection_path(
            "fixtures/corpus/release-checklist.md",
            "release-checklist.md",
            "# Release Checklist\nship\n",
        ),
    ];

    let error =
        resolve_multi_get_targets(&documents, &["missing*.md".to_owned()], Some("sq-fixtures"))
            .unwrap_err();

    assert_eq!(error, "No files matched pattern: missing*.md");
}

#[test]
fn multi_get_recursive_globs_prefer_shallower_paths_before_lexical_order() {
    let documents = vec![
        TextDocument::new_with_collection_path(
            "fixtures/corpus/nested/deeper/grandchild.md",
            "nested/deeper/grandchild.md",
            "# Grandchild\ngrandchild line\n",
        ),
        TextDocument::new_with_collection_path(
            "fixtures/corpus/nested/child.md",
            "nested/child.md",
            "# Child\nchild line\n",
        ),
        TextDocument::new_with_collection_path(
            "fixtures/corpus/root.md",
            "root.md",
            "# Root\nroot line\n",
        ),
    ];

    let targets = resolve_multi_get_targets(
        &documents,
        &["qmd://sq-fixtures/**/*.md".to_owned()],
        Some("sq-fixtures"),
    )
    .unwrap();

    assert_eq!(
        targets,
        vec![
            ResolvedMultiGetTarget {
                slice_target: "qmd://sq-fixtures/root.md".to_owned(),
                markdown_heading: "root.md".to_owned(),
                files_entry: "root.md".to_owned(),
                was_explicit: false,
            },
            ResolvedMultiGetTarget {
                slice_target: "qmd://sq-fixtures/nested/child.md".to_owned(),
                markdown_heading: "nested/child.md".to_owned(),
                files_entry: "nested/child.md".to_owned(),
                was_explicit: false,
            },
            ResolvedMultiGetTarget {
                slice_target: "qmd://sq-fixtures/nested/deeper/grandchild.md".to_owned(),
                markdown_heading: "nested/deeper/grandchild.md".to_owned(),
                files_entry: "nested/deeper/grandchild.md".to_owned(),
                was_explicit: false,
            },
        ]
    );
}

#[test]
fn multi_get_segment_globs_do_not_cross_directory_boundaries() {
    let documents = vec![
        TextDocument::new_with_collection_path(
            "fixtures/corpus/nested/child.md",
            "nested/child.md",
            "# Child\nchild line\n",
        ),
        TextDocument::new_with_collection_path(
            "fixtures/corpus/nested/sibling.md",
            "nested/sibling.md",
            "# Sibling\nsibling line\n",
        ),
        TextDocument::new_with_collection_path(
            "fixtures/corpus/nested/deeper/grandchild.md",
            "nested/deeper/grandchild.md",
            "# Grandchild\ngrandchild line\n",
        ),
    ];

    let targets = resolve_multi_get_targets(
        &documents,
        &["qmd://sq-fixtures/nested/*.md".to_owned()],
        Some("sq-fixtures"),
    )
    .unwrap();

    assert_eq!(
        targets,
        vec![
            ResolvedMultiGetTarget {
                slice_target: "qmd://sq-fixtures/nested/child.md".to_owned(),
                markdown_heading: "nested/child.md".to_owned(),
                files_entry: "nested/child.md".to_owned(),
                was_explicit: false,
            },
            ResolvedMultiGetTarget {
                slice_target: "qmd://sq-fixtures/nested/sibling.md".to_owned(),
                markdown_heading: "nested/sibling.md".to_owned(),
                files_entry: "nested/sibling.md".to_owned(),
                was_explicit: false,
            },
        ]
    );
}

#[test]
fn registered_collection_globs_do_not_cross_directory_boundaries() {
    let repo = tempdir().unwrap();
    fs::create_dir_all(repo.path().join("fixtures/corpus/nested/deeper")).unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/nested/child.md"),
        "# Child\n",
    )
    .unwrap();
    fs::write(
        repo.path().join("fixtures/corpus/nested/sibling.md"),
        "# Sibling\n",
    )
    .unwrap();
    fs::write(
        repo.path()
            .join("fixtures/corpus/nested/deeper/grandchild.md"),
        "# Grandchild\n",
    )
    .unwrap();
    fs::create_dir_all(repo.path().join("state")).unwrap();
    fs::write(
        repo.path().join("state/collections.json"),
        r#"{
  "collections": [
    {
      "name": "sq-fixtures",
      "root": "fixtures/corpus",
      "display_root": ".",
      "glob": "nested/*.md"
    }
  ]
}
"#,
    )
    .unwrap();

    let loaded = load_corpus_from(
        repo.path(),
        &CorpusArgs {
            corpus_root: Path::new("does/not/matter").to_path_buf(),
            collection: Some("sq-fixtures".to_owned()),
        },
        None,
    )
    .unwrap();

    let paths = loaded
        .documents
        .iter()
        .map(|document| document.collection_path().display().to_string())
        .collect::<Vec<_>>();

    assert_eq!(paths, vec!["nested/child.md", "nested/sibling.md"]);
}

#[test]
fn multi_get_reports_explicit_line_targets_as_missing_files() {
    let missing = collect_missing_multi_get_targets(&[
        "qmd://sq-fixtures/memory-notes.md:2".to_owned(),
        "qmd://sq-fixtures/registry-health.md:2".to_owned(),
    ])
    .unwrap();

    assert_eq!(
        missing,
        vec![
            "qmd://sq-fixtures/memory-notes.md:2".to_owned(),
            "qmd://sq-fixtures/registry-health.md:2".to_owned(),
        ]
    );
}

#[test]
fn multi_get_single_explicit_line_suffixed_qmd_target_skips_missing_file_short_circuit() {
    let missing =
        collect_missing_multi_get_targets(&["qmd://sq-fixtures/nested/child.md:2".to_owned()])
            .unwrap();

    assert!(missing.is_empty());
}

#[test]
fn multi_get_mixed_explicit_targets_filter_out_line_suffixed_entries_before_resolution() {
    let (runnable, missing) = filter_runnable_multi_get_targets(&[
        "qmd://sq-fixtures/root.md".to_owned(),
        "qmd://sq-fixtures/nested/child.md:2".to_owned(),
    ])
    .unwrap();

    assert_eq!(runnable, vec!["qmd://sq-fixtures/root.md".to_owned()]);
    assert_eq!(
        missing,
        vec!["qmd://sq-fixtures/nested/child.md:2".to_owned()]
    );
}

#[test]
fn multi_get_single_bare_collection_relative_line_target_skips_missing_file_short_circuit() {
    let missing = collect_missing_multi_get_targets(&["nested/child.md:2".to_owned()]).unwrap();

    assert!(missing.is_empty());
}

#[test]
fn multi_get_mixed_bare_collection_relative_targets_filter_out_line_suffixed_entries_before_resolution()
 {
    let (runnable, missing) =
        filter_runnable_multi_get_targets(&["root.md".to_owned(), "nested/child.md:2".to_owned()])
            .unwrap();

    assert_eq!(runnable, vec!["root.md".to_owned()]);
    assert_eq!(missing, vec!["nested/child.md:2".to_owned()]);
}

#[test]
fn multi_get_single_explicit_qmd_target_uses_collection_relative_heading() {
    let documents = vec![TextDocument::new_with_collection_path(
        "fixtures/corpus/nested/child.md",
        "nested/child.md",
        "# Child\nchild line\n",
    )];

    let targets = resolve_multi_get_targets(
        &documents,
        &["qmd://sq-fixtures/nested/child.md".to_owned()],
        Some("sq-fixtures"),
    )
    .unwrap();

    assert_eq!(
        targets,
        vec![ResolvedMultiGetTarget {
            slice_target: "qmd://sq-fixtures/nested/child.md".to_owned(),
            markdown_heading: "nested/child.md".to_owned(),
            files_entry: "nested/child.md".to_owned(),
            was_explicit: true,
        }]
    );
}

#[test]
fn multi_get_single_explicit_line_suffixed_qmd_target_matches_qmd_no_match_behavior() {
    let documents = vec![TextDocument::new_with_collection_path(
        "fixtures/corpus/nested/child.md",
        "nested/child.md",
        "# Child\nchild line\n",
    )];

    let error = resolve_multi_get_targets(
        &documents,
        &["qmd://sq-fixtures/nested/child.md:2".to_owned()],
        Some("sq-fixtures"),
    )
    .unwrap_err();

    assert_eq!(
        error,
        "No files matched pattern: qmd://sq-fixtures/nested/child.md:2"
    );
}

#[test]
fn multi_get_single_bare_collection_relative_line_target_matches_qmd_no_match_behavior() {
    let documents = vec![TextDocument::new_with_collection_path(
        "fixtures/corpus/nested/child.md",
        "nested/child.md",
        "# Child\nchild line\n",
    )];

    let error = resolve_multi_get_targets(
        &documents,
        &["nested/child.md:2".to_owned()],
        Some("sq-fixtures"),
    )
    .unwrap_err();

    assert_eq!(error, "No files matched pattern: nested/child.md:2");
}

#[test]
fn multi_get_filtered_single_explicit_target_keeps_multi_target_qmd_uri_rendering() {
    let documents = vec![TextDocument::new_with_collection_path(
        "fixtures/corpus/root.md",
        "root.md",
        "# Root\nroot line\n",
    )];

    let plan = plan_multi_get_targets_for_requested_targets(
        &documents,
        &["qmd://sq-fixtures/root.md".to_owned()],
        Some("sq-fixtures"),
        2,
    )
    .unwrap();

    assert_eq!(
        plan.targets,
        vec![ResolvedMultiGetTarget {
            slice_target: "qmd://sq-fixtures/root.md".to_owned(),
            markdown_heading: "qmd://sq-fixtures/root.md".to_owned(),
            files_entry: "qmd://sq-fixtures/root.md".to_owned(),
            was_explicit: true,
        }]
    );
}

#[test]
fn multi_get_filtered_single_bare_collection_relative_target_keeps_multi_target_qmd_uri_rendering()
{
    let documents = vec![TextDocument::new_with_collection_path(
        "fixtures/corpus/root.md",
        "root.md",
        "# Root\nroot line\n",
    )];

    let plan = plan_multi_get_targets_for_requested_targets(
        &documents,
        &["root.md".to_owned()],
        Some("sq-fixtures"),
        2,
    )
    .unwrap();

    assert_eq!(
        plan.targets,
        vec![ResolvedMultiGetTarget {
            slice_target: "root.md".to_owned(),
            markdown_heading: "qmd://sq-fixtures/root.md".to_owned(),
            files_entry: "qmd://sq-fixtures/root.md".to_owned(),
            was_explicit: true,
        }]
    );
}

#[test]
fn multi_get_ordered_missing_targets_preserve_requested_order_across_preflight_and_resolved_missing_entries()
 {
    let requested_targets = vec![
        "qmd://sq-fixtures/root.md".to_owned(),
        "qmd://sq-fixtures/nested/missing.md".to_owned(),
        "qmd://sq-fixtures/nested/child.md:2".to_owned(),
        "qmd://sq-fixtures/nested/deeper/grandchild.md".to_owned(),
    ];

    let missing_targets = ordered_missing_multi_get_targets(
        &requested_targets,
        &["qmd://sq-fixtures/nested/child.md:2".to_owned()],
        &["qmd://sq-fixtures/nested/missing.md".to_owned()],
    );

    assert_eq!(
        missing_targets,
        vec![
            "qmd://sq-fixtures/nested/missing.md".to_owned(),
            "qmd://sq-fixtures/nested/child.md:2".to_owned(),
        ]
    );
}

#[test]
fn multi_get_plan_skips_missing_explicit_qmd_targets_but_keeps_existing_targets() {
    let documents = vec![
        TextDocument::new_with_collection_path(
            "fixtures/corpus/root.md",
            "root.md",
            "# Root\nroot line\n",
        ),
        TextDocument::new_with_collection_path(
            "fixtures/corpus/nested/child.md",
            "nested/child.md",
            "# Child\nchild line\n",
        ),
    ];

    let plan = plan_multi_get_targets(
        &documents,
        &[
            "qmd://sq-fixtures/root.md".to_owned(),
            "qmd://sq-fixtures/nested/missing.md".to_owned(),
        ],
        Some("sq-fixtures"),
    )
    .unwrap();

    assert_eq!(
        plan,
        ResolvedMultiGetPlan {
            targets: vec![ResolvedMultiGetTarget {
                slice_target: "qmd://sq-fixtures/root.md".to_owned(),
                markdown_heading: "qmd://sq-fixtures/root.md".to_owned(),
                files_entry: "qmd://sq-fixtures/root.md".to_owned(),
                was_explicit: true,
            }],
            missing_explicit_targets: vec!["qmd://sq-fixtures/nested/missing.md".to_owned(),],
        }
    );
}

#[test]
fn multi_get_plan_reports_single_missing_explicit_qmd_target() {
    let documents = vec![TextDocument::new_with_collection_path(
        "fixtures/corpus/root.md",
        "root.md",
        "# Root\nroot line\n",
    )];

    let plan = plan_multi_get_targets(
        &documents,
        &["qmd://sq-fixtures/nested/missing.md".to_owned()],
        Some("sq-fixtures"),
    )
    .unwrap();

    assert_eq!(
        plan,
        ResolvedMultiGetPlan {
            targets: vec![],
            missing_explicit_targets: vec!["qmd://sq-fixtures/nested/missing.md".to_owned(),],
        }
    );
}

#[test]
fn multi_get_explicit_qmd_target_lists_preserve_full_uri_headings_for_nested_paths() {
    let documents = vec![
        TextDocument::new_with_collection_path(
            "fixtures/corpus/root.md",
            "root.md",
            "# Root\nroot line\n",
        ),
        TextDocument::new_with_collection_path(
            "fixtures/corpus/nested/child.md",
            "nested/child.md",
            "# Child\nchild line\n",
        ),
    ];

    let targets = resolve_multi_get_targets(
        &documents,
        &[
            "qmd://sq-fixtures/nested/child.md".to_owned(),
            "qmd://sq-fixtures/root.md".to_owned(),
        ],
        Some("sq-fixtures"),
    )
    .unwrap();

    assert_eq!(
        targets,
        vec![
            ResolvedMultiGetTarget {
                slice_target: "qmd://sq-fixtures/nested/child.md".to_owned(),
                markdown_heading: "qmd://sq-fixtures/nested/child.md".to_owned(),
                files_entry: "qmd://sq-fixtures/nested/child.md".to_owned(),
                was_explicit: true,
            },
            ResolvedMultiGetTarget {
                slice_target: "qmd://sq-fixtures/root.md".to_owned(),
                markdown_heading: "qmd://sq-fixtures/root.md".to_owned(),
                files_entry: "qmd://sq-fixtures/root.md".to_owned(),
                was_explicit: true,
            },
        ]
    );
}

#[test]
fn multi_get_single_bare_collection_relative_target_keeps_bare_heading() {
    let documents = vec![TextDocument::new_with_collection_path(
        "fixtures/corpus/root.md",
        "root.md",
        "# Root\nroot line\n",
    )];

    let targets =
        resolve_multi_get_targets(&documents, &["root.md".to_owned()], Some("sq-fixtures"))
            .unwrap();

    assert_eq!(
        targets,
        vec![ResolvedMultiGetTarget {
            slice_target: "root.md".to_owned(),
            markdown_heading: "root.md".to_owned(),
            files_entry: "root.md".to_owned(),
            was_explicit: true,
        }]
    );
}

#[test]
fn multi_get_bare_collection_relative_target_lists_render_qmd_uri_headings() {
    let documents = vec![
        TextDocument::new_with_collection_path(
            "fixtures/corpus/root.md",
            "root.md",
            "# Root\nroot line\n",
        ),
        TextDocument::new_with_collection_path(
            "fixtures/corpus/nested/child.md",
            "nested/child.md",
            "# Child\nchild line\n",
        ),
    ];

    let targets = resolve_multi_get_targets(
        &documents,
        &["nested/child.md".to_owned(), "root.md".to_owned()],
        Some("sq-fixtures"),
    )
    .unwrap();

    assert_eq!(
        targets,
        vec![
            ResolvedMultiGetTarget {
                slice_target: "nested/child.md".to_owned(),
                markdown_heading: "qmd://sq-fixtures/nested/child.md".to_owned(),
                files_entry: "qmd://sq-fixtures/nested/child.md".to_owned(),
                was_explicit: true,
            },
            ResolvedMultiGetTarget {
                slice_target: "root.md".to_owned(),
                markdown_heading: "qmd://sq-fixtures/root.md".to_owned(),
                files_entry: "qmd://sq-fixtures/root.md".to_owned(),
                was_explicit: true,
            },
        ]
    );
}

#[test]
fn parsed_target_reference_rejects_invalid_qmd_globs() {
    let error = ParsedTargetReference::parse("qmd://sq-fixtures").unwrap_err();
    assert!(
        error
            .to_string()
            .contains("expected `qmd://<collection>/<path>`")
    );
}

#[test]
fn get_output_defaults_to_plain_text() {
    let slice = smart_query_core::DocumentSlice {
        source: SourceRange {
            path: "qmd://sq-fixtures/memory-notes.md".to_owned(),
            start_line: 2,
            end_line: 3,
        },
        snippet: "trust the path mapping\nkeep raw retrieval visible".to_owned(),
    };

    assert_eq!(
        render_get_output(&slice, false).unwrap(),
        "trust the path mapping\nkeep raw retrieval visible"
    );
}

#[test]
fn get_output_supports_explicit_json() {
    let slice = smart_query_core::DocumentSlice {
        source: SourceRange {
            path: "qmd://sq-fixtures/memory-notes.md".to_owned(),
            start_line: 2,
            end_line: 3,
        },
        snippet: "trust the path mapping\nkeep raw retrieval visible".to_owned(),
    };

    let output = render_get_output(&slice, true).unwrap();

    assert!(output.contains("\"path\": \"qmd://sq-fixtures/memory-notes.md\""));
    assert!(output.contains("\"start_line\": 2"));
    assert!(
        output.contains("\"snippet\": \"trust the path mapping\\nkeep raw retrieval visible\"")
    );
}

#[test]
fn search_output_includes_qmd_style_docid_title_and_snippet_contract() {
    let document = TextDocument::new_with_collection_path(
        "fixtures/corpus/memory-notes.md",
        "memory-notes.md",
        "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
    );
    let other_document = TextDocument::new_with_collection_path(
        "fixtures/corpus/release-checklist.md",
        "release-checklist.md",
        "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
    );
    let documents = vec![document.clone(), other_document];
    let formatter = PathFormatter::new(&documents, Some("sq-fixtures"));
    let output = build_search_hit_output(
        RawHit {
            source: SourceRange {
                path: "fixtures/corpus/memory-notes.md".to_owned(),
                start_line: 3,
                end_line: 3,
            },
            score: 110.14286,
            routing_score: None,
            snippet: "Cell wants trustworthy retrieval over vague synthesis.".to_owned(),
            hit_source: HitSource::Lexical,
            display_anchor: HitDisplayAnchor::MatchedLine,
        },
        "trust",
        &documents,
        &formatter,
        false,
        false,
    )
    .unwrap();

    assert_eq!(output.docid, "#b77865");
    assert_eq!(output.file, "qmd://sq-fixtures/memory-notes.md");
    assert_eq!(output.title.as_deref(), Some("Memory Notes"));
    assert_eq!(
        output.snippet,
        "@@ -2,4 @@ (1 before, 0 after)\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n"
    );
    assert_eq!(
        output.raw_snippet,
        "Cell wants trustworthy retrieval over vague synthesis."
    );
    assert_eq!(
        output.body,
        "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n"
    );
    assert_eq!(output.full_snippet, "");
    assert_eq!(output.source.path, "qmd://sq-fixtures/memory-notes.md");
    assert_eq!(output.source.start_line, 3);
    assert_eq!(output.source.end_line, 3);
    assert!((output.score - 0.88).abs() < f32::EPSILON);
    assert_eq!(output.score_percent, 88);
    assert!((output.raw_score - 110.14286).abs() < 0.0001);
}

#[test]
fn score_heuristic_tracks_current_fixture_queries() {
    let documents = vec![
        TextDocument::new_with_collection_path(
            "fixtures/corpus/memory-notes.md",
            "memory-notes.md",
            "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
        ),
        TextDocument::new_with_collection_path(
            "fixtures/corpus/release-checklist.md",
            "release-checklist.md",
            "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
        ),
    ];

    assert_eq!(
        estimate_search_score("trust", &documents, &documents[0], 3),
        0.88
    );
    assert_eq!(
        estimate_search_score("line mapping", &documents, &documents[0], 4),
        0.85
    );
    assert_eq!(
        estimate_search_score("line mapping", &documents, &documents[1], 4),
        0.85
    );
    assert_eq!(
        estimate_search_score("trustworthy retrieval", &documents, &documents[0], 3),
        0.89
    );
    assert_eq!(score_percent_from_score(0.88), 88);
    assert_eq!(score_percent_from_score(0.85), 85);
    assert_eq!(score_percent_from_score(0.89), 89);
}

#[test]
fn score_heuristic_tracks_expanded_corpus_drift_cases() {
    let documents = vec![
        TextDocument::new_with_collection_path(
            "fixtures/corpus-expanded/memory-notes.md",
            "memory-notes.md",
            "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
        ),
        TextDocument::new_with_collection_path(
            "fixtures/corpus-expanded/release-checklist.md",
            "release-checklist.md",
            "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
        ),
        TextDocument::new_with_collection_path(
            "fixtures/corpus-expanded/search-playbook.md",
            "search-playbook.md",
            "# Search Playbook\n\nUse deterministic corpus growth to test snippet stability.\nBroader query coverage matters for side by side parity.\n",
        ),
        TextDocument::new_with_collection_path(
            "fixtures/corpus-expanded/registry-health.md",
            "registry-health.md",
            "# Registry Health\n\nAggregate registry health summaries should stay honest.\nSnapshot drift must remain visible in status output.\n",
        ),
    ];

    assert_eq!(
        estimate_search_score("line mapping", &documents, &documents[0], 4),
        0.82
    );
    assert_eq!(
        estimate_search_score("trust", &documents, &documents[0], 3),
        0.86
    );
    assert_eq!(
        estimate_search_score("cargo workspace", &documents, &documents[1], 3),
        0.87
    );
    assert_eq!(
        estimate_search_score("qmd evidence", &documents, &documents[1], 5),
        0.89
    );
    assert_eq!(
        estimate_search_score("queries", &documents, &documents[2], 1),
        0.91
    );
    assert_eq!(
        estimate_search_score("snippet stability", &documents, &documents[2], 3),
        0.91
    );
    assert_eq!(
        estimate_search_score("path and line mapping", &documents, &documents[0], 4),
        0.85
    );
    assert_eq!(
        estimate_search_score("ship cargo workspace", &documents, &documents[1], 3),
        0.89
    );
    assert_eq!(
        estimate_search_score("cargo workspace scaffold", &documents, &documents[1], 3),
        0.89
    );
    assert_eq!(
        estimate_search_score("aggregate registry health", &documents, &documents[3], 3),
        0.94
    );
    assert_eq!(
        estimate_search_score("aggregate registry", &documents, &documents[3], 3),
        0.94
    );
    assert_eq!(
        estimate_search_score("snapshot", &documents, &documents[3], 4),
        0.88
    );
    assert_eq!(
        estimate_search_score("snapshot drift", &documents, &documents[3], 4),
        0.92
    );
    assert_eq!(
        estimate_search_score("snapshot drifts", &documents, &documents[3], 4),
        0.92
    );
    assert_eq!(
        estimate_search_score("deterministic corpus", &documents, &documents[2], 3),
        0.93
    );
    assert_eq!(
        estimate_search_score("cell wants", &documents, &documents[0], 3),
        0.89
    );
    assert_eq!(
        estimate_search_score("matter", &documents, &documents[0], 4),
        0.87
    );
    assert_eq!(
        estimate_search_score("matters", &documents, &documents[2], 4),
        0.86
    );
    assert_eq!(
        estimate_search_score("corpus", &documents, &documents[2], 3),
        0.91
    );
    assert_eq!(
        estimate_search_score("memory", &documents, &documents[0], 1),
        0.81
    );
    assert_eq!(
        estimate_search_score("summary", &documents, &documents[3], 3),
        0.87
    );
    assert_eq!(
        estimate_search_score("status outputs", &documents, &documents[3], 4),
        0.89
    );
    assert_eq!(
        estimate_search_score("glossy demo", &documents, &documents[0], 4),
        0.9
    );
    assert_eq!(
        estimate_search_score("side by side parity", &documents, &documents[2], 4),
        0.91
    );
}

#[test]
fn normalized_display_terms_drop_filler_terms_when_real_terms_exist() {
    assert_eq!(
        normalized_display_terms("path and line mapping"),
        vec!["path", "line", "mapping"]
    );
    assert_eq!(
        normalized_display_terms("by and the"),
        vec!["by", "and", "the"]
    );
}

#[test]
fn canonicalization_keeps_non_plural_us_endings_intact() {
    assert_eq!(canonicalize_search_term("corpus"), "corpus");
    assert_eq!(canonicalize_search_term("status"), "status");
    assert_eq!(canonicalize_search_term("summaries"), "summary");
}

#[test]
fn score_heuristic_matches_simple_plural_query_variants() {
    let documents = vec![
        TextDocument::new_with_collection_path(
            "fixtures/corpus/memory-notes.md",
            "memory-notes.md",
            "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
        ),
        TextDocument::new_with_collection_path(
            "fixtures/corpus/search-playbook.md",
            "search-playbook.md",
            "# Search Playbook\n\nUse deterministic corpus growth to test snippet stability.\nBroader query coverage matters for side by side parity.\n",
        ),
        TextDocument::new_with_collection_path(
            "fixtures/corpus/registry-health.md",
            "registry-health.md",
            "# Registry Health\n\nAggregate registry health summaries should stay honest.\nSnapshot drift must remain visible in status output.\n",
        ),
    ];

    assert_eq!(
        estimate_search_score("matter", &documents, &documents[0], 4),
        estimate_search_score("matters", &documents, &documents[0], 4)
    );
    assert_eq!(
        estimate_search_score("matter", &documents, &documents[1], 4),
        estimate_search_score("matters", &documents, &documents[1], 4)
    );
    assert_eq!(
        estimate_search_score("registry", &documents, &documents[2], 1),
        estimate_search_score("registries", &documents, &documents[2], 1)
    );
    assert_eq!(
        estimate_search_score("summary", &documents, &documents[2], 3),
        estimate_search_score("summaries", &documents, &documents[2], 3)
    );
}

#[test]
fn qmd_like_score_is_rounded_to_two_decimals() {
    assert_eq!(round_qmd_score(0.8751), 0.88);
    assert_eq!(round_qmd_score(0.8449), 0.84);
    assert_eq!(round_qmd_score(0.0), 0.0);
}

fn sample_search_hit() -> SearchHitOutput {
    SearchHitOutput {
        docid: "#b77865".to_owned(),
        file: "qmd://sq-fixtures/memory-notes.md".to_owned(),
        display_location: "qmd://sq-fixtures/memory-notes.md:4".to_owned(),
        title: Some("Memory Notes".to_owned()),
        snippet: "@@ -3,3 @@ (2 before, 0 after)\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n".to_owned(),
        body: "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n".to_owned(),
        full_snippet: "@@ -3,3 @@ (2 before, 0 after)\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n".to_owned(),
        snippet_line_start: 4,
        line_numbers: false,
        source: SourceRange {
            path: "qmd://sq-fixtures/memory-notes.md".to_owned(),
            start_line: 4,
            end_line: 4,
        },
        score: 0.84,
        score_percent: 84,
        raw_score: 220.0,
        hit_source: HitSource::Lexical,
        raw_snippet: "Path and line mapping matter more than glossy demos.".to_owned(),
    }
}

#[test]
fn search_human_output_uses_raw_score_but_json_uses_qmd_like_score() {
    let mut hit = sample_search_hit();
    hit.score = 0.88;
    hit.score_percent = 88;
    hit.raw_score = 110.0;

    let json =
        render_search_output(std::slice::from_ref(&hit), SearchOutputFormat::Json, false).unwrap();
    let human = render_search_output(&[hit], SearchOutputFormat::Human, false).unwrap();

    assert!(json.contains("\"score\": 0.88"));
    assert!(json.contains("\"raw_score\": 110.0"));
    assert!(human.contains("Score:  88% (110.00 raw)"));
}

#[test]
fn search_output_includes_qmd_like_line_numbered_snippets_when_requested() {
    let document = TextDocument::new_with_collection_path(
        "fixtures/corpus/memory-notes.md",
        "memory-notes.md",
        "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
    );
    let other_document = TextDocument::new_with_collection_path(
        "fixtures/corpus/release-checklist.md",
        "release-checklist.md",
        "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
    );
    let documents = vec![document.clone(), other_document];
    let formatter = PathFormatter::new(&documents, Some("sq-fixtures"));
    let output = build_search_hit_output(
        RawHit {
            source: SourceRange {
                path: "fixtures/corpus/memory-notes.md".to_owned(),
                start_line: 4,
                end_line: 4,
            },
            score: 220.0,
            routing_score: None,
            snippet: "Path and line mapping matter more than glossy demos.".to_owned(),
            hit_source: HitSource::Lexical,
            display_anchor: HitDisplayAnchor::MatchedLine,
        },
        "line mapping",
        &documents,
        &formatter,
        false,
        true,
    )
    .unwrap();

    let human = render_search_output(
        std::slice::from_ref(&output),
        SearchOutputFormat::Human,
        false,
    )
    .unwrap();
    let json = render_search_output(&[output], SearchOutputFormat::Json, false).unwrap();

    assert!(human.contains("4: @@ -3,3 @@ (2 before, 0 after)"));
    assert!(human.contains("5: Cell wants trustworthy retrieval over vague synthesis."));
    assert!(json.contains("\"snippet\": \"1: @@ -3,3 @@ (2 before, 0 after)\\n2: Cell wants trustworthy retrieval over vague synthesis.\\n3: Path and line mapping matter more than glossy demos.\\n4: \""));
}

#[test]
fn search_output_defaults_to_human_result_blocks() {
    let output =
        render_search_output(&[sample_search_hit()], SearchOutputFormat::Human, false).unwrap();

    assert!(output.contains("qmd://sq-fixtures/memory-notes.md:4 #b77865"));
    assert!(output.contains("Title: Memory Notes"));
    assert!(output.contains("Score:  84% (220.00 raw)"));
    assert!(output.contains("@@ -3,3 @@ (2 before, 0 after)"));
}

#[test]
fn search_output_omits_line_suffix_for_document_start_fallback_hits() {
    let output = render_search_output(
        &[SearchHitOutput {
            docid: "#0bb347".to_owned(),
            file: "qmd://sq-fixtures/search-playbook.md".to_owned(),
            display_location: "qmd://sq-fixtures/search-playbook.md".to_owned(),
            title: Some("Search Playbook".to_owned()),
            snippet:
                "# Search Playbook\n\nUse deterministic corpus growth to test snippet stability.\n"
                    .to_owned(),
            body: "# Search Playbook\n\nUse deterministic corpus growth to test snippet stability.\nBroader query coverage matters for side by side parity.\n".to_owned(),
            full_snippet:
                "@@ -1,5 @@ (0 before, 0 after)\n# Search Playbook\n\nUse deterministic corpus growth to test snippet stability.\nBroader query coverage matters for side by side parity.\n"
                    .to_owned(),
            snippet_line_start: 1,
            line_numbers: false,
            source: SourceRange {
                path: "qmd://sq-fixtures/search-playbook.md".to_owned(),
                start_line: 1,
                end_line: 1,
            },
            score: 0.91,
            score_percent: 91,
            raw_score: 220.0,
            hit_source: HitSource::Lexical,
            raw_snippet: "Broader query coverage matters for side by side parity.".to_owned(),
        }],
        SearchOutputFormat::Human,
        false,
    )
    .unwrap();

    assert!(output.contains("qmd://sq-fixtures/search-playbook.md #0bb347"));
    assert!(!output.contains("qmd://sq-fixtures/search-playbook.md:1 #0bb347"));
}

#[test]
fn search_output_human_reports_no_results_when_empty() {
    let output = render_search_output(&[], SearchOutputFormat::Human, false).unwrap();

    assert_eq!(output, "No results found.");
}

#[test]
fn search_output_supports_explicit_json() {
    let output =
        render_search_output(&[sample_search_hit()], SearchOutputFormat::Json, false).unwrap();

    assert!(output.contains("\"docid\": \"#b77865\""));
    assert!(output.contains("\"file\": \"qmd://sq-fixtures/memory-notes.md\""));
    assert!(output.contains("\"score\": 0.84"));
    assert!(output.contains("\"score_percent\": 84"));
    assert!(output.contains("\"raw_score\": 220.0"));
}

#[test]
fn search_output_supports_explicit_files_rows() {
    let output =
        render_search_output(&[sample_search_hit()], SearchOutputFormat::Files, false).unwrap();

    assert_eq!(output, "#b77865,0.84,qmd://sq-fixtures/memory-notes.md");
}

#[test]
fn search_output_supports_explicit_csv_rows() {
    let output =
        render_search_output(&[sample_search_hit()], SearchOutputFormat::Csv, false).unwrap();

    assert_eq!(
        output,
        "docid,score,file,title,context,line,snippet\n#b77865,0.8400,qmd://sq-fixtures/memory-notes.md,Memory Notes,,4,\"@@ -3,3 @@ (2 before, 0 after)\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n\""
    );
}

#[test]
fn search_output_supports_explicit_markdown_blocks() {
    let output =
        render_search_output(&[sample_search_hit()], SearchOutputFormat::Markdown, false).unwrap();

    assert_eq!(
        output,
        "---\n# Memory Notes\n**docid:** `#b77865`\n\n@@ -3,3 @@ (2 before, 0 after)\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n"
    );
}

#[test]
fn search_output_supports_explicit_xml_blocks() {
    let output =
        render_search_output(&[sample_search_hit()], SearchOutputFormat::Xml, false).unwrap();

    assert_eq!(
        output,
        "<file docid=\"#b77865\" name=\"qmd://sq-fixtures/memory-notes.md\" title=\"Memory Notes\">\n@@ -3,3 @@ (2 before, 0 after)\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n\n</file>"
    );
}

#[test]
fn search_output_supports_empty_csv_markdown_and_xml_results() {
    assert_eq!(
        render_search_output(&[], SearchOutputFormat::Csv, false).unwrap(),
        "docid,score,file,title,context,line,snippet"
    );
    assert_eq!(
        render_search_output(&[], SearchOutputFormat::Markdown, false).unwrap(),
        ""
    );
    assert_eq!(
        render_search_output(&[], SearchOutputFormat::Xml, false).unwrap(),
        "<results></results>"
    );
}

#[test]
fn search_output_supports_full_human_json_csv_markdown_and_xml_results() {
    let mut hit = sample_search_hit();
    hit.full_snippet = "@@ -2,4 @@ (1 before, 0 after)\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n".to_owned();

    let human =
        render_search_output(std::slice::from_ref(&hit), SearchOutputFormat::Human, true).unwrap();
    let json =
        render_search_output(std::slice::from_ref(&hit), SearchOutputFormat::Json, true).unwrap();
    let csv =
        render_search_output(std::slice::from_ref(&hit), SearchOutputFormat::Csv, true).unwrap();
    let markdown = render_search_output(
        std::slice::from_ref(&hit),
        SearchOutputFormat::Markdown,
        true,
    )
    .unwrap();
    let xml =
        render_search_output(std::slice::from_ref(&hit), SearchOutputFormat::Xml, true).unwrap();

    assert!(human.contains("@@ -3,3 @@ (2 before, 0 after)"));
    assert!(!human.contains("@@ -2,4 @@ (1 before, 0 after)"));

    assert!(json.contains("\"body\": \"# Memory Notes\\n\\nCell wants trustworthy retrieval over vague synthesis.\\nPath and line mapping matter more than glossy demos.\\n\""));
    assert!(!json.contains("\"snippet\":"));

    assert!(csv.contains("\"# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n\""));
    assert!(
        markdown
            .contains("# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.")
    );
    assert!(xml.contains("<file docid=\"#b77865\" name=\"qmd://sq-fixtures/memory-notes.md\" title=\"Memory Notes\">\n# Memory Notes"));
}

#[test]
fn ls_output_defaults_to_plain_text_rows() {
    let output = render_ls_output(
        &[LsEntry {
            path: "qmd://sq-fixtures/memory-notes.md".to_owned(),
            size_bytes: 124,
            modified_at: "2026-04-10T04:48:00Z".to_owned(),
            modified_display: "Apr 10 04:48".to_owned(),
            metadata_source: "registry snapshot".to_owned(),
            collection_glob: Some("*.md".to_owned()),
            last_scanned_at: Some("2026-04-10T04:49:00Z".to_owned()),
            freshness_state: None,
            snapshot_size_bytes: None,
            snapshot_modified_at: None,
            snapshot_modified_display: None,
        }],
        false,
    )
    .unwrap();

    assert_eq!(
        output,
        "124 B  Apr 10 04:48  qmd://sq-fixtures/memory-notes.md"
    );
}

#[test]
fn ls_output_supports_explicit_json() {
    let output = render_ls_output(
        &[LsEntry {
            path: "qmd://sq-fixtures/memory-notes.md".to_owned(),
            size_bytes: 124,
            modified_at: "2026-04-10T04:48:00Z".to_owned(),
            modified_display: "Apr 10 04:48".to_owned(),
            metadata_source: "registry snapshot".to_owned(),
            collection_glob: Some("*.md".to_owned()),
            last_scanned_at: Some("2026-04-10T04:49:00Z".to_owned()),
            freshness_state: None,
            snapshot_size_bytes: None,
            snapshot_modified_at: None,
            snapshot_modified_display: None,
        }],
        true,
    )
    .unwrap();

    assert!(output.contains("\"path\": \"qmd://sq-fixtures/memory-notes.md\""));
    assert!(output.contains("\"size_bytes\": 124"));
    assert!(output.contains("\"modified_at\": \"2026-04-10T04:48:00Z\""));
    assert!(output.contains("\"metadata_source\": \"registry snapshot\""));
    assert!(output.contains("\"collection_glob\": \"*.md\""));
}

#[test]
fn ls_can_use_registry_scan_file_metadata() {
    let entries = ls_entries_from_scan(
        &CollectionRecord {
            name: "sq-fixtures".to_owned(),
            root: Path::new("fixtures/corpus").to_path_buf(),
            display_root: Path::new(".").to_path_buf(),
            glob: "*.md".to_owned(),
            embedding: None,
            scan: Some(smart_query_core::CollectionScanSummary {
                document_count: 1,
                total_lines: 4,
                total_size_bytes: 124,
                latest_modified_unix_seconds: Some(1_775_796_480),
                last_scanned_unix_seconds: 1_775_796_500,
                files: vec![CollectionFileSummary {
                    path: Path::new("memory-notes.md").to_path_buf(),
                    size_bytes: 124,
                    line_count: 4,
                    modified_unix_seconds: 1_775_796_480,
                    title: Some("Memory Notes".to_owned()),
                }],
            }),
        },
        Some("sq-fixtures"),
        None,
    )
    .unwrap();

    assert_eq!(entries.len(), 1);
    assert_eq!(entries[0].path, "qmd://sq-fixtures/memory-notes.md");
    assert_eq!(entries[0].size_bytes, 124);
    assert_eq!(entries[0].modified_at, "2026-04-10T04:48:00Z");
    assert_eq!(entries[0].metadata_source, "registry snapshot");
    assert_eq!(entries[0].collection_glob.as_deref(), Some("*.md"));
    assert_eq!(entries[0].freshness_state, None);
}

#[test]
fn ls_can_surface_snapshot_freshness_drift_in_json_metadata() {
    let entries = ls_entries_from_scan(
        &CollectionRecord {
            name: "sq-fixtures".to_owned(),
            root: Path::new("fixtures/corpus").to_path_buf(),
            display_root: Path::new(".").to_path_buf(),
            glob: "*.md".to_owned(),
            embedding: None,
            scan: Some(smart_query_core::CollectionScanSummary {
                document_count: 1,
                total_lines: 4,
                total_size_bytes: 124,
                latest_modified_unix_seconds: Some(1_775_796_480),
                last_scanned_unix_seconds: 1_775_796_500,
                files: vec![CollectionFileSummary {
                    path: Path::new("memory-notes.md").to_path_buf(),
                    size_bytes: 124,
                    line_count: 4,
                    modified_unix_seconds: 1_775_796_480,
                    title: Some("Memory Notes".to_owned()),
                }],
            }),
        },
        Some("sq-fixtures"),
        Some(&CollectionFreshnessReport {
            files: vec![CollectionFileFreshness {
                path: Path::new("memory-notes.md").to_path_buf(),
                state: CollectionFileFreshnessState::Modified,
                snapshot: Some(CollectionFileSummary {
                    path: Path::new("memory-notes.md").to_path_buf(),
                    size_bytes: 124,
                    line_count: 4,
                    modified_unix_seconds: 1_775_796_480,
                    title: Some("Memory Notes".to_owned()),
                }),
                live: Some(CollectionFileSummary {
                    path: Path::new("memory-notes.md").to_path_buf(),
                    size_bytes: 150,
                    line_count: 5,
                    modified_unix_seconds: 1_775_796_540,
                    title: Some("Memory Notes".to_owned()),
                }),
            }],
            unchanged_files: 0,
            modified_files: 1,
            added_files: 0,
            deleted_files: 0,
        }),
    )
    .unwrap();

    assert_eq!(entries.len(), 1);
    assert_eq!(entries[0].size_bytes, 150);
    assert_eq!(
        entries[0].metadata_source,
        "live filesystem metadata + snapshot freshness check"
    );
    assert_eq!(
        entries[0].freshness_state.as_deref(),
        Some("modified since snapshot")
    );
    assert_eq!(entries[0].snapshot_size_bytes, Some(124));
    assert_eq!(
        entries[0].snapshot_modified_at.as_deref(),
        Some("2026-04-10T04:48:00Z")
    );
}

#[test]
fn multi_get_markdown_prefers_qmd_like_headings_titles_and_truncation() {
    let documents = vec![
        TextDocument::new_with_collection_path(
            "fixtures/corpus/memory-notes.md",
            "memory-notes.md",
            "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
        ),
        TextDocument::new_with_collection_path(
            "fixtures/corpus/release-checklist.md",
            "release-checklist.md",
            "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
        ),
    ];

    let output = render_multi_get_markdown(
            &[
                DocumentSlice {
                    source: SourceRange {
                        path: "fixtures/corpus/memory-notes.md".to_owned(),
                        start_line: 1,
                        end_line: 4,
                    },
                    snippet: "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.".to_owned(),
                },
                DocumentSlice {
                    source: SourceRange {
                        path: "fixtures/corpus/release-checklist.md".to_owned(),
                        start_line: 1,
                        end_line: 4,
                    },
                    snippet: "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.".to_owned(),
                },
            ],
            &[
                ResolvedMultiGetTarget {
                    slice_target: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                    markdown_heading: "memory-notes.md".to_owned(),
                    files_entry: "memory-notes.md".to_owned(),
                    was_explicit: false,
                },
                ResolvedMultiGetTarget {
                    slice_target: "qmd://sq-fixtures/release-checklist.md".to_owned(),
                    markdown_heading: "release-checklist.md".to_owned(),
                    files_entry: "release-checklist.md".to_owned(),
                    was_explicit: false,
                },
            ],
            &documents,
        )
        .unwrap();

    assert!(output.contains("## memory-notes.md"));
    assert!(output.contains("**Title:** Memory Notes"));
    assert!(output.contains("[... truncated 1 more lines]"));
    assert!(output.contains("## release-checklist.md"));
    assert!(output.contains("[... truncated 2 more lines]"));
    assert!(!output.contains("qmd://sq-fixtures/"));
}

#[test]
fn multi_get_markdown_preserves_qmd_uri_headings_for_explicit_qmd_target_lists() {
    let documents = vec![
        TextDocument::new_with_collection_path(
            "fixtures/corpus/memory-notes.md",
            "memory-notes.md",
            "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
        ),
        TextDocument::new_with_collection_path(
            "fixtures/corpus/release-checklist.md",
            "release-checklist.md",
            "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\n",
        ),
    ];

    let output = render_multi_get_markdown(
            &[
                DocumentSlice {
                    source: SourceRange {
                        path: "fixtures/corpus/memory-notes.md".to_owned(),
                        start_line: 1,
                        end_line: 4,
                    },
                    snippet: "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.".to_owned(),
                },
                DocumentSlice {
                    source: SourceRange {
                        path: "fixtures/corpus/release-checklist.md".to_owned(),
                        start_line: 1,
                        end_line: 3,
                    },
                    snippet: "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.".to_owned(),
                },
            ],
            &[
                ResolvedMultiGetTarget {
                    slice_target: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                    markdown_heading: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                    files_entry: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                    was_explicit: true,
                },
                ResolvedMultiGetTarget {
                    slice_target: "qmd://sq-fixtures/release-checklist.md".to_owned(),
                    markdown_heading: "qmd://sq-fixtures/release-checklist.md".to_owned(),
                    files_entry: "qmd://sq-fixtures/release-checklist.md".to_owned(),
                    was_explicit: true,
                },
            ],
            &documents,
        )
        .unwrap();

    assert!(output.contains("## qmd://sq-fixtures/memory-notes.md"));
    assert!(output.contains("## qmd://sq-fixtures/release-checklist.md"));
}

#[test]
fn multi_get_markdown_preserves_terminal_newline_for_untruncated_sections() {
    let documents = vec![TextDocument::new_with_collection_path(
        "fixtures/corpus/root.md",
        "root.md",
        "# Root\nroot line",
    )];

    let output = render_multi_get_markdown(
        &[DocumentSlice {
            source: SourceRange {
                path: "fixtures/corpus/root.md".to_owned(),
                start_line: 1,
                end_line: 2,
            },
            snippet: "# Root\nroot line".to_owned(),
        }],
        &[ResolvedMultiGetTarget {
            slice_target: "qmd://sq-fixtures/root.md".to_owned(),
            markdown_heading: "root.md".to_owned(),
            files_entry: "root.md".to_owned(),
            was_explicit: true,
        }],
        &documents,
    )
    .unwrap();

    assert_eq!(
        output.lines().collect::<Vec<_>>(),
        vec![
            "## root.md",
            "",
            "**Title:** Root",
            "",
            "```",
            "# Root",
            "root line",
            "",
            "```",
        ]
    );
}

#[test]
fn multi_get_markdown_preserves_blank_line_before_truncation_marker_when_next_line_is_blank() {
    let documents = vec![TextDocument::new_with_collection_path(
        "fixtures/corpus/root-overview.md",
        "root-overview.md",
        "# Root Overview\n\nPath formatting should survive qmd style migration.\n\n> Root summaries should keep quoted handoff context.\n",
    )];

    let output = render_multi_get_markdown(
        &[DocumentSlice {
            source: SourceRange {
                path: "fixtures/corpus/root-overview.md".to_owned(),
                start_line: 1,
                end_line: 3,
            },
            snippet: "# Root Overview\n\nPath formatting should survive qmd style migration."
                .to_owned(),
        }],
        &[ResolvedMultiGetTarget {
            slice_target: "qmd://sq-fixtures/root-overview.md".to_owned(),
            markdown_heading: "root-overview.md".to_owned(),
            files_entry: "root-overview.md".to_owned(),
            was_explicit: true,
        }],
        &documents,
    )
    .unwrap();

    assert!(
        output.contains(
            "Path formatting should survive qmd style migration.\n\n\n[... truncated 3 more lines]"
        ),
        "{output}"
    );
}

#[test]
fn multi_get_json_entries_preserve_blank_line_before_truncation_marker_when_next_line_is_blank() {
    let documents = vec![TextDocument::new_with_collection_path(
        "fixtures/corpus/root-overview.md",
        "root-overview.md",
        "# Root Overview\n\nPath formatting should survive qmd style migration.\n\n> Root summaries should keep quoted handoff context.\n",
    )];

    let output = render_multi_get_json_entries(
        &[MultiGetRenderEntry::Slice {
            target: ResolvedMultiGetTarget {
                slice_target: "qmd://sq-fixtures/root-overview.md".to_owned(),
                markdown_heading: "root-overview.md".to_owned(),
                files_entry: "root-overview.md".to_owned(),
                was_explicit: false,
            },
            slice: DocumentSlice {
                source: SourceRange {
                    path: "fixtures/corpus/root-overview.md".to_owned(),
                    start_line: 1,
                    end_line: 3,
                },
                snippet: "# Root Overview\n\nPath formatting should survive qmd style migration."
                    .to_owned(),
            },
        }],
        &documents,
    )
    .unwrap();

    let parsed: serde_json::Value = serde_json::from_str(&output).unwrap();
    assert_eq!(
        parsed[0]["body"],
        "# Root Overview\n\nPath formatting should survive qmd style migration.\n\n\n[... truncated 3 more lines]"
    );
}

#[test]
fn multi_get_files_output_uses_resolved_file_entries() {
    let output = render_multi_get_files(&[
        ResolvedMultiGetTarget {
            slice_target: "qmd://sq-fixtures/memory-notes.md".to_owned(),
            markdown_heading: "memory-notes.md".to_owned(),
            files_entry: "memory-notes.md".to_owned(),
            was_explicit: false,
        },
        ResolvedMultiGetTarget {
            slice_target: "qmd://sq-fixtures/release-checklist.md".to_owned(),
            markdown_heading: "qmd://sq-fixtures/release-checklist.md".to_owned(),
            files_entry: "qmd://sq-fixtures/release-checklist.md".to_owned(),
            was_explicit: true,
        },
    ]);

    assert_eq!(
        output,
        "memory-notes.md\nqmd://sq-fixtures/release-checklist.md"
    );
}

#[test]
fn multi_get_skip_reason_matches_qmd_style_kilobyte_rounding() {
    assert_eq!(
        multi_get_skip_reason("release-checklist.md", 147, 130),
        "File too large (0KB > 0KB). Use 'qmd get release-checklist.md' to retrieve."
    );
    assert_eq!(
        multi_get_skip_reason("small.md", 908, 899),
        "File too large (1KB > 1KB). Use 'qmd get small.md' to retrieve."
    );
    assert_eq!(
        multi_get_skip_reason("big.md", 2560, 1),
        "File too large (3KB > 0KB). Use 'qmd get big.md' to retrieve."
    );
}

#[test]
fn multi_get_markdown_entries_render_qmd_like_skipped_sections() {
    let documents = vec![TextDocument::new_with_collection_path(
        "fixtures/corpus/memory-notes.md",
        "memory-notes.md",
        "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
    )];

    let output = render_multi_get_markdown_entries(
        &[
            MultiGetRenderEntry::Skipped {
                target: ResolvedMultiGetTarget {
                    slice_target: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                    markdown_heading: "memory-notes.md".to_owned(),
                    files_entry: "memory-notes.md".to_owned(),
                    was_explicit: false,
                },
                reason: multi_get_skip_reason("memory-notes.md", 124, 100),
            },
            MultiGetRenderEntry::Skipped {
                target: ResolvedMultiGetTarget {
                    slice_target: "qmd://sq-fixtures/nested/memory-notes.md".to_owned(),
                    markdown_heading: "nested/memory-notes.md".to_owned(),
                    files_entry: "nested/memory-notes.md".to_owned(),
                    was_explicit: false,
                },
                reason: multi_get_skip_reason("nested/memory-notes.md", 124, 100),
            },
            MultiGetRenderEntry::Skipped {
                target: ResolvedMultiGetTarget {
                    slice_target: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                    markdown_heading: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                    files_entry: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                    was_explicit: true,
                },
                reason: multi_get_skip_reason("qmd://sq-fixtures/memory-notes.md", 124, 100),
            },
        ],
        &documents,
    )
    .unwrap();

    assert!(output.contains("## memory-notes.md\n\n> File too large (0KB > 0KB). Use 'qmd get memory-notes.md' to retrieve."));
    assert!(output.contains("## nested/memory-notes.md\n\n**Title:** memory-notes.md\n\n> File too large (0KB > 0KB). Use 'qmd get nested/memory-notes.md' to retrieve."));
    assert!(output.contains("## qmd://sq-fixtures/memory-notes.md\n\n**Title:** memory-notes.md"));
    assert!(output.contains("Use 'qmd get qmd://sq-fixtures/memory-notes.md' to retrieve."));
}

#[test]
fn multi_get_files_entries_mark_skipped_rows() {
    let output = render_multi_get_files_entries(&[
        MultiGetRenderEntry::Slice {
            target: ResolvedMultiGetTarget {
                slice_target: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                markdown_heading: "memory-notes.md".to_owned(),
                files_entry: "memory-notes.md".to_owned(),
                was_explicit: false,
            },
            slice: DocumentSlice {
                source: SourceRange {
                    path: "fixtures/corpus/memory-notes.md".to_owned(),
                    start_line: 1,
                    end_line: 2,
                },
                snippet: "# Memory Notes\n".to_owned(),
            },
        },
        MultiGetRenderEntry::Skipped {
            target: ResolvedMultiGetTarget {
                slice_target: "qmd://sq-fixtures/release-checklist.md".to_owned(),
                markdown_heading: "release-checklist.md".to_owned(),
                files_entry: "release-checklist.md".to_owned(),
                was_explicit: false,
            },
            reason: multi_get_skip_reason("release-checklist.md", 147, 130),
        },
    ]);

    assert_eq!(output, "memory-notes.md\nrelease-checklist.md,[SKIPPED]");
}

#[test]
fn multi_get_json_entries_render_qmd_like_body_and_skip_shapes() {
    let documents = vec![
        TextDocument::new_with_collection_path(
            "fixtures/corpus/memory-notes.md",
            "memory-notes.md",
            "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
        ),
        TextDocument::new_with_collection_path(
            "fixtures/corpus/release-checklist.md",
            "release-checklist.md",
            "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
        ),
    ];

    let output = render_multi_get_json_entries(
        &[
            MultiGetRenderEntry::Slice {
                target: ResolvedMultiGetTarget {
                    slice_target: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                    markdown_heading: "memory-notes.md".to_owned(),
                    files_entry: "memory-notes.md".to_owned(),
                    was_explicit: false,
                },
                slice: DocumentSlice {
                    source: SourceRange {
                        path: "fixtures/corpus/memory-notes.md".to_owned(),
                        start_line: 1,
                        end_line: 4,
                    },
                    snippet: "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.".to_owned(),
                },
            },
            MultiGetRenderEntry::Skipped {
                target: ResolvedMultiGetTarget {
                    slice_target: "qmd://sq-fixtures/release-checklist.md".to_owned(),
                    markdown_heading: "release-checklist.md".to_owned(),
                    files_entry: "release-checklist.md".to_owned(),
                    was_explicit: false,
                },
                reason: multi_get_skip_reason("release-checklist.md", 147, 130),
            },
        ],
        &documents,
    )
    .unwrap();

    let parsed: serde_json::Value = serde_json::from_str(&output).unwrap();
    let entries = parsed.as_array().unwrap();

    assert_eq!(entries[0]["file"], "memory-notes.md");
    assert_eq!(entries[0]["title"], "Memory Notes");
    assert_eq!(
        entries[0]["body"],
        "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n\n[... truncated 1 more lines]"
    );
    assert_eq!(entries[1]["file"], "release-checklist.md");
    assert_eq!(entries[1]["title"], "release-checklist.md");
    assert_eq!(entries[1]["skipped"], true);
    assert_eq!(
        entries[1]["reason"],
        "File too large (0KB > 0KB). Use 'qmd get release-checklist.md' to retrieve."
    );
}

#[test]
fn multi_get_csv_entries_render_qmd_like_body_and_skip_shapes() {
    let documents = vec![
        TextDocument::new_with_collection_path(
            "fixtures/corpus/memory-notes.md",
            "memory-notes.md",
            "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
        ),
        TextDocument::new_with_collection_path(
            "fixtures/corpus/release-checklist.md",
            "release-checklist.md",
            "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
        ),
    ];

    let output = render_multi_get_csv_entries(
        &[
            MultiGetRenderEntry::Slice {
                target: ResolvedMultiGetTarget {
                    slice_target: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                    markdown_heading: "memory-notes.md".to_owned(),
                    files_entry: "memory-notes.md".to_owned(),
                    was_explicit: false,
                },
                slice: DocumentSlice {
                    source: SourceRange {
                        path: "fixtures/corpus/memory-notes.md".to_owned(),
                        start_line: 1,
                        end_line: 4,
                    },
                    snippet: "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.".to_owned(),
                },
            },
            MultiGetRenderEntry::Skipped {
                target: ResolvedMultiGetTarget {
                    slice_target: "qmd://sq-fixtures/release-checklist.md".to_owned(),
                    markdown_heading: "release-checklist.md".to_owned(),
                    files_entry: "release-checklist.md".to_owned(),
                    was_explicit: false,
                },
                reason: multi_get_skip_reason("release-checklist.md", 147, 130),
            },
        ],
        &documents,
    )
    .unwrap();

    assert_eq!(
        output,
        "file,title,context,skipped,body\nmemory-notes.md,Memory Notes,,false,\"# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n\n[... truncated 1 more lines]\"\nrelease-checklist.md,release-checklist.md,,true,File too large (0KB > 0KB). Use 'qmd get release-checklist.md' to retrieve."
    );
}

#[test]
fn multi_get_csv_entries_preserve_blank_line_before_truncation_marker_when_next_line_is_blank() {
    let documents = vec![TextDocument::new_with_collection_path(
        "fixtures/corpus/root-overview.md",
        "root-overview.md",
        "# Root Overview\n\nPath formatting should survive qmd style migration.\n\n> Root summaries should keep quoted handoff context.\n",
    )];

    let output = render_multi_get_csv_entries(
        &[MultiGetRenderEntry::Slice {
            target: ResolvedMultiGetTarget {
                slice_target: "qmd://sq-fixtures/root-overview.md".to_owned(),
                markdown_heading: "root-overview.md".to_owned(),
                files_entry: "root-overview.md".to_owned(),
                was_explicit: false,
            },
            slice: DocumentSlice {
                source: SourceRange {
                    path: "fixtures/corpus/root-overview.md".to_owned(),
                    start_line: 1,
                    end_line: 3,
                },
                snippet: "# Root Overview\n\nPath formatting should survive qmd style migration."
                    .to_owned(),
            },
        }],
        &documents,
    )
    .unwrap();

    assert!(output.contains(
        "# Root Overview\n\nPath formatting should survive qmd style migration.\n\n\n[... truncated 3 more lines]"
    ));
}

#[test]
fn multi_get_xml_entries_render_qmd_like_body_and_skip_shapes() {
    let documents = vec![
        TextDocument::new_with_collection_path(
            "fixtures/corpus/memory-notes.md",
            "memory-notes.md",
            "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
        ),
        TextDocument::new_with_collection_path(
            "fixtures/corpus/release-checklist.md",
            "release-checklist.md",
            "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
        ),
    ];

    let output = render_multi_get_xml_entries(
        &[
            MultiGetRenderEntry::Slice {
                target: ResolvedMultiGetTarget {
                    slice_target: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                    markdown_heading: "memory-notes.md".to_owned(),
                    files_entry: "memory-notes.md".to_owned(),
                    was_explicit: false,
                },
                slice: DocumentSlice {
                    source: SourceRange {
                        path: "fixtures/corpus/memory-notes.md".to_owned(),
                        start_line: 1,
                        end_line: 4,
                    },
                    snippet: "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.".to_owned(),
                },
            },
            MultiGetRenderEntry::Skipped {
                target: ResolvedMultiGetTarget {
                    slice_target: "qmd://sq-fixtures/release-checklist.md".to_owned(),
                    markdown_heading: "release-checklist.md".to_owned(),
                    files_entry: "release-checklist.md".to_owned(),
                    was_explicit: false,
                },
                reason: multi_get_skip_reason("release-checklist.md", 147, 130),
            },
        ],
        &documents,
    )
    .unwrap();

    assert_eq!(
        output,
        "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<documents>\n  <document>\n    <file>memory-notes.md</file>\n    <title>Memory Notes</title>\n    <body># Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n\n[... truncated 1 more lines]</body>\n  </document>\n  <document>\n    <file>release-checklist.md</file>\n    <title>release-checklist.md</title>\n    <skipped>true</skipped>\n    <reason>File too large (0KB &gt; 0KB). Use &apos;qmd get release-checklist.md&apos; to retrieve.</reason>\n  </document>\n</documents>"
    );
}

#[test]
fn multi_get_xml_entries_preserve_blank_line_before_truncation_marker_when_next_line_is_blank() {
    let documents = vec![TextDocument::new_with_collection_path(
        "fixtures/corpus/root-overview.md",
        "root-overview.md",
        "# Root Overview\n\nPath formatting should survive qmd style migration.\n\n> Root summaries should keep quoted handoff context.\n",
    )];

    let output = render_multi_get_xml_entries(
        &[MultiGetRenderEntry::Slice {
            target: ResolvedMultiGetTarget {
                slice_target: "qmd://sq-fixtures/root-overview.md".to_owned(),
                markdown_heading: "root-overview.md".to_owned(),
                files_entry: "root-overview.md".to_owned(),
                was_explicit: false,
            },
            slice: DocumentSlice {
                source: SourceRange {
                    path: "fixtures/corpus/root-overview.md".to_owned(),
                    start_line: 1,
                    end_line: 3,
                },
                snippet: "# Root Overview\n\nPath formatting should survive qmd style migration."
                    .to_owned(),
            },
        }],
        &documents,
    )
    .unwrap();

    assert!(output.contains(
        "# Root Overview\n\nPath formatting should survive qmd style migration.\n\n\n[... truncated 3 more lines]"
    ));
}

#[test]
fn status_output_defaults_to_human_summary() {
    let output = render_status_output(
            &StatusOutput {
                corpus_root: Path::new("fixtures/corpus").to_path_buf(),
                collection: Some("sq-fixtures".to_owned()),
                collection_root: Some(Path::new("fixtures/corpus").to_path_buf()),
                display_root: Some(Path::new(".").to_path_buf()),
                qmd_uri_prefix: Some("qmd://sq-fixtures/".to_owned()),
                document_count: 2,
                total_lines: 11,
                latest_modified_at: Some("2026-04-10T10:30:00Z".to_owned()),
                latest_modified_display: Some("2026-04-10 10:30 UTC".to_owned()),
                registry: StatusRegistry {
                    state: "partial snapshot coverage".to_owned(),
                    registered_collections: 1,
                    snapshot_backed_collections: 1,
                    metadata_only_collections: 0,
                    live_scan_only_collections: 0,
                    tracked_files: 1,
                    tracked_lines: 11,
                    tracked_size_bytes: 322,
                    health: StatusRegistryHealth {
                        current_snapshots: 0,
                        stale_snapshots: 0,
                        unchecked_snapshots: 0,
                        incomplete_snapshots: 0,
                        snapshot_only_collections: 1,
                        unchanged_files: 0,
                        modified_files: 0,
                        added_files: 0,
                        deleted_files: 0,
                    },
                },
                indexing_mode: "direct-scan registry-backed collection snapshots".to_owned(),
                index: StatusIndex {
                    state: "metadata snapshot only".to_owned(),
                    storage: "registry metadata in state/collections.json".to_owned(),
                    size_display: "2 files / 11 lines / 322 B tracked".to_owned(),
                },
                models: StatusModels {
                    embedding: "not configured".to_owned(),
                    reranking: "not configured".to_owned(),
                    generation: "n/a (retrieval-only engine)".to_owned(),
                },
                device: StatusDevice {
                    gpu: "not probed".to_owned(),
                    devices: vec!["host default".to_owned()],
                    vram: "n/a".to_owned(),
                    cpu: "host default".to_owned(),
                    notes: "current runnable slice is a direct lexical scan with no accelerator integration"
                        .to_owned(),
                },
                implemented_commands: vec![
                    "search",
                    "vsearch",
                    "get",
                    "multi-get",
                    "collection",
                    "ls",
                    "status",
                    "update",
                    "embed",
                    "cleanup",
                ],
                scaffold_commands: vec!["query"],
                registered_collections: vec![StatusCollection {
                    name: "sq-fixtures".to_owned(),
                    root: Path::new("fixtures/corpus").to_path_buf(),
                    display_root: Path::new(".").to_path_buf(),
                    glob: "*.md".to_owned(),
                    embedding: None,
                    qmd_uri_prefix: "qmd://sq-fixtures/".to_owned(),
                    document_count: 2,
                    total_lines: 11,
                    total_size_bytes: 322,
                    latest_modified_at: Some("2026-04-10T10:30:00Z".to_owned()),
                    latest_modified_display: Some("2026-04-10 10:30 UTC".to_owned()),
                    last_scanned_at: Some("2026-04-10T10:30:10Z".to_owned()),
                    last_scanned_display: Some("2026-04-10 10:30 UTC".to_owned()),
                    health: "snapshot ready".to_owned(),
                    index_state: "metadata snapshot only".to_owned(),
                    lifecycle_state: "last updated 2026-04-10 10:30 UTC".to_owned(),
                    update_command: "smart-query update sq-fixtures".to_owned(),
                    metadata_source: "registry snapshot".to_owned(),
                    freshness: None,
                    freshness_error: None,
                    files: vec![StatusCollectionFile {
                        path: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                        size_bytes: 124,
                        line_count: 4,
                        modified_at: "2026-04-10T10:29:00Z".to_owned(),
                        modified_display: "2026-04-10 10:29 UTC".to_owned(),
                        title: Some("Memory Notes".to_owned()),
                    }],
                }],
            },
            false,
        )
        .unwrap();

    assert!(output.contains("smart-query status"));
    assert!(output.contains("Indexing:  direct-scan registry-backed collection snapshots"));
    assert!(output.contains("Registry"));
    assert!(output.contains("State:     partial snapshot coverage"));
    assert!(
        output.contains(
            "Coverage:  1 registered, 1 snapshot-backed, 0 metadata-only, 0 live-scan-only"
        )
    );
    assert!(output.contains("State:     metadata snapshot only"));
    assert!(output.contains("sq-fixtures (qmd://sq-fixtures/)"));
    assert!(output.contains("Pattern:  *.md"));
    assert!(output.contains("Bytes:    322 B"));
    assert!(output.contains("Metadata: 1 file snapshot(s)"));
    assert!(output.contains("Health:   snapshot ready"));
    assert!(output.contains("Refresh:  smart-query update sq-fixtures"));
    assert!(output.contains("Source:   registry snapshot"));
    assert!(output.contains("Embedding:   not configured"));
    assert!(output.contains("GPU:      not probed"));
    assert!(output.contains("State:    last updated 2026-04-10 10:30 UTC"));
}

#[test]
fn status_output_supports_explicit_json() {
    let output = render_status_output(
            &StatusOutput {
                corpus_root: Path::new("fixtures/corpus").to_path_buf(),
                collection: Some("sq-fixtures".to_owned()),
                collection_root: Some(Path::new("fixtures/corpus").to_path_buf()),
                display_root: Some(Path::new(".").to_path_buf()),
                qmd_uri_prefix: Some("qmd://sq-fixtures/".to_owned()),
                document_count: 2,
                total_lines: 11,
                latest_modified_at: Some("2026-04-10T10:30:00Z".to_owned()),
                latest_modified_display: Some("2026-04-10 10:30 UTC".to_owned()),
                registry: StatusRegistry {
                    state: "partial snapshot coverage".to_owned(),
                    registered_collections: 1,
                    snapshot_backed_collections: 1,
                    metadata_only_collections: 0,
                    live_scan_only_collections: 0,
                    tracked_files: 1,
                    tracked_lines: 11,
                    tracked_size_bytes: 322,
                    health: StatusRegistryHealth {
                        current_snapshots: 0,
                        stale_snapshots: 0,
                        unchecked_snapshots: 0,
                        incomplete_snapshots: 0,
                        snapshot_only_collections: 1,
                        unchanged_files: 0,
                        modified_files: 0,
                        added_files: 0,
                        deleted_files: 0,
                    },
                },
                indexing_mode: "direct-scan registry-backed collection snapshots".to_owned(),
                index: StatusIndex {
                    state: "metadata snapshot only".to_owned(),
                    storage: "registry metadata in state/collections.json".to_owned(),
                    size_display: "2 files / 11 lines / 322 B tracked".to_owned(),
                },
                models: StatusModels {
                    embedding: "not configured".to_owned(),
                    reranking: "not configured".to_owned(),
                    generation: "n/a (retrieval-only engine)".to_owned(),
                },
                device: StatusDevice {
                    gpu: "not probed".to_owned(),
                    devices: vec!["host default".to_owned()],
                    vram: "n/a".to_owned(),
                    cpu: "host default".to_owned(),
                    notes: "current runnable slice is a direct lexical scan with no accelerator integration"
                        .to_owned(),
                },
                implemented_commands: vec![
                    "search",
                    "vsearch",
                    "get",
                    "multi-get",
                    "collection",
                    "ls",
                    "status",
                    "update",
                    "embed",
                    "cleanup",
                ],
                scaffold_commands: vec!["query"],
                registered_collections: vec![StatusCollection {
                    name: "sq-fixtures".to_owned(),
                    root: Path::new("fixtures/corpus").to_path_buf(),
                    display_root: Path::new(".").to_path_buf(),
                    glob: "*.md".to_owned(),
                    embedding: None,
                    qmd_uri_prefix: "qmd://sq-fixtures/".to_owned(),
                    document_count: 2,
                    total_lines: 11,
                    total_size_bytes: 322,
                    latest_modified_at: Some("2026-04-10T10:30:00Z".to_owned()),
                    latest_modified_display: Some("2026-04-10 10:30 UTC".to_owned()),
                    last_scanned_at: Some("2026-04-10T10:30:10Z".to_owned()),
                    last_scanned_display: Some("2026-04-10 10:30 UTC".to_owned()),
                    health: "snapshot ready".to_owned(),
                    index_state: "metadata snapshot only".to_owned(),
                    lifecycle_state: "last updated 2026-04-10 10:30 UTC".to_owned(),
                    update_command: "smart-query update sq-fixtures".to_owned(),
                    metadata_source: "registry snapshot".to_owned(),
                    freshness: None,
                    freshness_error: None,
                    files: vec![StatusCollectionFile {
                        path: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                        size_bytes: 124,
                        line_count: 4,
                        modified_at: "2026-04-10T10:29:00Z".to_owned(),
                        modified_display: "2026-04-10 10:29 UTC".to_owned(),
                        title: Some("Memory Notes".to_owned()),
                    }],
                }],
            },
            true,
        )
        .unwrap();

    assert!(output.contains("\"collection\": \"sq-fixtures\""));
    assert!(
        output.contains("\"indexing_mode\": \"direct-scan registry-backed collection snapshots\"")
    );
    assert!(output.contains("\"index\""));
    assert!(output.contains("\"models\""));
    assert!(output.contains("\"device\""));
    assert!(output.contains("\"registry\""));
    assert!(output.contains("\"state\": \"partial snapshot coverage\""));
    assert!(output.contains("\"registered_collections\""));
    assert!(output.contains("\"files\""));
    assert!(output.contains("\"glob\": \"*.md\""));
    assert!(output.contains("\"update_command\": \"smart-query update sq-fixtures\""));
    assert!(output.contains("\"metadata_source\": \"registry snapshot\""));
    assert!(output.contains("\"total_size_bytes\": 322"));
}

#[test]
fn status_output_can_surface_snapshot_freshness_summary() {
    let output = render_status_output(
            &StatusOutput {
                corpus_root: Path::new("fixtures/corpus").to_path_buf(),
                collection: Some("sq-fixtures".to_owned()),
                collection_root: Some(Path::new("fixtures/corpus").to_path_buf()),
                display_root: Some(Path::new(".").to_path_buf()),
                qmd_uri_prefix: Some("qmd://sq-fixtures/".to_owned()),
                document_count: 2,
                total_lines: 11,
                latest_modified_at: Some("2026-04-10T10:30:00Z".to_owned()),
                latest_modified_display: Some("2026-04-10 10:30 UTC".to_owned()),
                registry: StatusRegistry {
                    state: "drift detected".to_owned(),
                    registered_collections: 1,
                    snapshot_backed_collections: 1,
                    metadata_only_collections: 0,
                    live_scan_only_collections: 0,
                    tracked_files: 0,
                    tracked_lines: 11,
                    tracked_size_bytes: 322,
                    health: StatusRegistryHealth {
                        current_snapshots: 0,
                        stale_snapshots: 1,
                        unchecked_snapshots: 0,
                        incomplete_snapshots: 0,
                        snapshot_only_collections: 0,
                        unchanged_files: 0,
                        modified_files: 1,
                        added_files: 1,
                        deleted_files: 0,
                    },
                },
                indexing_mode: "direct-scan registry-backed collection snapshots".to_owned(),
                index: StatusIndex {
                    state: "metadata snapshot stale".to_owned(),
                    storage: "registry metadata in state/collections.json".to_owned(),
                    size_display: "2 files / 11 lines / 322 B tracked".to_owned(),
                },
                models: StatusModels {
                    embedding: "not configured".to_owned(),
                    reranking: "not configured".to_owned(),
                    generation: "n/a (retrieval-only engine)".to_owned(),
                },
                device: StatusDevice {
                    gpu: "not probed".to_owned(),
                    devices: vec!["host default".to_owned()],
                    vram: "n/a".to_owned(),
                    cpu: "host default".to_owned(),
                    notes: "current runnable slice is a direct lexical scan with no accelerator integration"
                        .to_owned(),
                },
                implemented_commands: vec![
                    "search",
                    "vsearch",
                    "get",
                    "multi-get",
                    "collection",
                    "ls",
                    "status",
                    "update",
                    "embed",
                    "cleanup",
                ],
                scaffold_commands: vec!["query"],
                registered_collections: vec![StatusCollection {
                    name: "sq-fixtures".to_owned(),
                    root: Path::new("fixtures/corpus").to_path_buf(),
                    display_root: Path::new(".").to_path_buf(),
                    glob: "*.md".to_owned(),
                    embedding: None,
                    qmd_uri_prefix: "qmd://sq-fixtures/".to_owned(),
                    document_count: 2,
                    total_lines: 11,
                    total_size_bytes: 322,
                    latest_modified_at: Some("2026-04-10T10:30:00Z".to_owned()),
                    latest_modified_display: Some("2026-04-10 10:30 UTC".to_owned()),
                    last_scanned_at: Some("2026-04-10T10:30:10Z".to_owned()),
                    last_scanned_display: Some("2026-04-10 10:30 UTC".to_owned()),
                    health: "snapshot drift detected (1 modified, 1 added)".to_owned(),
                    index_state: "metadata snapshot stale".to_owned(),
                    lifecycle_state: "last updated 2026-04-10 10:30 UTC (drift detected (1 modified, 1 added))".to_owned(),
                    update_command: "smart-query update sq-fixtures".to_owned(),
                    metadata_source: "registry snapshot + live freshness check".to_owned(),
                    freshness: Some(StatusCollectionFreshness {
                        state: "drift detected (1 modified, 1 added)".to_owned(),
                        unchanged_files: 0,
                        modified_files: 1,
                        added_files: 1,
                        deleted_files: 0,
                    }),
                    freshness_error: None,
                    files: vec![],
                }],
            },
            true,
        )
        .unwrap();

    assert!(output.contains("\"index_state\": \"metadata snapshot stale\""));
    assert!(output.contains("\"registry\""));
    assert!(output.contains("\"stale_snapshots\": 1"));
    assert!(output.contains("\"freshness\""));
    assert!(output.contains("\"modified_files\": 1"));
    assert!(output.contains("\"added_files\": 1"));
}

#[test]
fn status_output_can_surface_live_freshness_check_failures() {
    let output = render_status_output(
            &StatusOutput {
                corpus_root: Path::new("fixtures/corpus").to_path_buf(),
                collection: None,
                collection_root: None,
                display_root: None,
                qmd_uri_prefix: None,
                document_count: 2,
                total_lines: 11,
                latest_modified_at: Some("2026-04-10T10:30:00Z".to_owned()),
                latest_modified_display: Some("2026-04-10 10:30 UTC".to_owned()),
                registry: StatusRegistry {
                    state: "attention required".to_owned(),
                    registered_collections: 1,
                    snapshot_backed_collections: 1,
                    metadata_only_collections: 0,
                    live_scan_only_collections: 0,
                    tracked_files: 0,
                    tracked_lines: 4,
                    tracked_size_bytes: 124,
                    health: StatusRegistryHealth {
                        current_snapshots: 0,
                        stale_snapshots: 0,
                        unchecked_snapshots: 1,
                        incomplete_snapshots: 0,
                        snapshot_only_collections: 0,
                        unchanged_files: 0,
                        modified_files: 0,
                        added_files: 0,
                        deleted_files: 0,
                    },
                },
                indexing_mode: "direct-scan registry-backed collection snapshots".to_owned(),
                index: StatusIndex {
                    state: "direct scan only (no registry snapshot selected)".to_owned(),
                    storage: "ephemeral filesystem walk per command".to_owned(),
                    size_display: "not built".to_owned(),
                },
                models: StatusModels {
                    embedding: "not configured".to_owned(),
                    reranking: "not configured".to_owned(),
                    generation: "n/a (retrieval-only engine)".to_owned(),
                },
                device: StatusDevice {
                    gpu: "not probed".to_owned(),
                    devices: vec!["host default".to_owned()],
                    vram: "n/a".to_owned(),
                    cpu: "host default".to_owned(),
                    notes: "current runnable slice is a direct lexical scan with no accelerator integration"
                        .to_owned(),
                },
                implemented_commands: vec![
                    "search",
                    "vsearch",
                    "get",
                    "multi-get",
                    "collection",
                    "ls",
                    "status",
                    "update",
                    "embed",
                    "cleanup",
                ],
                scaffold_commands: vec!["query"],
                registered_collections: vec![StatusCollection {
                    name: "broken-fixtures".to_owned(),
                    root: Path::new("fixtures/missing").to_path_buf(),
                    display_root: Path::new(".").to_path_buf(),
                    glob: "*.md".to_owned(),
                    embedding: None,
                    qmd_uri_prefix: "qmd://broken-fixtures/".to_owned(),
                    document_count: 1,
                    total_lines: 4,
                    total_size_bytes: 124,
                    latest_modified_at: Some("2026-04-10T10:30:00Z".to_owned()),
                    latest_modified_display: Some("2026-04-10 10:30 UTC".to_owned()),
                    last_scanned_at: Some("2026-04-10T10:30:10Z".to_owned()),
                    last_scanned_display: Some("2026-04-10 10:30 UTC".to_owned()),
                    health: "snapshot live check failed (failed to read corpus path)".to_owned(),
                    index_state: "metadata snapshot unchecked".to_owned(),
                    lifecycle_state: "last updated 2026-04-10 10:30 UTC (live freshness check failed: failed to read corpus path)".to_owned(),
                    update_command: "smart-query update broken-fixtures".to_owned(),
                    metadata_source: "registry snapshot (live freshness check failed)".to_owned(),
                    freshness: None,
                    freshness_error: Some("failed to read corpus path".to_owned()),
                    files: vec![],
                }],
            },
            false,
        )
        .unwrap();

    assert!(output.contains("Registry"));
    assert!(output.contains("State:     attention required"));
    assert!(output.contains("Freshness: live check failed (failed to read corpus path)"));
    assert!(output.contains("Source:   registry snapshot (live freshness check failed)"));
}

#[test]
fn collection_freshness_status_and_status_collection_handle_missing_roots() {
    let repo = tempdir().unwrap();
    let record = CollectionRecord {
        name: "broken-fixtures".to_owned(),
        root: Path::new("fixtures/missing").to_path_buf(),
        display_root: Path::new(".").to_path_buf(),
        glob: "*.md".to_owned(),
        embedding: None,
        scan: Some(smart_query_core::CollectionScanSummary {
            document_count: 1,
            total_lines: 4,
            total_size_bytes: 124,
            latest_modified_unix_seconds: Some(1_775_796_600),
            last_scanned_unix_seconds: 1_775_796_610,
            files: vec![CollectionFileSummary {
                path: Path::new("memory-notes.md").to_path_buf(),
                size_bytes: 124,
                line_count: 4,
                modified_unix_seconds: 1_775_796_600,
                title: Some("Memory Notes".to_owned()),
            }],
        }),
    };

    let freshness = collection_freshness_status(repo.path(), &record);
    assert!(matches!(
        freshness,
        Some(CollectionFreshnessStatus::Error(ref error)) if error.contains("failed to read corpus path")
    ));

    let status_collection =
        build_status_collection(repo.path(), &record, freshness.as_ref()).unwrap();
    assert_eq!(status_collection.index_state, "metadata snapshot unchecked");
    assert!(
        status_collection
            .health
            .contains("snapshot live check failed")
    );
    assert_eq!(
        status_collection.metadata_source,
        "registry snapshot (live freshness check failed)"
    );
    assert!(status_collection.freshness.is_none());
    assert!(
        status_collection
            .freshness_error
            .as_deref()
            .unwrap_or_default()
            .contains("failed to read corpus path")
    );
}

#[test]
fn build_status_registry_aggregates_collection_health_counts() {
    let registry = build_status_registry(&[
        StatusCollection {
            name: "current-fixtures".to_owned(),
            root: Path::new("fixtures/corpus").to_path_buf(),
            display_root: Path::new(".").to_path_buf(),
            glob: "*.md".to_owned(),
            embedding: None,
            qmd_uri_prefix: "qmd://current-fixtures/".to_owned(),
            document_count: 2,
            total_lines: 11,
            total_size_bytes: 322,
            latest_modified_at: None,
            latest_modified_display: None,
            last_scanned_at: None,
            last_scanned_display: None,
            health: "snapshot ready".to_owned(),
            index_state: "metadata snapshot current".to_owned(),
            lifecycle_state: "last updated 2026-04-10 10:30 UTC".to_owned(),
            update_command: "smart-query update current-fixtures".to_owned(),
            metadata_source: "registry snapshot + live freshness check".to_owned(),
            freshness: Some(StatusCollectionFreshness {
                state: "snapshot matches live filesystem".to_owned(),
                unchanged_files: 2,
                modified_files: 0,
                added_files: 0,
                deleted_files: 0,
            }),
            freshness_error: None,
            files: vec![StatusCollectionFile {
                path: "qmd://current-fixtures/memory-notes.md".to_owned(),
                size_bytes: 124,
                line_count: 4,
                modified_at: "2026-04-10T10:29:00Z".to_owned(),
                modified_display: "2026-04-10 10:29 UTC".to_owned(),
                title: Some("Memory Notes".to_owned()),
            }],
        },
        StatusCollection {
            name: "stale-fixtures".to_owned(),
            root: Path::new("fixtures/corpus").to_path_buf(),
            display_root: Path::new(".").to_path_buf(),
            glob: "*.md".to_owned(),
            embedding: None,
            qmd_uri_prefix: "qmd://stale-fixtures/".to_owned(),
            document_count: 2,
            total_lines: 9,
            total_size_bytes: 280,
            latest_modified_at: None,
            latest_modified_display: None,
            last_scanned_at: None,
            last_scanned_display: None,
            health: "snapshot drift detected (1 modified, 2 added)".to_owned(),
            index_state: "metadata snapshot stale".to_owned(),
            lifecycle_state: "last updated 2026-04-10 10:30 UTC".to_owned(),
            update_command: "smart-query update stale-fixtures".to_owned(),
            metadata_source: "registry snapshot + live freshness check".to_owned(),
            freshness: Some(StatusCollectionFreshness {
                state: "drift detected (1 modified, 2 added)".to_owned(),
                unchanged_files: 1,
                modified_files: 1,
                added_files: 2,
                deleted_files: 0,
            }),
            freshness_error: None,
            files: vec![StatusCollectionFile {
                path: "qmd://stale-fixtures/release-checklist.md".to_owned(),
                size_bytes: 198,
                line_count: 5,
                modified_at: "2026-04-10T10:28:00Z".to_owned(),
                modified_display: "2026-04-10 10:28 UTC".to_owned(),
                title: Some("Release Checklist".to_owned()),
            }],
        },
        StatusCollection {
            name: "needs-update".to_owned(),
            root: Path::new("fixtures/corpus").to_path_buf(),
            display_root: Path::new(".").to_path_buf(),
            glob: "*.md".to_owned(),
            embedding: None,
            qmd_uri_prefix: "qmd://needs-update/".to_owned(),
            document_count: 0,
            total_lines: 0,
            total_size_bytes: 0,
            latest_modified_at: None,
            latest_modified_display: None,
            last_scanned_at: None,
            last_scanned_display: None,
            health: "update required".to_owned(),
            index_state: "not built".to_owned(),
            lifecycle_state: "registered (never updated)".to_owned(),
            update_command: "smart-query update needs-update".to_owned(),
            metadata_source: "registry metadata only".to_owned(),
            freshness: None,
            freshness_error: None,
            files: vec![],
        },
    ]);

    assert_eq!(registry.state, "drift detected");
    assert_eq!(registry.registered_collections, 3);
    assert_eq!(registry.snapshot_backed_collections, 2);
    assert_eq!(registry.metadata_only_collections, 1);
    assert_eq!(registry.health.current_snapshots, 1);
    assert_eq!(registry.health.stale_snapshots, 1);
    assert_eq!(registry.health.unchanged_files, 3);
    assert_eq!(registry.health.modified_files, 1);
    assert_eq!(registry.health.added_files, 2);
    assert_eq!(registry.health.deleted_files, 0);
    assert_eq!(registry.tracked_files, 2);
    assert_eq!(registry.tracked_lines, 20);
    assert_eq!(registry.tracked_size_bytes, 602);
}

#[test]
fn human_size_keeps_small_byte_units_unscaled() {
    assert_eq!(human_size(124), "124 B");
}
