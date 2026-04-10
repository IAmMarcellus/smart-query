use std::{collections::BTreeMap, env, path::PathBuf, process::ExitCode};

use clap::{Args, Parser, Subcommand};
use smart_query_core::{
    MVP_COMMANDS, RawHit, SearchMode, SearchRequest, TextDocument, corpus_stats, get_slice,
    lexical_search, load_text_documents,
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
        Commands::Collection { .. } => unimplemented_command("collection"),
        Commands::Update => unimplemented_command("update"),
        Commands::Embed => unimplemented_command("embed"),
        Commands::Cleanup => unimplemented_command("cleanup"),
    }
}

fn run_search(args: SearchArgs) -> Result<(), String> {
    let documents = load_corpus(&args.corpus)?;
    let path_formatter = PathFormatter::new(&documents, args.corpus.collection.as_deref());
    let hits = lexical_search(
        &documents,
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
    let documents = load_corpus(&args.corpus)?;
    let path_formatter = PathFormatter::new(&documents, args.corpus.collection.as_deref());
    let slice =
        get_slice(&documents, &args.target, args.lines).map_err(|error| error.to_string())?;
    let slice = path_formatter.rewrite_slice(slice);

    println!(
        "{}",
        serde_json::to_string_pretty(&slice).map_err(|error| error.to_string())?
    );
    Ok(())
}

fn run_multi_get(args: MultiGetArgs) -> Result<(), String> {
    let documents = load_corpus(&args.corpus)?;
    let path_formatter = PathFormatter::new(&documents, args.corpus.collection.as_deref());
    let targets = expand_multi_get_targets(&args.targets);
    let slices = targets
        .iter()
        .map(|target| get_slice(&documents, target, args.lines))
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
    let documents = load_corpus(&args)?;
    let path_formatter = PathFormatter::new(&documents, args.collection.as_deref());
    let mut paths = documents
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
    let documents = load_corpus(&args)?;
    let stats = corpus_stats(&documents);
    let qmd_uri_prefix = args
        .collection
        .as_ref()
        .map(|collection| format!("qmd://{collection}/"));

    let status = serde_json::json!({
        "corpus_root": args.corpus_root,
        "collection": args.collection,
        "qmd_uri_prefix": qmd_uri_prefix,
        "document_count": stats.document_count,
        "total_lines": stats.total_lines,
        "implemented_commands": ["search", "get", "multi-get", "ls", "status"],
        "scaffold_commands": ["query", "vsearch", "collection", "update", "embed", "cleanup"],
    });

    println!(
        "{}",
        serde_json::to_string_pretty(&status).map_err(|error| error.to_string())?
    );
    Ok(())
}

fn load_corpus(args: &CorpusArgs) -> Result<Vec<smart_query_core::TextDocument>, String> {
    let cwd = env::current_dir().map_err(|error| error.to_string())?;
    let corpus_root = cwd.join(&args.corpus_root);

    load_text_documents(corpus_root, cwd).map_err(|error| error.to_string())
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
    use smart_query_core::TextDocument;

    use super::{PathFormatter, expand_multi_get_targets};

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
}
