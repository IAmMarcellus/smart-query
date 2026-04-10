use std::{
    collections::{BTreeMap, BTreeSet},
    env, fs,
    path::{Path, PathBuf},
    process::ExitCode,
    time::SystemTime,
};

use clap::{Args, Parser, Subcommand};
use glob::Pattern;
use serde::Serialize;
use sha2::{Digest, Sha256};
use smart_query_core::{
    CollectionFileSummary, CollectionRecord, CollectionRegistry, DocumentSlice, MVP_COMMANDS,
    RawHit, ResolvedCollection, SearchMode, SearchRequest, TextDocument, corpus_stats, get_slice,
    lexical_search, load_text_documents,
};
use time::macros::format_description;
use time::{OffsetDateTime, UtcOffset};

#[derive(Debug, Parser)]
#[command(
    name = "smart-query",
    version,
    about = "Compatibility-first retrieval engine scaffold for the smart-query project"
)]
struct Cli {
    #[command(subcommand)]
    command: Commands,
}

#[derive(Debug, Subcommand)]
enum Commands {
    Query(SearchArgs),
    Search(SearchArgs),
    Vsearch(SearchArgs),
    Get(GetArgs),
    MultiGet(MultiGetArgs),
    Collection {
        #[command(subcommand)]
        command: CollectionCommands,
    },
    Ls(LsArgs),
    Status(StatusArgs),
    Update(UpdateArgs),
    Embed,
    Cleanup,
}

#[derive(Debug, Args)]
struct CorpusArgs {
    #[arg(long, default_value = "fixtures/corpus")]
    corpus_root: PathBuf,
    #[arg(long)]
    collection: Option<String>,
}

#[derive(Debug, Args)]
struct SearchArgs {
    query: String,
    #[arg(short, long, default_value_t = 10)]
    limit: usize,
    #[arg(
        long,
        help = "Emit structured JSON search output instead of the default human-readable result blocks."
    )]
    json: bool,
    #[command(flatten)]
    corpus: CorpusArgs,
}

#[derive(Debug, Args)]
struct GetArgs {
    target: String,
    #[arg(short = 'l', long = "lines", default_value_t = 20)]
    lines: usize,
    #[arg(long)]
    json: bool,
    #[command(flatten)]
    corpus: CorpusArgs,
}

#[derive(Debug, Args)]
struct MultiGetArgs {
    targets: Vec<String>,
    #[arg(short = 'l', long = "lines", default_value_t = 20)]
    lines: usize,
    #[arg(long)]
    md: bool,
    #[command(flatten)]
    corpus: CorpusArgs,
}

#[derive(Debug, Args)]
struct LsArgs {
    #[arg(long)]
    json: bool,
    #[command(flatten)]
    corpus: CorpusArgs,
}

#[derive(Debug, Args)]
struct StatusArgs {
    #[arg(long)]
    json: bool,
    #[command(flatten)]
    corpus: CorpusArgs,
}

#[derive(Debug, Args)]
struct UpdateArgs {
    collection: Option<String>,
}

#[derive(Debug, Subcommand)]
enum CollectionCommands {
    Add { name: String, path: String },
    Remove { name: String },
    Rename { from: String, to: String },
    Show { name: String },
    List,
}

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
        Commands::Search(args) => run_search(args),
        Commands::Get(args) => run_get(args),
        Commands::MultiGet(args) => run_multi_get(args),
        Commands::Ls(args) => run_ls(args),
        Commands::Status(args) => run_status(args),
        Commands::Query(_) => unimplemented_command("query"),
        Commands::Vsearch(_) => unimplemented_command("vsearch"),
        Commands::Collection { command } => run_collection(command),
        Commands::Update(args) => run_update(args),
        Commands::Embed => unimplemented_command("embed"),
        Commands::Cleanup => unimplemented_command("cleanup"),
    }
}

fn run_search(args: SearchArgs) -> Result<(), String> {
    let loaded = load_corpus(&args.corpus, None)?;
    let path_formatter = PathFormatter::new(&loaded.documents, loaded.collection_name());
    let query = args.query.clone();
    let hits = lexical_search(
        &loaded.documents,
        &SearchRequest::new(SearchMode::Search, query.clone()).with_limit(args.limit),
    )
    .map_err(|error| error.to_string())?;
    let hits = hits
        .into_iter()
        .map(|hit| build_search_hit_output(hit, &query, &loaded.documents, &path_formatter))
        .collect::<Result<Vec<_>, _>>()?;

    println!("{}", render_search_output(&hits, args.json)?);
    Ok(())
}

fn render_search_output(hits: &[SearchHitOutput], json: bool) -> Result<String, String> {
    if json {
        serde_json::to_string_pretty(hits).map_err(|error| error.to_string())
    } else {
        Ok(hits
            .iter()
            .map(render_search_hit_human)
            .collect::<Vec<_>>()
            .join("\n\n"))
    }
}

fn render_search_hit_human(hit: &SearchHitOutput) -> String {
    let mut lines = vec![format!(
        "{}:{} {}",
        hit.file, hit.source.start_line, hit.docid
    )];

    if let Some(title) = hit.title.as_deref() {
        lines.push(format!("Title: {title}"));
    }

    lines.push(format!(
        "Score:  {}% ({:.2} raw)",
        hit.score_percent, hit.score
    ));
    lines.push(String::new());
    lines.push(hit.snippet.clone());

    lines.join("\n")
}

fn run_get(args: GetArgs) -> Result<(), String> {
    let loaded = load_corpus(
        &args.corpus,
        collection_name_from_target(&args.target).as_deref(),
    )?;
    let path_formatter = PathFormatter::new(&loaded.documents, loaded.collection_name());
    let slice = get_slice(&loaded.documents, &args.target, args.lines)
        .map_err(|error| error.to_string())?;
    let slice = path_formatter.rewrite_slice(slice);

    println!("{}", render_get_output(&slice, args.json)?);
    Ok(())
}

fn render_get_output(slice: &DocumentSlice, json: bool) -> Result<String, String> {
    if json {
        serde_json::to_string_pretty(slice).map_err(|error| error.to_string())
    } else {
        Ok(slice.snippet.clone())
    }
}

fn run_multi_get(args: MultiGetArgs) -> Result<(), String> {
    let requested_targets = expand_multi_get_targets(&args.targets);
    let loaded = load_corpus(
        &args.corpus,
        collection_name_from_targets(&requested_targets)?.as_deref(),
    )?;
    let targets = resolve_multi_get_targets(
        &loaded.documents,
        &requested_targets,
        loaded.collection_name(),
    )?;
    let path_formatter = PathFormatter::new(&loaded.documents, loaded.collection_name());
    let raw_slices = targets
        .iter()
        .map(|target| get_slice(&loaded.documents, target, args.lines))
        .collect::<smart_query_core::Result<Vec<_>>>()
        .map_err(|error| error.to_string())?;

    if args.md {
        println!(
            "{}",
            render_multi_get_markdown(&raw_slices, &loaded.documents, loaded.collection_name())?
        );
    } else {
        let slices = raw_slices
            .into_iter()
            .map(|slice| path_formatter.rewrite_slice(slice))
            .collect::<Vec<_>>();

        println!(
            "{}",
            serde_json::to_string_pretty(&slices).map_err(|error| error.to_string())?
        );
    }

    Ok(())
}

fn expand_multi_get_targets(targets: &[String]) -> Vec<String> {
    targets
        .iter()
        .flat_map(|target| target.split(','))
        .map(str::trim)
        .filter(|target| !target.is_empty())
        .map(str::to_owned)
        .collect()
}

fn resolve_multi_get_targets(
    documents: &[TextDocument],
    targets: &[String],
    collection_name: Option<&str>,
) -> Result<Vec<String>, String> {
    let mut resolved = Vec::new();

    for target in targets {
        let reference = ParsedTargetReference::parse(target)?;
        if !reference.is_glob() {
            resolved.push(target.clone());
            continue;
        }

        let pattern = Pattern::new(reference.match_path()).map_err(|error| {
            format!(
                "invalid multi-get glob pattern `{}`: {error}",
                reference.raw_path()
            )
        })?;

        let matches = documents
            .iter()
            .filter(|document| reference.matches_document(document, &pattern, collection_name))
            .map(|document| reference.render_document_target(document, collection_name))
            .collect::<Vec<_>>();

        if matches.is_empty() {
            return Err(format!(
                "multi-get pattern `{}` matched no documents",
                reference.raw_path()
            ));
        }

        resolved.extend(matches);
    }

    Ok(resolved)
}

fn render_multi_get_markdown(
    slices: &[DocumentSlice],
    documents: &[TextDocument],
    collection_name: Option<&str>,
) -> Result<String, String> {
    slices
        .iter()
        .map(|slice| {
            let document = documents
                .iter()
                .find(|document| document.path().display().to_string() == slice.source.path)
                .ok_or_else(|| {
                    format!(
                        "failed to find source document for multi-get slice `{}`",
                        slice.source.path
                    )
                })?;
            let heading = match collection_name {
                Some(_) => document.collection_path().display().to_string(),
                None => document.path().display().to_string(),
            };
            let title = extract_markdown_title(document.text())
                .unwrap_or_else(|| fallback_title_from_path(document.collection_path()));
            let truncated_lines = document.line_count().saturating_sub(slice.source.end_line);
            let truncation = if truncated_lines > 0 {
                format!(
                    "\n\n[... truncated {truncated_lines} more line{}]",
                    if truncated_lines == 1 { "" } else { "s" }
                )
            } else {
                String::new()
            };

            Ok(format!(
                "## {heading}\n\n**Title:** {title}\n\n```\n{}{truncation}\n```",
                slice.snippet
            ))
        })
        .collect::<Result<Vec<_>, _>>()
        .map(|sections| sections.join("\n\n"))
}

fn build_search_hit_output(
    mut hit: RawHit,
    query: &str,
    documents: &[TextDocument],
    path_formatter: &PathFormatter,
) -> Result<SearchHitOutput, String> {
    let document = documents
        .iter()
        .find(|document| document.path().display().to_string() == hit.source.path)
        .ok_or_else(|| {
            format!(
                "failed to find source document for search hit `{}`",
                hit.source.path
            )
        })?;
    let docid = format!("#{}", document_docid(document));
    let file = path_formatter.display_path(&hit.source.path);
    let title = extract_markdown_title(document.text())
        .or_else(|| Some(fallback_title_from_path(document.collection_path())));
    let raw_snippet = hit.snippet.clone();
    let snippet = render_search_snippet(document, hit.source.start_line);
    let score_percent = estimate_search_score_percent(query, documents, document);

    hit.source.path = file.clone();

    Ok(SearchHitOutput {
        docid,
        file,
        title,
        snippet,
        source: hit.source,
        score: hit.score,
        score_percent,
        hit_source: hit.hit_source,
        raw_snippet,
    })
}

fn estimate_search_score_percent(
    query: &str,
    documents: &[TextDocument],
    document: &TextDocument,
) -> u8 {
    let query_terms = normalized_display_terms(query);
    if query_terms.is_empty() {
        return 0;
    }

    let corpus_tokens = documents
        .iter()
        .map(|document| display_tokens(document.text()))
        .collect::<Vec<_>>();
    let document_tokens = display_tokens(document.text());
    let average_document_length = corpus_tokens.iter().map(Vec::len).sum::<usize>().max(1) as f32
        / corpus_tokens.len().max(1) as f32;

    let bm25_score = query_terms
        .iter()
        .map(|term| {
            bm25ish_term_score(
                term,
                &document_tokens,
                &corpus_tokens,
                average_document_length,
            )
        })
        .sum::<f32>();
    let normalized_score = normalize_display_score(bm25_score, query_terms.len());

    (normalized_score * 100.0).round().clamp(0.0, 100.0) as u8
}

fn normalized_display_terms(input: &str) -> Vec<String> {
    let mut seen = BTreeSet::new();

    display_tokens(input)
        .into_iter()
        .filter(|term| seen.insert(term.clone()))
        .collect()
}

fn display_tokens(input: &str) -> Vec<String> {
    input
        .split(|character: char| !character.is_alphanumeric())
        .filter(|term| !term.is_empty())
        .map(|term| term.to_lowercase())
        .collect()
}

fn bm25ish_term_score(
    term: &str,
    document_tokens: &[String],
    corpus_tokens: &[Vec<String>],
    average_document_length: f32,
) -> f32 {
    let term_frequency = document_tokens
        .iter()
        .map(|token| token.matches(term).count() as f32)
        .sum::<f32>();
    if term_frequency == 0.0 {
        return 0.0;
    }

    let document_frequency = corpus_tokens
        .iter()
        .filter(|tokens| tokens.iter().any(|token| token.contains(term)))
        .count() as f32;
    let corpus_size = corpus_tokens.len() as f32;
    let idf = (1.0 + (corpus_size - document_frequency + 0.5) / (document_frequency + 0.5)).ln();
    let document_length = document_tokens.len().max(1) as f32;
    const BM25_K1: f32 = 1.2;
    const BM25_B: f32 = 0.0;
    let denominator = term_frequency
        + BM25_K1 * (1.0 - BM25_B + BM25_B * (document_length / average_document_length.max(1.0)));

    idf * (term_frequency * (BM25_K1 + 1.0)) / denominator
}

fn normalize_display_score(bm25_score: f32, query_term_count: usize) -> f32 {
    if bm25_score <= 0.0 {
        return 0.0;
    }

    let transformed_score = bm25_score.powf(0.4);
    let baseline = 0.118 + (query_term_count.saturating_sub(1) as f32 * 0.009);

    (transformed_score / (transformed_score + baseline)).clamp(0.0, 1.0)
}

fn render_search_snippet(document: &TextDocument, best_line: usize) -> String {
    let lines = qmd_snippet_lines(document);
    if lines.is_empty() {
        return String::new();
    }

    let total_lines = lines.len();
    let best_line = best_line.clamp(1, total_lines);
    let snippet_start = best_line.saturating_sub(1).max(1);
    let snippet_end = (best_line + 2).min(total_lines);
    let body = lines[(snippet_start - 1)..snippet_end].join("\n");
    let line_count = snippet_end.saturating_sub(snippet_start).saturating_add(1);
    let before = snippet_start - 1;
    let after = total_lines.saturating_sub(snippet_end);

    format!("@@ -{snippet_start},{line_count} @@ ({before} before, {after} after)\n{body}")
}

fn qmd_snippet_lines(document: &TextDocument) -> Vec<&str> {
    document.text().split('\n').collect()
}

fn document_docid(document: &TextDocument) -> String {
    let mut hash = Sha256::new();
    hash.update(document.text().as_bytes());
    let digest = hash.finalize();
    let hex = format!("{digest:x}");
    hex[..6].to_owned()
}

fn extract_markdown_title(text: &str) -> Option<String> {
    text.lines()
        .map(str::trim)
        .find_map(|line| line.strip_prefix('#').map(str::trim))
        .filter(|title| !title.is_empty())
        .map(str::to_owned)
}

fn fallback_title_from_path(path: &Path) -> String {
    path.file_stem()
        .and_then(|stem| stem.to_str())
        .map(|stem| stem.replace(['-', '_'], " "))
        .map(|stem| {
            stem.split_whitespace()
                .map(|word| {
                    let mut chars = word.chars();
                    match chars.next() {
                        Some(first) => format!("{}{}", first.to_uppercase(), chars.as_str()),
                        None => String::new(),
                    }
                })
                .collect::<Vec<_>>()
                .join(" ")
        })
        .filter(|title| !title.is_empty())
        .unwrap_or_else(|| path.display().to_string())
}

fn run_ls(args: LsArgs) -> Result<(), String> {
    let loaded = load_corpus(&args.corpus, None)?;
    let path_formatter = PathFormatter::new(&loaded.documents, loaded.collection_name());
    let selected_collection_record = match loaded.collection_name() {
        Some(name) => Some(
            CollectionRegistry::load(&env::current_dir().map_err(|error| error.to_string())?)
                .map_err(|error| error.to_string())?
                .show(name)
                .map_err(|error| error.to_string())?,
        ),
        None => None,
    };
    let entries = build_ls_entries(
        &loaded,
        &path_formatter,
        selected_collection_record.as_ref(),
    )?;

    println!("{}", render_ls_output(&entries, args.json)?);
    Ok(())
}

fn build_ls_entries(
    loaded: &LoadedCorpus,
    path_formatter: &PathFormatter,
    selected_collection_record: Option<&CollectionRecord>,
) -> Result<Vec<LsEntry>, String> {
    if let Some(entries) = selected_collection_record
        .and_then(|record| ls_entries_from_scan(record, loaded.collection_name()))
    {
        return Ok(entries);
    }

    let mut entries = loaded
        .documents
        .iter()
        .map(|document| -> Result<LsEntry, String> {
            let file_path = loaded.corpus_root.join(document.collection_path());
            let metadata = fs::metadata(&file_path).map_err(|error| {
                format!("failed to read file metadata for {:?}: {error}", file_path)
            })?;
            let modified_at = metadata.modified().map_err(|error| {
                format!("failed to read modified time for {:?}: {error}", file_path)
            })?;

            Ok(LsEntry {
                path: path_formatter.display_document_path(document),
                size_bytes: metadata.len(),
                modified_at: format_timestamp_iso(modified_at)?,
                modified_display: format_timestamp_for_ls(modified_at)?,
            })
        })
        .collect::<Result<Vec<_>, _>>()?;

    entries.sort_by(|left, right| left.path.cmp(&right.path));
    Ok(entries)
}

fn ls_entries_from_scan(
    record: &CollectionRecord,
    collection_name: Option<&str>,
) -> Option<Vec<LsEntry>> {
    let collection_name = collection_name?;
    let scan = record.scan.as_ref()?;
    if scan.files.is_empty() {
        return None;
    }

    Some(
        scan.files
            .iter()
            .map(|file| LsEntry {
                path: format!("qmd://{collection_name}/{}", file.path.display()),
                size_bytes: file.size_bytes,
                modified_at: format_unix_seconds_iso(file.modified_unix_seconds)
                    .unwrap_or_else(|_| "unknown".to_owned()),
                modified_display: format_unix_seconds_for_ls(file.modified_unix_seconds)
                    .unwrap_or_else(|_| "unknown".to_owned()),
            })
            .collect(),
    )
}

fn render_ls_output(entries: &[LsEntry], json: bool) -> Result<String, String> {
    if json {
        serde_json::to_string_pretty(entries).map_err(|error| error.to_string())
    } else {
        Ok(entries
            .iter()
            .map(|entry| {
                format!(
                    "{}  {}  {}",
                    human_size(entry.size_bytes),
                    entry.modified_display,
                    entry.path
                )
            })
            .collect::<Vec<_>>()
            .join("\n"))
    }
}

fn human_size(size_bytes: u64) -> String {
    const UNITS: &[(&str, u64)] = &[("GB", 1_073_741_824), ("MB", 1_048_576), ("KB", 1024)];

    for (unit, divisor) in UNITS {
        if size_bytes >= *divisor {
            let value = size_bytes as f64 / *divisor as f64;
            return format!("{value:.1} {unit}");
        }
    }

    format!("{size_bytes} B")
}

fn format_timestamp_iso(timestamp: SystemTime) -> Result<String, String> {
    let timestamp = OffsetDateTime::from(timestamp).to_offset(UtcOffset::UTC);
    let format = format_description!(
        "[year]-[month repr:numerical padding:zero]-[day padding:zero]T[hour]:[minute]:[second]Z"
    );

    timestamp
        .format(&format)
        .map_err(|error| format!("failed to format timestamp: {error}"))
}

fn format_timestamp_for_ls(timestamp: SystemTime) -> Result<String, String> {
    let format = format_description!("[month repr:short] [day padding:space] [hour]:[minute]");
    let local_offset = UtcOffset::current_local_offset().unwrap_or(UtcOffset::UTC);
    let timestamp = OffsetDateTime::from(timestamp).to_offset(local_offset);

    timestamp
        .format(&format)
        .map_err(|error| format!("failed to format timestamp: {error}"))
}

fn format_timestamp_for_status(timestamp: SystemTime) -> Result<String, String> {
    let format = format_description!(
        "[year]-[month repr:numerical padding:zero]-[day padding:zero] [hour]:[minute] UTC"
    );
    let timestamp = OffsetDateTime::from(timestamp).to_offset(UtcOffset::UTC);

    timestamp
        .format(&format)
        .map_err(|error| format!("failed to format timestamp: {error}"))
}

fn system_time_from_unix_seconds(timestamp: u64) -> Result<SystemTime, String> {
    let timestamp = i64::try_from(timestamp)
        .map_err(|_| format!("timestamp `{timestamp}` is too large to format"))?;
    let timestamp = OffsetDateTime::from_unix_timestamp(timestamp)
        .map_err(|error| format!("failed to parse timestamp `{timestamp}`: {error}"))?;

    Ok(SystemTime::from(timestamp))
}

fn format_unix_seconds_iso(timestamp: u64) -> Result<String, String> {
    format_timestamp_iso(system_time_from_unix_seconds(timestamp)?)
}

fn format_unix_seconds_for_ls(timestamp: u64) -> Result<String, String> {
    format_timestamp_for_ls(system_time_from_unix_seconds(timestamp)?)
}

fn format_unix_seconds_for_status(timestamp: u64) -> Result<String, String> {
    format_timestamp_for_status(system_time_from_unix_seconds(timestamp)?)
}

fn run_status(args: StatusArgs) -> Result<(), String> {
    let cwd = env::current_dir().map_err(|error| error.to_string())?;
    let loaded = load_corpus_from(&cwd, &args.corpus, None)?;
    let stats = corpus_stats(&loaded.documents);
    let collection_name = loaded.collection_name().map(str::to_owned);
    let qmd_uri_prefix = collection_name
        .as_ref()
        .map(|collection| format!("qmd://{collection}/"));
    let collection_root = loaded
        .collection
        .as_ref()
        .map(|collection| collection.root.clone());
    let display_root = loaded
        .collection
        .as_ref()
        .map(|collection| collection.display_root.clone());
    let latest_modified = latest_modified_timestamp(&loaded)?;
    let registry = CollectionRegistry::load(&cwd).map_err(|error| error.to_string())?;
    let active_collection_record = collection_name
        .as_deref()
        .map(|name| registry.show(name).map_err(|error| error.to_string()))
        .transpose()?;
    let mut registered_collections = registry
        .list()
        .into_iter()
        .filter(|record| {
            collection_name
                .as_deref()
                .map(|name| record.name == name)
                .unwrap_or(true)
        })
        .map(|record| build_status_collection(&cwd, &record))
        .collect::<Result<Vec<_>, _>>()?;
    if let Some(record) = active_collection_record
        .as_ref()
        .filter(|record| record.scan.is_none())
    {
        registered_collections = vec![build_live_status_collection(
            record,
            &loaded,
            latest_modified,
        )?];
    }
    let index = if let Some(record) = active_collection_record.as_ref() {
        match record.scan.as_ref() {
            Some(scan) => StatusIndex {
                state: "scan snapshot available".to_owned(),
                storage: "registry metadata in state/collections.json".to_owned(),
                size_display: format!(
                    "{} files / {} lines / {} tracked",
                    scan.document_count,
                    scan.total_lines,
                    human_size(scan.total_size_bytes)
                ),
            },
            None => StatusIndex {
                state: "registered but never updated".to_owned(),
                storage: "registry metadata in state/collections.json".to_owned(),
                size_display: "metadata only (run `smart-query update`)".to_owned(),
            },
        }
    } else {
        StatusIndex {
            state: "direct scan only (no registry snapshot selected)".to_owned(),
            storage: "ephemeral filesystem walk per command".to_owned(),
            size_display: "not built".to_owned(),
        }
    };

    let status = StatusOutput {
        corpus_root: loaded.corpus_root,
        collection: collection_name,
        collection_root,
        display_root,
        qmd_uri_prefix,
        document_count: stats.document_count,
        total_lines: stats.total_lines,
        latest_modified_at: latest_modified.map(format_timestamp_iso).transpose()?,
        latest_modified_display: latest_modified
            .map(format_timestamp_for_status)
            .transpose()?,
        indexing_mode: "direct-scan registry-backed collection snapshots".to_owned(),
        index,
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
            notes:
                "current runnable slice is a direct lexical scan with no accelerator integration"
                    .to_owned(),
        },
        implemented_commands: vec![
            "search",
            "get",
            "multi-get",
            "collection",
            "ls",
            "status",
            "update",
        ],
        scaffold_commands: vec!["query", "vsearch", "embed", "cleanup"],
        registered_collections,
    };

    println!("{}", render_status_output(&status, args.json)?);
    Ok(())
}

fn latest_modified_timestamp(loaded: &LoadedCorpus) -> Result<Option<SystemTime>, String> {
    loaded
        .documents
        .iter()
        .map(|document| {
            let path = loaded.corpus_root.join(document.collection_path());
            fs::metadata(&path)
                .map_err(|error| format!("failed to read file metadata for {:?}: {error}", path))?
                .modified()
                .map_err(|error| format!("failed to read modified time for {:?}: {error}", path))
        })
        .collect::<Result<Vec<_>, _>>()
        .map(|timestamps| timestamps.into_iter().max())
}

fn build_status_collection(
    repo_root: &Path,
    record: &CollectionRecord,
) -> Result<StatusCollection, String> {
    let root = resolve_record_path(repo_root, &record.root);
    let display_root = resolve_record_path(repo_root, &record.display_root);
    let scan = record.scan.as_ref();
    let latest_modified_at = scan
        .and_then(|scan| scan.latest_modified_unix_seconds)
        .map(format_unix_seconds_iso)
        .transpose()?;
    let latest_modified_display = scan
        .and_then(|scan| scan.latest_modified_unix_seconds)
        .map(format_unix_seconds_for_status)
        .transpose()?;
    let last_scanned_at = scan
        .map(|scan| format_unix_seconds_iso(scan.last_scanned_unix_seconds))
        .transpose()?;
    let last_scanned_display = scan
        .map(|scan| format_unix_seconds_for_status(scan.last_scanned_unix_seconds))
        .transpose()?;
    let lifecycle_state = match scan {
        Some(scan) => format!(
            "last updated {}",
            format_unix_seconds_for_status(scan.last_scanned_unix_seconds)?
        ),
        None => "registered (never updated)".to_owned(),
    };
    let health = if scan.is_some() {
        "scan summary available".to_owned()
    } else {
        "update required".to_owned()
    };
    let index_state = if scan.is_some() {
        "metadata snapshot only".to_owned()
    } else {
        "not built".to_owned()
    };

    Ok(StatusCollection {
        name: record.name.clone(),
        root,
        display_root,
        qmd_uri_prefix: format!("qmd://{}/", record.name),
        document_count: scan.map(|scan| scan.document_count).unwrap_or(0),
        total_lines: scan.map(|scan| scan.total_lines).unwrap_or(0),
        total_size_bytes: scan.map(|scan| scan.total_size_bytes).unwrap_or(0),
        latest_modified_at,
        latest_modified_display,
        last_scanned_at,
        last_scanned_display,
        health,
        index_state,
        lifecycle_state,
        files: scan
            .map(|scan| build_status_collection_files(&scan.files, &record.name))
            .transpose()?
            .unwrap_or_default(),
    })
}

fn build_live_status_collection(
    record: &CollectionRecord,
    loaded: &LoadedCorpus,
    latest_modified: Option<SystemTime>,
) -> Result<StatusCollection, String> {
    let stats = corpus_stats(&loaded.documents);
    let live_file_summaries = build_live_collection_file_summaries(loaded)?;
    let scanned_at = SystemTime::now();

    Ok(StatusCollection {
        name: record.name.clone(),
        root: loaded.corpus_root.clone(),
        display_root: loaded
            .collection
            .as_ref()
            .map(|collection| collection.display_root.clone())
            .unwrap_or_else(|| PathBuf::from(".")),
        qmd_uri_prefix: format!("qmd://{}/", record.name),
        document_count: stats.document_count,
        total_lines: stats.total_lines,
        total_size_bytes: live_file_summaries.iter().map(|file| file.size_bytes).sum(),
        latest_modified_at: latest_modified.map(format_timestamp_iso).transpose()?,
        latest_modified_display: latest_modified
            .map(format_timestamp_for_status)
            .transpose()?,
        last_scanned_at: Some(format_timestamp_iso(scanned_at)?),
        last_scanned_display: Some(format_timestamp_for_status(scanned_at)?),
        health: "live scan available".to_owned(),
        index_state: "metadata snapshot not saved yet".to_owned(),
        lifecycle_state:
            "loaded from collection root for this run (run `smart-query update` to persist)"
                .to_owned(),
        files: build_status_collection_files(&live_file_summaries, &record.name)?,
    })
}

fn build_status_collection_files(
    files: &[CollectionFileSummary],
    collection_name: &str,
) -> Result<Vec<StatusCollectionFile>, String> {
    files
        .iter()
        .map(|file| {
            Ok(StatusCollectionFile {
                path: format!("qmd://{collection_name}/{}", file.path.display()),
                size_bytes: file.size_bytes,
                line_count: file.line_count,
                modified_at: format_unix_seconds_iso(file.modified_unix_seconds)?,
                modified_display: format_unix_seconds_for_status(file.modified_unix_seconds)?,
                title: file.title.clone(),
            })
        })
        .collect()
}

fn build_live_collection_file_summaries(
    loaded: &LoadedCorpus,
) -> Result<Vec<CollectionFileSummary>, String> {
    let mut files = loaded
        .documents
        .iter()
        .map(|document| {
            let path = loaded.corpus_root.join(document.collection_path());
            let metadata = fs::metadata(&path)
                .map_err(|error| format!("failed to read file metadata for {:?}: {error}", path))?;
            let modified = metadata
                .modified()
                .map_err(|error| format!("failed to read modified time for {:?}: {error}", path))?;

            Ok(CollectionFileSummary {
                path: document.collection_path().to_path_buf(),
                size_bytes: metadata.len(),
                line_count: document.line_count(),
                modified_unix_seconds: modified
                    .duration_since(std::time::UNIX_EPOCH)
                    .map_err(|error| {
                        format!("failed to convert modified time for {:?}: {error}", path)
                    })?
                    .as_secs(),
                title: extract_markdown_title(document.text()),
            })
        })
        .collect::<Result<Vec<_>, String>>()?;
    files.sort_by(|left, right| left.path.cmp(&right.path));
    Ok(files)
}

fn render_status_output(status: &StatusOutput, json: bool) -> Result<String, String> {
    if json {
        serde_json::to_string_pretty(status).map_err(|error| error.to_string())
    } else {
        let collection_section = if status.registered_collections.is_empty() {
            "Collections\n  None registered".to_owned()
        } else {
            let lines = status
                .registered_collections
                .iter()
                .flat_map(|collection| {
                    vec![
                        format!("  {} ({})", collection.name, collection.qmd_uri_prefix),
                        format!("    Root:     {}", collection.root.display()),
                        format!("    Display:  {}", collection.display_root.display()),
                        format!("    Files:    {}", collection.document_count),
                        format!("    Lines:    {}", collection.total_lines),
                        format!("    Bytes:    {}", human_size(collection.total_size_bytes)),
                        format!(
                            "    Updated:  {}",
                            collection
                                .latest_modified_display
                                .as_deref()
                                .unwrap_or("unknown")
                        ),
                        format!(
                            "    Scanned:  {}",
                            collection
                                .last_scanned_display
                                .as_deref()
                                .unwrap_or("unknown")
                        ),
                        format!("    Health:   {}", collection.health),
                        format!("    Index:    {}", collection.index_state),
                        format!("    State:    {}", collection.lifecycle_state),
                        format!("    Metadata: {} file snapshot(s)", collection.files.len()),
                    ]
                })
                .collect::<Vec<_>>()
                .join("\n");

            format!("Collections\n{lines}")
        };

        Ok([
            "smart-query status".to_owned(),
            String::new(),
            "Corpus".to_owned(),
            format!("  Root:      {}", status.corpus_root.display()),
            format!("  Indexing:  {}", status.indexing_mode),
            format!(
                "  Updated:   {}",
                status
                    .latest_modified_display
                    .as_deref()
                    .unwrap_or("unknown")
            ),
            String::new(),
            "Index".to_owned(),
            format!("  State:     {}", status.index.state),
            format!("  Storage:   {}", status.index.storage),
            format!("  Size:      {}", status.index.size_display),
            String::new(),
            "Documents".to_owned(),
            format!("  Total:     {} files loaded", status.document_count),
            format!("  Lines:     {} total lines", status.total_lines),
            String::new(),
            collection_section,
            String::new(),
            "Models".to_owned(),
            format!("  Embedding:   {}", status.models.embedding),
            format!("  Reranking:   {}", status.models.reranking),
            format!("  Generation:  {}", status.models.generation),
            String::new(),
            "Device".to_owned(),
            format!("  GPU:      {}", status.device.gpu),
            format!("  Devices:  {}", status.device.devices.join(", ")),
            format!("  VRAM:     {}", status.device.vram),
            format!("  CPU:      {}", status.device.cpu),
            format!("  Notes:    {}", status.device.notes),
            String::new(),
            "Commands".to_owned(),
            format!("  Implemented: {}", status.implemented_commands.join(", ")),
            format!("  Scaffold:    {}", status.scaffold_commands.join(", ")),
        ]
        .join("\n"))
    }
}

fn run_update(args: UpdateArgs) -> Result<(), String> {
    let cwd = env::current_dir().map_err(|error| error.to_string())?;
    let mut registry = CollectionRegistry::load(&cwd).map_err(|error| error.to_string())?;
    let records = match args.collection.as_deref() {
        Some(name) => vec![registry.refresh(name).map_err(|error| error.to_string())?],
        None => registry.refresh_all().map_err(|error| error.to_string())?,
    };
    registry.save().map_err(|error| error.to_string())?;

    let scope = match args.collection.as_deref() {
        Some(name) => format!("Updated collection `{name}`."),
        None => format!("Updated {} collection(s).", records.len()),
    };
    let details = records
        .iter()
        .map(|record| {
            let scan = record
                .scan
                .as_ref()
                .ok_or_else(|| format!("missing scan summary for collection `{}`", record.name))?;
            let updated = format_unix_seconds_for_status(scan.last_scanned_unix_seconds)?;
            Ok(format!(
                "- {} (qmd://{}/): {} files, {} lines, {}, scanned {}",
                record.name,
                record.name,
                scan.document_count,
                scan.total_lines,
                human_size(scan.total_size_bytes),
                updated
            ))
        })
        .collect::<Result<Vec<_>, String>>()?
        .join("\n");

    println!("{scope}\n{details}");
    Ok(())
}

fn run_collection(command: CollectionCommands) -> Result<(), String> {
    let cwd = env::current_dir().map_err(|error| error.to_string())?;
    let mut registry = CollectionRegistry::load(&cwd).map_err(|error| error.to_string())?;

    match command {
        CollectionCommands::Add { name, path } => {
            let record = registry
                .add(name, PathBuf::from(path), PathBuf::from("."))
                .map_err(|error| error.to_string())?;
            registry.save().map_err(|error| error.to_string())?;
            print_collection_record(&cwd, &record)?;
        }
        CollectionCommands::Remove { name } => {
            let record = registry.remove(&name).map_err(|error| error.to_string())?;
            registry.save().map_err(|error| error.to_string())?;
            print_collection_record(&cwd, &record)?;
        }
        CollectionCommands::Rename { from, to } => {
            let record = registry
                .rename(&from, to)
                .map_err(|error| error.to_string())?;
            registry.save().map_err(|error| error.to_string())?;
            print_collection_record(&cwd, &record)?;
        }
        CollectionCommands::Show { name } => {
            let record = registry.show(&name).map_err(|error| error.to_string())?;
            print_collection_record(&cwd, &record)?;
        }
        CollectionCommands::List => {
            let payload = registry
                .list()
                .iter()
                .map(|record| collection_record_json(&cwd, record))
                .collect::<Vec<_>>();
            println!(
                "{}",
                serde_json::to_string_pretty(&payload).map_err(|error| error.to_string())?
            );
        }
    }

    Ok(())
}

fn print_collection_record(repo_root: &Path, record: &CollectionRecord) -> Result<(), String> {
    println!(
        "{}",
        serde_json::to_string_pretty(&collection_record_json(repo_root, record))
            .map_err(|error| error.to_string())?
    );

    Ok(())
}

fn collection_record_json(repo_root: &Path, record: &CollectionRecord) -> serde_json::Value {
    let resolved_root = resolve_record_path(repo_root, &record.root);
    let resolved_display_root = resolve_record_path(repo_root, &record.display_root);

    serde_json::json!({
        "name": record.name,
        "root": record.root,
        "display_root": record.display_root,
        "scan": record.scan,
        "resolved_root": resolved_root,
        "resolved_display_root": resolved_display_root,
        "qmd_uri_prefix": format!("qmd://{}/", record.name),
    })
}

fn resolve_record_path(repo_root: &Path, path: &Path) -> PathBuf {
    if path.is_absolute() {
        path.to_path_buf()
    } else {
        repo_root.join(path)
    }
}

fn load_corpus(
    args: &CorpusArgs,
    inferred_collection: Option<&str>,
) -> Result<LoadedCorpus, String> {
    let cwd = env::current_dir().map_err(|error| error.to_string())?;
    load_corpus_from(&cwd, args, inferred_collection)
}

fn load_corpus_from(
    cwd: &Path,
    args: &CorpusArgs,
    inferred_collection: Option<&str>,
) -> Result<LoadedCorpus, String> {
    let collection_name = select_collection_name(args.collection.as_deref(), inferred_collection)?;

    let (corpus_root, display_root, collection) = match collection_name.as_deref() {
        Some(name) => {
            let resolved = CollectionRegistry::load(cwd)
                .map_err(|error| error.to_string())?
                .resolve(name)
                .map_err(|error| error.to_string())?;
            (
                resolved.root.clone(),
                resolved.display_root.clone(),
                Some(resolved),
            )
        }
        None => (cwd.join(&args.corpus_root), cwd.to_path_buf(), None),
    };

    let documents =
        load_text_documents(&corpus_root, &display_root).map_err(|error| error.to_string())?;

    Ok(LoadedCorpus {
        documents,
        corpus_root,
        collection,
    })
}

fn select_collection_name(
    explicit: Option<&str>,
    inferred: Option<&str>,
) -> Result<Option<String>, String> {
    match (explicit, inferred) {
        (Some(explicit), Some(inferred)) if explicit != inferred => Err(format!(
            "target collection `{inferred}` does not match --collection `{explicit}`"
        )),
        (Some(explicit), _) => Ok(Some(explicit.to_owned())),
        (None, Some(inferred)) => Ok(Some(inferred.to_owned())),
        (None, None) => Ok(None),
    }
}

fn collection_name_from_targets(targets: &[String]) -> Result<Option<String>, String> {
    let collections = targets
        .iter()
        .filter_map(|target| collection_name_from_target(target))
        .collect::<BTreeSet<_>>();

    if collections.len() > 1 {
        return Err(format!(
            "smart-query currently supports one collection per command, but received {}",
            collections.into_iter().collect::<Vec<_>>().join(", ")
        ));
    }

    Ok(collections.into_iter().next())
}

fn collection_name_from_target(target: &str) -> Option<String> {
    target
        .strip_prefix("qmd://")
        .and_then(|rest| rest.split_once('/'))
        .map(|(collection, _)| collection.to_owned())
}

#[derive(Debug)]
struct ParsedTargetReference {
    raw_path: String,
    match_path: String,
    start_line: Option<usize>,
    qmd_collection: Option<String>,
}

impl ParsedTargetReference {
    fn parse(target: &str) -> Result<Self, String> {
        let (raw_path, start_line) = match target.rsplit_once(':') {
            Some((path, line_text))
                if !path.is_empty() && line_text.chars().all(|ch| ch.is_ascii_digit()) =>
            {
                let start_line = line_text.parse::<usize>().map_err(|error| {
                    format!("invalid multi-get line reference `{target}`: {error}")
                })?;
                (path.to_owned(), Some(start_line))
            }
            _ => (target.to_owned(), None),
        };

        let (qmd_collection, match_path) = match raw_path.strip_prefix("qmd://") {
            Some(rest) => match rest.split_once('/') {
                Some((collection, path)) => (Some(collection.to_owned()), path.to_owned()),
                None => {
                    return Err(format!(
                        "invalid qmd target `{raw_path}`; expected qmd://<collection>/<path>"
                    ));
                }
            },
            None => (None, raw_path.clone()),
        };

        Ok(Self {
            raw_path,
            match_path,
            start_line,
            qmd_collection,
        })
    }

    fn raw_path(&self) -> &str {
        &self.raw_path
    }

    fn match_path(&self) -> &str {
        &self.match_path
    }

    fn is_glob(&self) -> bool {
        self.match_path.contains('*')
            || self.match_path.contains('?')
            || self.match_path.contains('[')
    }

    fn matches_document(
        &self,
        document: &TextDocument,
        pattern: &Pattern,
        collection_name: Option<&str>,
    ) -> bool {
        if self.qmd_collection.is_some() || collection_name.is_some() {
            pattern.matches_path(document.collection_path())
        } else {
            pattern.matches_path(document.path())
                || pattern.matches_path(document.collection_path())
        }
    }

    fn render_document_target(
        &self,
        document: &TextDocument,
        collection_name: Option<&str>,
    ) -> String {
        let base = match self.qmd_collection.as_deref().or(collection_name) {
            Some(collection) if self.qmd_collection.is_some() => {
                format!(
                    "qmd://{collection}/{}",
                    document.collection_path().display()
                )
            }
            Some(_) => document.collection_path().display().to_string(),
            None => document.path().display().to_string(),
        };

        match self.start_line {
            Some(start_line) => format!("{base}:{start_line}"),
            None => base,
        }
    }
}

struct LoadedCorpus {
    documents: Vec<smart_query_core::TextDocument>,
    corpus_root: PathBuf,
    collection: Option<ResolvedCollection>,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
struct SearchHitOutput {
    docid: String,
    file: String,
    title: Option<String>,
    snippet: String,
    source: smart_query_core::SourceRange,
    score: f32,
    score_percent: u8,
    hit_source: smart_query_core::HitSource,
    raw_snippet: String,
}

impl LoadedCorpus {
    fn collection_name(&self) -> Option<&str> {
        self.collection
            .as_ref()
            .map(|collection| collection.name.as_str())
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
struct LsEntry {
    path: String,
    size_bytes: u64,
    modified_at: String,
    modified_display: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
struct StatusCollection {
    name: String,
    root: PathBuf,
    display_root: PathBuf,
    qmd_uri_prefix: String,
    document_count: usize,
    total_lines: usize,
    total_size_bytes: u64,
    latest_modified_at: Option<String>,
    latest_modified_display: Option<String>,
    last_scanned_at: Option<String>,
    last_scanned_display: Option<String>,
    health: String,
    index_state: String,
    lifecycle_state: String,
    files: Vec<StatusCollectionFile>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
struct StatusCollectionFile {
    path: String,
    size_bytes: u64,
    line_count: usize,
    modified_at: String,
    modified_display: String,
    title: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
struct StatusIndex {
    state: String,
    storage: String,
    size_display: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
struct StatusModels {
    embedding: String,
    reranking: String,
    generation: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
struct StatusDevice {
    gpu: String,
    devices: Vec<String>,
    vram: String,
    cpu: String,
    notes: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
struct StatusOutput {
    corpus_root: PathBuf,
    collection: Option<String>,
    collection_root: Option<PathBuf>,
    display_root: Option<PathBuf>,
    qmd_uri_prefix: Option<String>,
    document_count: usize,
    total_lines: usize,
    latest_modified_at: Option<String>,
    latest_modified_display: Option<String>,
    indexing_mode: String,
    index: StatusIndex,
    models: StatusModels,
    device: StatusDevice,
    implemented_commands: Vec<&'static str>,
    scaffold_commands: Vec<&'static str>,
    registered_collections: Vec<StatusCollection>,
}

struct PathFormatter {
    collection_name: Option<String>,
    collection_paths_by_repo: BTreeMap<String, String>,
}

impl PathFormatter {
    fn new(documents: &[TextDocument], collection_name: Option<&str>) -> Self {
        let collection_paths_by_repo = documents
            .iter()
            .filter_map(|document| {
                Some((
                    document.path().to_str()?.to_owned(),
                    document.collection_path().to_str()?.to_owned(),
                ))
            })
            .collect();

        Self {
            collection_name: collection_name.map(str::to_owned),
            collection_paths_by_repo,
        }
    }

    fn display_document_path(&self, document: &TextDocument) -> String {
        match (
            self.collection_name.as_deref(),
            document.collection_path().to_str(),
            document.path().to_str(),
        ) {
            (Some(collection), Some(collection_path), _) => {
                format!("qmd://{collection}/{collection_path}")
            }
            (None, _, Some(path)) => path.to_owned(),
            _ => document.path().display().to_string(),
        }
    }

    fn display_path(&self, repo_path: &str) -> String {
        match (
            self.collection_name.as_deref(),
            self.collection_paths_by_repo.get(repo_path),
        ) {
            (Some(collection), Some(collection_path)) => {
                format!("qmd://{collection}/{collection_path}")
            }
            _ => repo_path.to_owned(),
        }
    }

    fn rewrite_slice(
        &self,
        mut slice: smart_query_core::DocumentSlice,
    ) -> smart_query_core::DocumentSlice {
        slice.source.path = self.display_path(&slice.source.path);
        slice
    }
}

fn unimplemented_command(command_name: &str) -> Result<(), String> {
    Err(format!(
        "smart-query scaffold created, but `{command_name}` is not implemented yet. Frozen MVP surface: {}",
        MVP_COMMANDS.join(", ")
    ))
}

#[cfg(test)]
mod tests {
    use std::{fs, path::Path};

    use tempfile::tempdir;

    use smart_query_core::{
        CollectionFileSummary, CollectionRecord, DocumentSlice, HitSource, RawHit, SourceRange,
        TextDocument,
    };

    use super::{
        CorpusArgs, LsEntry, ParsedTargetReference, PathFormatter, SearchHitOutput,
        StatusCollection, StatusCollectionFile, StatusDevice, StatusIndex, StatusModels,
        StatusOutput, build_search_hit_output, collection_name_from_target,
        collection_name_from_targets, estimate_search_score_percent, expand_multi_get_targets,
        human_size, load_corpus_from, ls_entries_from_scan, render_get_output, render_ls_output,
        render_multi_get_markdown, render_search_output, render_status_output,
        resolve_multi_get_targets,
    };

    #[test]
    fn multi_get_accepts_repeated_and_comma_separated_targets() {
        let targets = vec![
            "fixtures/corpus/memory-notes.md, fixtures/corpus/release-checklist.md".to_owned(),
            "fixtures/corpus/memory-notes.md:3".to_owned(),
        ];

        assert_eq!(
            expand_multi_get_targets(&targets),
            vec![
                "fixtures/corpus/memory-notes.md".to_owned(),
                "fixtures/corpus/release-checklist.md".to_owned(),
                "fixtures/corpus/memory-notes.md:3".to_owned(),
            ]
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
    fn multi_get_expands_glob_targets_for_registered_collections() {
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
            &["qmd://sq-fixtures/*.md:2".to_owned()],
            Some("sq-fixtures"),
        )
        .unwrap();

        assert_eq!(
            targets,
            vec![
                "qmd://sq-fixtures/memory-notes.md:2".to_owned(),
                "qmd://sq-fixtures/release-checklist.md:2".to_owned(),
            ]
        );
    }

    #[test]
    fn parsed_target_reference_rejects_invalid_qmd_globs() {
        let error = ParsedTargetReference::parse("qmd://sq-fixtures").unwrap_err();
        assert!(error.contains("expected qmd://<collection>/<path>"));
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
                snippet: "Cell wants trustworthy retrieval over vague synthesis.".to_owned(),
                hit_source: HitSource::Lexical,
            },
            "trust",
            &documents,
            &formatter,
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
        assert_eq!(output.source.path, "qmd://sq-fixtures/memory-notes.md");
        assert_eq!(output.source.start_line, 3);
        assert_eq!(output.source.end_line, 3);
        assert_eq!(output.score_percent, 88);
    }

    #[test]
    fn score_percent_heuristic_tracks_current_fixture_queries() {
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
            estimate_search_score_percent("trust", &documents, &documents[0]),
            88
        );
        assert_eq!(
            estimate_search_score_percent("line mapping", &documents, &documents[0]),
            84
        );
        assert_eq!(
            estimate_search_score_percent("line mapping", &documents, &documents[1]),
            84
        );
        assert_eq!(
            estimate_search_score_percent("trustworthy retrieval", &documents, &documents[0]),
            90
        );
    }

    #[test]
    fn search_output_defaults_to_human_result_blocks() {
        let output = render_search_output(
            &[SearchHitOutput {
                docid: "#b77865".to_owned(),
                file: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                title: Some("Memory Notes".to_owned()),
                snippet: "@@ -3,3 @@ (2 before, 0 after)\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n".to_owned(),
                source: SourceRange {
                    path: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                    start_line: 4,
                    end_line: 4,
                },
                score: 220.0,
                score_percent: 84,
                hit_source: HitSource::Lexical,
                raw_snippet: "Path and line mapping matter more than glossy demos.".to_owned(),
            }],
            false,
        )
        .unwrap();

        assert!(output.contains("qmd://sq-fixtures/memory-notes.md:4 #b77865"));
        assert!(output.contains("Title: Memory Notes"));
        assert!(output.contains("Score:  84% (220.00 raw)"));
        assert!(output.contains("@@ -3,3 @@ (2 before, 0 after)"));
    }

    #[test]
    fn search_output_supports_explicit_json() {
        let output = render_search_output(
            &[SearchHitOutput {
                docid: "#b77865".to_owned(),
                file: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                title: Some("Memory Notes".to_owned()),
                snippet: "@@ -3,3 @@ (2 before, 0 after)\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n".to_owned(),
                source: SourceRange {
                    path: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                    start_line: 4,
                    end_line: 4,
                },
                score: 220.0,
                score_percent: 84,
                hit_source: HitSource::Lexical,
                raw_snippet: "Path and line mapping matter more than glossy demos.".to_owned(),
            }],
            true,
        )
        .unwrap();

        assert!(output.contains("\"docid\": \"#b77865\""));
        assert!(output.contains("\"file\": \"qmd://sq-fixtures/memory-notes.md\""));
        assert!(output.contains("\"score\": 220.0"));
        assert!(output.contains("\"score_percent\": 84"));
    }

    #[test]
    fn ls_output_defaults_to_plain_text_rows() {
        let output = render_ls_output(
            &[LsEntry {
                path: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                size_bytes: 124,
                modified_at: "2026-04-10T04:48:00Z".to_owned(),
                modified_display: "Apr 10 04:48".to_owned(),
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
            }],
            true,
        )
        .unwrap();

        assert!(output.contains("\"path\": \"qmd://sq-fixtures/memory-notes.md\""));
        assert!(output.contains("\"size_bytes\": 124"));
        assert!(output.contains("\"modified_at\": \"2026-04-10T04:48:00Z\""));
    }

    #[test]
    fn ls_can_use_registry_scan_file_metadata() {
        let entries = ls_entries_from_scan(
            &CollectionRecord {
                name: "sq-fixtures".to_owned(),
                root: Path::new("fixtures/corpus").to_path_buf(),
                display_root: Path::new(".").to_path_buf(),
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
        )
        .unwrap();

        assert_eq!(entries.len(), 1);
        assert_eq!(entries[0].path, "qmd://sq-fixtures/memory-notes.md");
        assert_eq!(entries[0].size_bytes, 124);
        assert_eq!(entries[0].modified_at, "2026-04-10T04:48:00Z");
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
            &documents,
            Some("sq-fixtures"),
        )
        .unwrap();

        assert!(output.contains("## memory-notes.md"));
        assert!(output.contains("**Title:** Memory Notes"));
        assert!(output.contains("[... truncated 1 more line]"));
        assert!(output.contains("## release-checklist.md"));
        assert!(output.contains("[... truncated 2 more lines]"));
        assert!(!output.contains("qmd://sq-fixtures/"));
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
                indexing_mode: "direct-scan registry-backed collection snapshots".to_owned(),
                index: StatusIndex {
                    state: "scan snapshot available".to_owned(),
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
                    "get",
                    "multi-get",
                    "collection",
                    "ls",
                    "status",
                    "update",
                ],
                scaffold_commands: vec!["query", "vsearch", "embed", "cleanup"],
                registered_collections: vec![StatusCollection {
                    name: "sq-fixtures".to_owned(),
                    root: Path::new("fixtures/corpus").to_path_buf(),
                    display_root: Path::new(".").to_path_buf(),
                    qmd_uri_prefix: "qmd://sq-fixtures/".to_owned(),
                    document_count: 2,
                    total_lines: 11,
                    total_size_bytes: 322,
                    latest_modified_at: Some("2026-04-10T10:30:00Z".to_owned()),
                    latest_modified_display: Some("2026-04-10 10:30 UTC".to_owned()),
                    last_scanned_at: Some("2026-04-10T10:30:10Z".to_owned()),
                    last_scanned_display: Some("2026-04-10 10:30 UTC".to_owned()),
                    health: "scan summary available".to_owned(),
                    index_state: "metadata snapshot only".to_owned(),
                    lifecycle_state: "last updated 2026-04-10 10:30 UTC".to_owned(),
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
        assert!(output.contains("State:     scan snapshot available"));
        assert!(output.contains("sq-fixtures (qmd://sq-fixtures/)"));
        assert!(output.contains("Bytes:    322 B"));
        assert!(output.contains("Metadata: 1 file snapshot(s)"));
        assert!(output.contains("Health:   scan summary available"));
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
                indexing_mode: "direct-scan registry-backed collection snapshots".to_owned(),
                index: StatusIndex {
                    state: "scan snapshot available".to_owned(),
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
                    "get",
                    "multi-get",
                    "collection",
                    "ls",
                    "status",
                    "update",
                ],
                scaffold_commands: vec!["query", "vsearch", "embed", "cleanup"],
                registered_collections: vec![StatusCollection {
                    name: "sq-fixtures".to_owned(),
                    root: Path::new("fixtures/corpus").to_path_buf(),
                    display_root: Path::new(".").to_path_buf(),
                    qmd_uri_prefix: "qmd://sq-fixtures/".to_owned(),
                    document_count: 2,
                    total_lines: 11,
                    total_size_bytes: 322,
                    latest_modified_at: Some("2026-04-10T10:30:00Z".to_owned()),
                    latest_modified_display: Some("2026-04-10 10:30 UTC".to_owned()),
                    last_scanned_at: Some("2026-04-10T10:30:10Z".to_owned()),
                    last_scanned_display: Some("2026-04-10 10:30 UTC".to_owned()),
                    health: "scan summary available".to_owned(),
                    index_state: "metadata snapshot only".to_owned(),
                    lifecycle_state: "last updated 2026-04-10 10:30 UTC".to_owned(),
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
            output.contains(
                "\"indexing_mode\": \"direct-scan registry-backed collection snapshots\""
            )
        );
        assert!(output.contains("\"index\""));
        assert!(output.contains("\"models\""));
        assert!(output.contains("\"device\""));
        assert!(output.contains("\"registered_collections\""));
        assert!(output.contains("\"files\""));
        assert!(output.contains("\"total_size_bytes\": 322"));
    }

    #[test]
    fn human_size_keeps_small_byte_units_unscaled() {
        assert_eq!(human_size(124), "124 B");
    }
}
