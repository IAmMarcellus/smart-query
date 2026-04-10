use std::{
    collections::{BTreeMap, BTreeSet},
    env,
    path::{Path, PathBuf},
    process::ExitCode,
};

use clap::{Args, Parser, Subcommand};
use smart_query_core::{
    CollectionRecord, CollectionRegistry, DocumentSlice, MVP_COMMANDS, RawHit, ResolvedCollection,
    SearchMode, SearchRequest, TextDocument, corpus_stats, get_slice, lexical_search,
    load_text_documents,
};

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
    Ls(CorpusArgs),
    Status(CorpusArgs),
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
    let targets = expand_multi_get_targets(&args.targets);
    let loaded = load_corpus(
        &args.corpus,
        collection_name_from_targets(&targets)?.as_deref(),
    )?;
    let path_formatter = PathFormatter::new(&loaded.documents, loaded.collection_name());
    let slices = targets
        .iter()
        .map(|target| get_slice(&loaded.documents, target, args.lines))
        .collect::<smart_query_core::Result<Vec<_>>>()
        .map_err(|error| error.to_string())?
        .into_iter()
        .map(|slice| path_formatter.rewrite_slice(slice))
        .collect::<Vec<_>>();

    if args.md {
        for (index, slice) in slices.iter().enumerate() {
            if index > 0 {
                println!();
            }
            println!(
                "## {}:{}-{}\n{}",
                slice.source.path, slice.source.start_line, slice.source.end_line, slice.snippet
            );
        }
    } else {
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

fn run_ls(args: CorpusArgs) -> Result<(), String> {
    let loaded = load_corpus(&args, None)?;
    let path_formatter = PathFormatter::new(&loaded.documents, loaded.collection_name());
    let mut paths = loaded
        .documents
        .iter()
        .map(|document| path_formatter.display_document_path(document))
        .collect::<Vec<_>>();
    paths.sort();

    println!(
        "{}",
        serde_json::to_string_pretty(&paths).map_err(|error| error.to_string())?
    );
    Ok(())
}

fn run_status(args: CorpusArgs) -> Result<(), String> {
    let loaded = load_corpus(&args, None)?;
    let stats = corpus_stats(&loaded.documents);
    let collection_name = loaded.collection_name().map(str::to_owned);
    let qmd_uri_prefix = collection_name
        .as_ref()
        .map(|collection| format!("qmd://{collection}/"));
    let collection_root = loaded
        .collection
        .as_ref()
        .map(|collection| &collection.root);
    let display_root = loaded
        .collection
        .as_ref()
        .map(|collection| &collection.display_root);

    let status = serde_json::json!({
        "corpus_root": loaded.corpus_root,
        "collection": collection_name,
        "collection_root": collection_root,
        "display_root": display_root,
        "qmd_uri_prefix": qmd_uri_prefix,
        "document_count": stats.document_count,
        "total_lines": stats.total_lines,
        "implemented_commands": ["search", "get", "multi-get", "collection", "ls", "status"],
        "scaffold_commands": ["query", "vsearch", "update", "embed", "cleanup"],
    });

    println!(
        "{}",
        serde_json::to_string_pretty(&status).map_err(|error| error.to_string())?
    );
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

    use smart_query_core::{SourceRange, TextDocument};

    use super::{
        CorpusArgs, PathFormatter, collection_name_from_target, collection_name_from_targets,
        expand_multi_get_targets, load_corpus_from, render_get_output,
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
}
