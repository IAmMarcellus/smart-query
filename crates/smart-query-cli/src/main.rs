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
use smart_query_core::{
    CollectionRecord, CollectionRegistry, DocumentSlice, MVP_COMMANDS, RawHit, ResolvedCollection,
    SearchMode, SearchRequest, TextDocument, corpus_stats, get_slice, lexical_search,
    load_text_documents,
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
    Update,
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
        Commands::Update => unimplemented_command("update"),
        Commands::Embed => unimplemented_command("embed"),
        Commands::Cleanup => unimplemented_command("cleanup"),
    }
}

fn run_search(args: SearchArgs) -> Result<(), String> {
    let loaded = load_corpus(&args.corpus, None)?;
    let path_formatter = PathFormatter::new(&loaded.documents, loaded.collection_name());
    let hits = lexical_search(
        &loaded.documents,
        &SearchRequest::new(SearchMode::Search, args.query).with_limit(args.limit),
    )
    .map_err(|error| error.to_string())?;
    let hits = hits
        .into_iter()
        .map(|hit| path_formatter.rewrite_hit(hit))
        .collect::<Vec<_>>();

    println!(
        "{}",
        serde_json::to_string_pretty(&hits).map_err(|error| error.to_string())?
    );
    Ok(())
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
    let entries = build_ls_entries(&loaded, &path_formatter)?;

    println!("{}", render_ls_output(&entries, args.json)?);
    Ok(())
}

fn build_ls_entries(
    loaded: &LoadedCorpus,
    path_formatter: &PathFormatter,
) -> Result<Vec<LsEntry>, String> {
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

fn render_ls_output(entries: &[LsEntry], json: bool) -> Result<String, String> {
    if json {
        serde_json::to_string_pretty(entries).map_err(|error| error.to_string())
    } else {
        Ok(entries
            .iter()
            .map(|entry| {
                format!(
                    "{:>6}  {}  {}",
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
    let registered_collections = registry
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
        indexing_mode: "direct-scan-fixture-corpus",
        index: StatusIndex {
            state: "direct scan only (persistent index not built yet)",
            storage: "ephemeral filesystem walk per command",
            size_display: "not built",
        },
        models: StatusModels {
            embedding: "not configured",
            reranking: "not configured",
            generation: "n/a (retrieval-only engine)",
        },
        device: StatusDevice {
            gpu: "not probed",
            devices: vec!["host default".to_owned()],
            vram: "n/a",
            cpu: "host default",
            notes: "current runnable slice is a direct lexical scan with no accelerator integration",
        },
        implemented_commands: vec!["search", "get", "multi-get", "collection", "ls", "status"],
        scaffold_commands: vec!["query", "vsearch", "update", "embed", "cleanup"],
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
    let resolved = CollectionRegistry::load(repo_root)
        .map_err(|error| error.to_string())?
        .resolve(&record.name)
        .map_err(|error| error.to_string())?;
    let documents = load_text_documents(&resolved.root, &resolved.display_root)
        .map_err(|error| error.to_string())?;
    let stats = corpus_stats(&documents);
    let latest_modified = documents
        .iter()
        .map(|document| {
            let path = resolved.root.join(document.collection_path());
            fs::metadata(&path)
                .map_err(|error| format!("failed to read file metadata for {:?}: {error}", path))?
                .modified()
                .map_err(|error| format!("failed to read modified time for {:?}: {error}", path))
        })
        .collect::<Result<Vec<_>, _>>()?
        .into_iter()
        .max();

    Ok(StatusCollection {
        name: record.name.clone(),
        root: resolved.root,
        display_root: resolved.display_root,
        qmd_uri_prefix: format!("qmd://{}/", record.name),
        document_count: stats.document_count,
        total_lines: stats.total_lines,
        latest_modified_at: latest_modified.map(format_timestamp_iso).transpose()?,
        latest_modified_display: latest_modified
            .map(format_timestamp_for_status)
            .transpose()?,
        health: "readable and scan-ready",
        index_state: "not built",
        lifecycle_state: "registry-backed direct scan (no persistent index yet)",
    })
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
                        format!(
                            "    Updated:  {}",
                            collection
                                .latest_modified_display
                                .as_deref()
                                .unwrap_or("unknown")
                        ),
                        format!("    Health:   {}", collection.health),
                        format!("    Index:    {}", collection.index_state),
                        format!("    State:    {}", collection.lifecycle_state),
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
    latest_modified_at: Option<String>,
    latest_modified_display: Option<String>,
    health: &'static str,
    index_state: &'static str,
    lifecycle_state: &'static str,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
struct StatusIndex {
    state: &'static str,
    storage: &'static str,
    size_display: &'static str,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
struct StatusModels {
    embedding: &'static str,
    reranking: &'static str,
    generation: &'static str,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
struct StatusDevice {
    gpu: &'static str,
    devices: Vec<String>,
    vram: &'static str,
    cpu: &'static str,
    notes: &'static str,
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
    indexing_mode: &'static str,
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

    fn rewrite_hit(&self, mut hit: RawHit) -> RawHit {
        hit.source.path = self.display_path(&hit.source.path);
        hit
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

    use smart_query_core::{DocumentSlice, SourceRange, TextDocument};

    use super::{
        CorpusArgs, LsEntry, ParsedTargetReference, PathFormatter, StatusCollection, StatusDevice,
        StatusIndex, StatusModels, StatusOutput, collection_name_from_target,
        collection_name_from_targets, expand_multi_get_targets, human_size, load_corpus_from,
        render_get_output, render_ls_output, render_multi_get_markdown, render_status_output,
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
            " 124 B  Apr 10 04:48  qmd://sq-fixtures/memory-notes.md"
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
                indexing_mode: "direct-scan-fixture-corpus",
                index: StatusIndex {
                    state: "direct scan only (persistent index not built yet)",
                    storage: "ephemeral filesystem walk per command",
                    size_display: "not built",
                },
                models: StatusModels {
                    embedding: "not configured",
                    reranking: "not configured",
                    generation: "n/a (retrieval-only engine)",
                },
                device: StatusDevice {
                    gpu: "not probed",
                    devices: vec!["host default".to_owned()],
                    vram: "n/a",
                    cpu: "host default",
                    notes: "current runnable slice is a direct lexical scan with no accelerator integration",
                },
                implemented_commands: vec![
                    "search",
                    "get",
                    "multi-get",
                    "collection",
                    "ls",
                    "status",
                ],
                scaffold_commands: vec!["query", "vsearch", "update", "embed", "cleanup"],
                registered_collections: vec![StatusCollection {
                    name: "sq-fixtures".to_owned(),
                    root: Path::new("fixtures/corpus").to_path_buf(),
                    display_root: Path::new(".").to_path_buf(),
                    qmd_uri_prefix: "qmd://sq-fixtures/".to_owned(),
                    document_count: 2,
                    total_lines: 11,
                    latest_modified_at: Some("2026-04-10T10:30:00Z".to_owned()),
                    latest_modified_display: Some("2026-04-10 10:30 UTC".to_owned()),
                    health: "readable and scan-ready",
                    index_state: "not built",
                    lifecycle_state: "registry-backed direct scan (no persistent index yet)",
                }],
            },
            false,
        )
        .unwrap();

        assert!(output.contains("smart-query status"));
        assert!(output.contains("Indexing:  direct-scan-fixture-corpus"));
        assert!(output.contains("State:     direct scan only (persistent index not built yet)"));
        assert!(output.contains("sq-fixtures (qmd://sq-fixtures/)"));
        assert!(output.contains("Health:   readable and scan-ready"));
        assert!(output.contains("Embedding:   not configured"));
        assert!(output.contains("GPU:      not probed"));
        assert!(output.contains("State:    registry-backed direct scan (no persistent index yet)"));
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
                indexing_mode: "direct-scan-fixture-corpus",
                index: StatusIndex {
                    state: "direct scan only (persistent index not built yet)",
                    storage: "ephemeral filesystem walk per command",
                    size_display: "not built",
                },
                models: StatusModels {
                    embedding: "not configured",
                    reranking: "not configured",
                    generation: "n/a (retrieval-only engine)",
                },
                device: StatusDevice {
                    gpu: "not probed",
                    devices: vec!["host default".to_owned()],
                    vram: "n/a",
                    cpu: "host default",
                    notes: "current runnable slice is a direct lexical scan with no accelerator integration",
                },
                implemented_commands: vec![
                    "search",
                    "get",
                    "multi-get",
                    "collection",
                    "ls",
                    "status",
                ],
                scaffold_commands: vec!["query", "vsearch", "update", "embed", "cleanup"],
                registered_collections: vec![StatusCollection {
                    name: "sq-fixtures".to_owned(),
                    root: Path::new("fixtures/corpus").to_path_buf(),
                    display_root: Path::new(".").to_path_buf(),
                    qmd_uri_prefix: "qmd://sq-fixtures/".to_owned(),
                    document_count: 2,
                    total_lines: 11,
                    latest_modified_at: Some("2026-04-10T10:30:00Z".to_owned()),
                    latest_modified_display: Some("2026-04-10 10:30 UTC".to_owned()),
                    health: "readable and scan-ready",
                    index_state: "not built",
                    lifecycle_state: "registry-backed direct scan (no persistent index yet)",
                }],
            },
            true,
        )
        .unwrap();

        assert!(output.contains("\"collection\": \"sq-fixtures\""));
        assert!(output.contains("\"indexing_mode\": \"direct-scan-fixture-corpus\""));
        assert!(output.contains("\"index\""));
        assert!(output.contains("\"models\""));
        assert!(output.contains("\"device\""));
        assert!(output.contains("\"registered_collections\""));
    }

    #[test]
    fn human_size_keeps_small_byte_units_unscaled() {
        assert_eq!(human_size(124), "124 B");
    }
}
