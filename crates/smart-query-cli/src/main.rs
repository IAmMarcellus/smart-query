use std::{env, fs, path::Path, process::ExitCode, time::UNIX_EPOCH};

use clap::Parser;
use serde::Serialize;
use smart_query_core::{
    CollectionRegistry, EmbeddingSourceSnapshot, MVP_COMMANDS, SearchMode, SearchRequest,
    get_slice, lexical_search, load_collection_embedding_state, vector_search,
};

mod cli;
mod collection;
mod corpus;
mod embed;
mod formatting;
mod get;
mod ls;
mod multi_get;
mod search;
mod status;

use cli::{Cli, Commands, MultiGetArgs, MultiGetOutputFormat, SearchArgs, VsearchArgs};
use collection::{run_collection, run_update};
use corpus::{load_corpus, load_corpus_from, resolve_record_path};
use embed::run_embed;
use formatting::PathFormatter;
use get::run_get;
use ls::run_ls;
use multi_get::{
    MultiGetRenderEntry, collect_missing_multi_get_targets, collection_name_from_targets,
    expand_multi_get_targets, find_multi_get_document, multi_get_skip_reason,
    plan_multi_get_targets, render_multi_get_csv_entries, render_multi_get_files_entries,
    render_multi_get_json_entries, render_multi_get_markdown_entries, render_multi_get_xml_entries,
};
use search::{build_search_hit_output, render_search_output};
use status::run_status;

fn main() -> ExitCode {
    let cli = Cli::parse();

    match run(cli.command) {
        Ok(()) => ExitCode::SUCCESS,
        Err(message) => {
            eprintln!("{message}");
            ExitCode::from(2)
        }
    }
}

fn run(command: Commands) -> Result<(), String> {
    match command {
        Commands::Query(args) => run_query(args),
        Commands::Search(args) => run_search(args),
        Commands::Get(args) => run_get(args),
        Commands::MultiGet(args) => run_multi_get(args),
        Commands::Ls(args) => run_ls(args),
        Commands::Status(args) => run_status(args),
        Commands::Vsearch(args) => run_vsearch(args),
        Commands::Collection { command } => run_collection(command),
        Commands::Update(args) => run_update(args),
        Commands::Embed(args) => run_embed(args),
        Commands::Cleanup => unimplemented_command("cleanup"),
    }
}

fn run_query(args: SearchArgs) -> Result<(), String> {
    run_search_mode(args, SearchMode::Query)
}

fn run_search(args: SearchArgs) -> Result<(), String> {
    run_search_mode(args, SearchMode::Search)
}

fn run_vsearch(args: VsearchArgs) -> Result<(), String> {
    let cwd = env::current_dir().map_err(|error| error.to_string())?;
    let output = render_vsearch_from(&cwd, args)?;
    println!("{output}");
    Ok(())
}

fn run_search_mode(args: SearchArgs, mode: SearchMode) -> Result<(), String> {
    if let Some(min_score) = args.min_score {
        if !(0.0..=1.0).contains(&min_score) {
            return Err(format!(
                "--min-score must be between 0.0 and 1.0, got {min_score}"
            ));
        }
    }

    let loaded = load_corpus(&args.corpus, None)?;
    let path_formatter = PathFormatter::new(&loaded.documents, loaded.collection_name());
    let query = args.query.clone();
    let lexical_limit = if args.all || args.min_score.is_some() {
        loaded.documents.len()
    } else {
        args.resolved_limit()
    };
    let _candidate_limit = args.candidate_limit;
    let _no_rerank = args.no_rerank;
    let _explain = args.explain;
    let hits = lexical_search(
        &loaded.documents,
        &SearchRequest::new(mode, query.clone()).with_limit(lexical_limit),
    )
    .map_err(|error| error.to_string())?;
    let hits = hits
        .into_iter()
        .map(|hit| {
            build_search_hit_output(
                hit,
                &query,
                &loaded.documents,
                &path_formatter,
                args.full,
                args.line_numbers,
            )
        })
        .collect::<Result<Vec<_>, _>>()?;
    let hits = hits
        .into_iter()
        .filter(|hit| {
            args.min_score
                .is_none_or(|min_score| hit.score >= min_score)
        })
        .take(args.resolved_limit())
        .collect::<Vec<_>>();

    println!(
        "{}",
        render_search_output(&hits, args.output_format(), args.full)?
    );
    Ok(())
}

fn render_vsearch_from(cwd: &Path, args: VsearchArgs) -> Result<String, String> {
    if let Some(min_score) = args.min_score {
        if !(0.0..=1.0).contains(&min_score) {
            return Err(format!(
                "--min-score must be between 0.0 and 1.0, got {min_score}"
            ));
        }
    }

    let collection = args.collection.clone();

    let registry = CollectionRegistry::load(cwd).map_err(|error| error.to_string())?;
    let record = registry
        .show(&collection)
        .map_err(|error| error.to_string())?;
    let summary = record.embedding.ok_or_else(|| {
        format!(
            "collection `{collection}` has no current embedding state. Run `smart-query embed -c {collection}` first."
        )
    })?;

    let loaded = load_corpus_from(
        cwd,
        &crate::cli::CorpusArgs {
            corpus_root: "fixtures/corpus".into(),
            collection: Some(collection.clone()),
        },
        Some(collection.as_str()),
    )?;
    let live_snapshot = build_live_embedding_snapshot(cwd, &loaded.documents)?;
    let summary_snapshot = summary.source_snapshot.as_ref().ok_or_else(|| {
        format!(
            "collection `{collection}` has embedding freshness unknown. Run `smart-query embed -c {collection}` first."
        )
    })?;
    if !embedding_snapshot_matches(summary_snapshot, &live_snapshot) {
        return Err(format!(
            "collection `{collection}` embeddings are stale for the current corpus contents. Run `smart-query embed -c {collection}` first."
        ));
    }

    let state_path = resolve_record_path(cwd, &summary.state_path);
    let state = load_collection_embedding_state(&state_path)
        .map_err(|error| error.to_string())?
        .ok_or_else(|| {
            format!(
                "collection `{collection}` is missing persisted embedding state at `{}`. Run `smart-query embed -c {collection}` first.",
                summary.state_path.display()
            )
        })?;
    let state_snapshot = state.source_snapshot.as_ref().ok_or_else(|| {
        format!(
            "collection `{collection}` embedding state is missing freshness metadata. Run `smart-query embed -c {collection}` first."
        )
    })?;
    if !embedding_snapshot_matches(state_snapshot, &live_snapshot) {
        return Err(format!(
            "collection `{collection}` embeddings are stale for the current corpus contents. Run `smart-query embed -c {collection}` first."
        ));
    }

    let query = args.query.clone();
    let path_formatter = PathFormatter::new(&loaded.documents, loaded.collection_name());
    let search_limit = if args.all || args.min_score.is_some() {
        loaded.documents.len()
    } else {
        args.resolved_limit()
    };
    let _candidate_limit = args.candidate_limit;
    let _no_rerank = args.no_rerank;
    let _explain = args.explain;
    let hits = vector_search(
        &loaded.documents,
        &state,
        &SearchRequest::new(SearchMode::Vsearch, query.clone()).with_limit(search_limit),
    )
    .map_err(|error| error.to_string())?;
    let hits = hits
        .into_iter()
        .map(|hit| {
            build_search_hit_output(
                hit,
                &query,
                &loaded.documents,
                &path_formatter,
                args.full,
                args.line_numbers,
            )
        })
        .collect::<Result<Vec<_>, _>>()?;
    let hits = hits
        .into_iter()
        .filter(|hit| {
            args.min_score
                .is_none_or(|min_score| hit.score >= min_score)
        })
        .take(args.resolved_limit())
        .collect::<Vec<_>>();

    render_search_output(&hits, args.output_format(), args.full)
}

fn build_live_embedding_snapshot(
    cwd: &Path,
    documents: &[smart_query_core::TextDocument],
) -> Result<EmbeddingSourceSnapshot, String> {
    let total_lines = documents.iter().map(|document| document.line_count()).sum();
    let mut total_size_bytes = 0u64;
    let mut latest_modified_unix_seconds: Option<u64> = None;

    for document in documents {
        let path = resolve_record_path(cwd, document.path());
        let metadata = fs::metadata(&path)
            .map_err(|error| format!("failed to read file metadata for {:?}: {error}", path))?;
        total_size_bytes += metadata.len();
        let modified = metadata
            .modified()
            .map_err(|error| format!("failed to read modified time for {:?}: {error}", path))?
            .duration_since(UNIX_EPOCH)
            .map_err(|error| format!("failed to convert modified time for {:?}: {error}", path))?
            .as_secs();
        latest_modified_unix_seconds =
            Some(latest_modified_unix_seconds.map_or(modified, |current| current.max(modified)));
    }

    Ok(EmbeddingSourceSnapshot {
        document_count: documents.len(),
        total_lines,
        total_size_bytes,
        latest_modified_unix_seconds,
    })
}

fn embedding_snapshot_matches(
    expected: &EmbeddingSourceSnapshot,
    current: &EmbeddingSourceSnapshot,
) -> bool {
    expected.document_count == current.document_count
        && expected.total_lines == current.total_lines
        && expected.total_size_bytes == current.total_size_bytes
        && expected.latest_modified_unix_seconds == current.latest_modified_unix_seconds
}

fn run_multi_get(args: MultiGetArgs) -> Result<(), String> {
    let requested_targets = expand_multi_get_targets(&args.targets);
    let missing_targets = collect_missing_multi_get_targets(&requested_targets)?;

    if !missing_targets.is_empty() {
        for target in missing_targets {
            eprintln!("File not found: {target}");
        }
        return Ok(());
    }

    let loaded = load_corpus(
        &args.corpus,
        collection_name_from_targets(&requested_targets)?.as_deref(),
    )?;
    let plan = plan_multi_get_targets(
        &loaded.documents,
        &requested_targets,
        loaded.collection_name(),
    )?;
    let targets = plan.targets;
    let missing_explicit_targets = plan.missing_explicit_targets;

    if targets.is_empty() {
        if requested_targets.len() == 1 && !missing_explicit_targets.is_empty() {
            return Err(format!(
                "No files matched pattern: {}",
                requested_targets[0]
            ));
        }

        for target in missing_explicit_targets {
            eprintln!("File not found: {target}");
        }

        return Ok(());
    }

    let mut entries = Vec::with_capacity(targets.len());

    for target in targets {
        let document =
            find_multi_get_document(&loaded.documents, &target, loaded.collection_name())?;
        if document.text().len() > args.max_bytes {
            entries.push(MultiGetRenderEntry::Skipped {
                reason: multi_get_skip_reason(
                    &target.files_entry,
                    document.text().len(),
                    args.max_bytes,
                ),
                target,
            });
            continue;
        }

        let slice = get_slice(&loaded.documents, &target.slice_target, args.lines)
            .map_err(|error| error.to_string())?;
        entries.push(MultiGetRenderEntry::Slice { target, slice });
    }

    match args.output_format() {
        MultiGetOutputFormat::Markdown => {
            println!(
                "{}",
                render_multi_get_markdown_entries(&entries, &loaded.documents)?
            );
        }
        MultiGetOutputFormat::Files => {
            println!("{}", render_multi_get_files_entries(&entries));
        }
        MultiGetOutputFormat::Csv => {
            println!(
                "{}",
                render_multi_get_csv_entries(&entries, &loaded.documents)?
            );
        }
        MultiGetOutputFormat::Xml => {
            println!(
                "{}",
                render_multi_get_xml_entries(&entries, &loaded.documents)?
            );
        }
        MultiGetOutputFormat::Json => {
            println!(
                "{}",
                render_multi_get_json_entries(&entries, &loaded.documents)?
            );
        }
    }

    for target in missing_explicit_targets {
        eprintln!("File not found: {target}");
    }

    Ok(())
}

#[derive(Debug, Clone, PartialEq, Serialize)]
struct SearchHitOutput {
    docid: String,
    file: String,
    #[serde(skip_serializing)]
    display_location: String,
    title: Option<String>,
    snippet: String,
    body: String,
    full_snippet: String,
    #[serde(skip_serializing)]
    snippet_line_start: usize,
    #[serde(skip_serializing)]
    line_numbers: bool,
    source: smart_query_core::SourceRange,
    score: f32,
    score_percent: u8,
    raw_score: f32,
    hit_source: smart_query_core::HitSource,
    raw_snippet: String,
}

fn unimplemented_command(command_name: &str) -> Result<(), String> {
    Err(format!(
        "smart-query scaffold created, but `{command_name}` is not implemented yet. Frozen MVP surface: {}",
        MVP_COMMANDS.join(", ")
    ))
}

#[cfg(test)]
mod tests;
