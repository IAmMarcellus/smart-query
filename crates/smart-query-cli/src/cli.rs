use std::ops::{Deref, DerefMut};
use std::path::PathBuf;

use clap::{Args, CommandFactory, Parser, Subcommand, ValueEnum};
use smart_query_core::DEFAULT_SEARCH_LIMIT;

pub(crate) const DEFAULT_JSON_SEARCH_LIMIT: usize = 20;
pub(crate) const DEFAULT_MULTI_GET_MAX_BYTES: usize = 10_240;

const QUERY_HELP_DETAILS: &str = r#"Query syntax (smart-query query):
  smart-query queries are either a single expand query (no prefix) or a multi-line
  document where every line is typed with lex:, vec:, or hyde:. This grammar
  matches the currently covered qmd-facing routed-query contract.

  Grammar:
    query           = expand_query | query_document ;
    expand_query    = text | explicit_expand ;
    explicit_expand = "expand:" text ;
    query_document  = [ intent_line ] { typed_line } ;
    intent_line     = "intent:" text newline ;
    typed_line      = type ":" text newline ;
    type            = "lex" | "vec" | "hyde" ;
    text            = quoted_phrase | plain_text ;
    quoted_phrase   = '"' { character } '"' ;
    plain_text      = { character } ;
    newline         = "\n" ;

  Examples:
    smart-query query "how does auth work"                      # single-line -> implicit expand
    smart-query query $'lex: CAP theorem\nvec: consistency'     # typed query document
    smart-query query $'lex: "exact matches" sports -baseball' # phrase + negation lex search
    smart-query query $'hyde: Hypothetical answer text'          # hyde-only document

  Constraints:
    - Standalone expand queries cannot mix with typed lines.
    - Query documents allow only lex:, vec:, or hyde: prefixes.
    - Each typed line must be single-line text with balanced quotes."#;

const QUERY_HELP_CONTEXT: &str = r#"Primary commands:
  smart-query query <query>          - Routed front door for lexical + current persisted vector state
  smart-query search <query>         - Full-text lexical search on the qmd-compatible subset
  smart-query vsearch <query>        - Persisted-state vector similarity search
  smart-query get <file>[:line]      - Show one document, optional line slice
  smart-query multi-get <pattern>    - Batch fetch via qmd-style glob or explicit target lists

Collections & context:
  smart-query collection add/list/remove/rename/show  - Manage registered collections
  smart-query ls [--collection <name>]                - Inspect tracked files on the current subset

Maintenance:
  smart-query status                 - View registry, corpus, and embedding lifecycle status
  smart-query update [collection]    - Refresh registry-backed collection snapshots
  smart-query embed -c <collection>  - Generate or refresh persisted embeddings
  smart-query cleanup                - Repair or remove untrusted persisted embedding state

AI agents & integrations:
  - smart-query stays retrieval-only on the current runnable subset.
  - qmd-specific mcp, skill, and bench CLI surfaces are not implemented here yet.
  - The broader stack still expects patched OpenClaw memory-core, smart-query for retrieval,
    and OpenMem layered on top.

Global options:
  --corpus-root <path>         - Read from an ad hoc corpus root when not using a collection
  -c, --collection <name>      - Filter routed retrieval to one registered collection
  qmd-style --index and QMD_EDITOR_URI surfaces are not exposed on the current smart-query subset.

Search options:
  -n, --limit <n>              - Max results (default 5, or 20 for --files/--json)
  --all                        - Return all matches
  --min-score <n>              - Minimum routed similarity score
  --full                       - Use the current qmd-compatible full-output contract
  -C, --candidate-limit <n>    - Cap routed candidates before merge
  --no-rerank                  - Keep routed merge scores without the current source bonus
  --line-numbers               - Include line numbers in snippets
  --explain                    - Preserve the observed explain surface on the covered subset
  --files | --json | --csv | --md | --xml  - Output format

Embed/query options:
  --chunk-strategy <auto|regex> - Compatibility shim for qmd's shared chunking surface
  --max-docs-per-batch <n>      - Compatibility shim for qmd's embedding batch doc cap
  --max-batch-mb <n>            - Compatibility shim for qmd's embedding batch UTF-8 MB cap

Multi-get options:
  smart-query multi-get -l <n> --max-bytes <n> --json/--csv/--md/--xml/--files"#;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) enum SearchOutputFormat {
    Human,
    Json,
    Files,
    Csv,
    Markdown,
    Xml,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) enum MultiGetOutputFormat {
    Json,
    Markdown,
    Files,
    Csv,
    Xml,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, ValueEnum)]
pub(crate) enum ChunkStrategy {
    Auto,
    Regex,
}

#[derive(Debug, Parser)]
#[command(
    name = "smart-query",
    version,
    about = "Compatibility-first retrieval engine scaffold for the smart-query project"
)]
pub(crate) struct Cli {
    #[command(subcommand)]
    pub(crate) command: Commands,
}

#[derive(Debug, Subcommand)]
pub(crate) enum Commands {
    /// Front-door query surface. Uses lexical retrieval everywhere and merges in current persisted vector hits for one registered collection when available.
    Query(QueryArgs),
    /// Full-text lexical search on the current qmd-compatible subset.
    Search(SearchArgs),
    /// Persisted-state vector search for one registered collection.
    Vsearch(VsearchArgs),
    /// Show one document or line slice.
    Get(GetArgs),
    /// Batch fetch documents via qmd-style patterns.
    MultiGet(MultiGetArgs),
    /// Manage registered collections.
    Collection {
        #[command(subcommand)]
        command: CollectionCommands,
    },
    /// List files in the current corpus or registered collection.
    Ls(LsArgs),
    /// Show corpus, registry, and embedding lifecycle status.
    Status(StatusArgs),
    /// Refresh registry-backed collection snapshots.
    Update(UpdateArgs),
    /// Build persisted embeddings for one registered collection.
    Embed(EmbedArgs),
    /// Repair or remove untrusted persisted embedding state.
    Cleanup(CleanupArgs),
}

#[derive(Debug, Args)]
pub(crate) struct QueryArgs {
    #[command(flatten)]
    pub(crate) search: SearchArgs,
}

#[derive(Debug, Args)]
pub(crate) struct CorpusArgs {
    #[arg(
        long,
        default_value = "fixtures/corpus",
        help = "Read documents from this corpus root when not using a registered collection."
    )]
    pub(crate) corpus_root: PathBuf,
    #[arg(
        short = 'c',
        long,
        help = "Filter by one registered collection name on the current runnable subset."
    )]
    pub(crate) collection: Option<String>,
}

#[derive(Debug, Args)]
pub(crate) struct SearchArgs {
    pub(crate) query: String,
    #[arg(
        short = 'n',
        long,
        conflicts_with = "all",
        help = "Max results (default 5, or 20 with --json/--files to match qmd)."
    )]
    pub(crate) limit: Option<usize>,
    #[arg(
        long,
        help = "Return all matches instead of the qmd-like default limit."
    )]
    pub(crate) all: bool,
    #[arg(
        long,
        help = "Filter out hits whose qmd-like normalized score falls below this threshold."
    )]
    pub(crate) min_score: Option<f32>,
    #[arg(
        long,
        help = "Use qmd's observed full-output contract on the covered subset: structured formats render full document bodies, while the current human renderer keeps qmd-like snippet blocks."
    )]
    pub(crate) full: bool,
    #[arg(
        short = 'C',
        long,
        help = "Cap pre-merge candidates per retrieval branch for routed query, matching qmd's candidate-limit surface. Plain search still ignores it until reranking lands."
    )]
    pub(crate) candidate_limit: Option<usize>,
    #[arg(
        long,
        help = "For routed query, keep the merged rank score without the routed source bonus on the covered qmd-compatible slice. Plain search still has no reranker."
    )]
    pub(crate) no_rerank: bool,
    #[arg(
        long,
        help = "Prefix search snippets with qmd-like 1-based snippet line numbers."
    )]
    pub(crate) line_numbers: bool,
    #[arg(
        long,
        help = "Accept qmd's explain flag. On the current lexical subset this preserves the observed search output while richer retrieval traces remain future work."
    )]
    pub(crate) explain: bool,
    #[arg(
        long,
        value_enum,
        help = "Compatibility shim for qmd's shared chunk-strategy surface. Accepted now, but the current query/search path does not change retrieval behavior from this flag yet."
    )]
    pub(crate) chunk_strategy: Option<ChunkStrategy>,
    #[arg(
        long,
        help = "Compatibility shim for qmd's embedding batch doc cap on the current search/query front door. Accepted now, but the current search and routed query paths do not batch embedding work from this flag yet."
    )]
    pub(crate) max_docs_per_batch: Option<usize>,
    #[arg(
        long,
        help = "Compatibility shim for qmd's embedding batch UTF-8 MB cap on the current search/query front door. Accepted now, but the current search and routed query paths do not batch embedding work from this flag yet."
    )]
    pub(crate) max_batch_mb: Option<usize>,
    #[arg(
        long,
        conflicts_with_all = ["files", "csv", "md", "xml"],
        help = "Emit structured JSON search output instead of the default human-readable result blocks."
    )]
    pub(crate) json: bool,
    #[arg(
        long,
        conflicts_with_all = ["json", "csv", "md", "xml"],
        help = "Emit qmd-style CSV-like file rows instead of the default human-readable result blocks."
    )]
    pub(crate) files: bool,
    #[arg(
        long,
        conflicts_with_all = ["json", "files", "md", "xml"],
        help = "Emit qmd-like CSV search rows with docid, score, file, title, context, line, and snippet columns."
    )]
    pub(crate) csv: bool,
    #[arg(
        long,
        conflicts_with_all = ["json", "files", "csv", "xml"],
        help = "Emit qmd-like Markdown search blocks instead of the default human-readable result blocks."
    )]
    pub(crate) md: bool,
    #[arg(
        long,
        conflicts_with_all = ["json", "files", "csv", "md"],
        help = "Emit qmd-like XML search output instead of the default human-readable result blocks."
    )]
    pub(crate) xml: bool,
    #[command(flatten)]
    pub(crate) corpus: CorpusArgs,
}

#[derive(Debug, Args)]
pub(crate) struct VsearchArgs {
    pub(crate) query: String,
    #[arg(
        short = 'n',
        long,
        conflicts_with = "all",
        help = "Max vector hits (default 5, or 20 with --json/--files to match qmd-like structured output defaults)."
    )]
    pub(crate) limit: Option<usize>,
    #[arg(
        long,
        help = "Return all vector hits instead of the qmd-like default limit."
    )]
    pub(crate) all: bool,
    #[arg(
        long,
        help = "Filter out vector hits whose similarity score falls below this threshold."
    )]
    pub(crate) min_score: Option<f32>,
    #[arg(
        long,
        help = "Use qmd's observed full-output contract on the covered subset: structured formats render full document bodies, while the current human renderer keeps qmd-like snippet blocks."
    )]
    pub(crate) full: bool,
    #[arg(
        short = 'C',
        long,
        help = "Compatibility shim for qmd candidate-limit. Accepted now, but ignored until hybrid reranking lands."
    )]
    pub(crate) candidate_limit: Option<usize>,
    #[arg(
        long,
        help = "Compatibility shim for qmd no-rerank. Accepted now, but the current vector path has no reranker."
    )]
    pub(crate) no_rerank: bool,
    #[arg(
        long,
        help = "Prefix search snippets with qmd-like 1-based snippet line numbers."
    )]
    pub(crate) line_numbers: bool,
    #[arg(
        long,
        help = "Accept qmd's explain flag. The current vector slice preserves the normal output contract while richer retrieval traces remain future work."
    )]
    pub(crate) explain: bool,
    #[arg(
        long,
        help = "Compatibility shim for qmd's embedding batch doc cap on the current vector-search surface. Accepted now, but the current persisted-state vector path does not batch embedding work from this flag yet."
    )]
    pub(crate) max_docs_per_batch: Option<usize>,
    #[arg(
        long,
        help = "Compatibility shim for qmd's embedding batch UTF-8 MB cap on the current vector-search surface. Accepted now, but the current persisted-state vector path does not batch embedding work from this flag yet."
    )]
    pub(crate) max_batch_mb: Option<usize>,
    #[arg(
        long,
        conflicts_with_all = ["files", "csv", "md", "xml"],
        help = "Emit structured JSON search output instead of the default human-readable result blocks."
    )]
    pub(crate) json: bool,
    #[arg(
        long,
        conflicts_with_all = ["json", "csv", "md", "xml"],
        help = "Emit qmd-style CSV-like file rows instead of the default human-readable result blocks."
    )]
    pub(crate) files: bool,
    #[arg(
        long,
        conflicts_with_all = ["json", "files", "md", "xml"],
        help = "Emit qmd-like CSV search rows with docid, score, file, title, context, line, and snippet columns."
    )]
    pub(crate) csv: bool,
    #[arg(
        long,
        conflicts_with_all = ["json", "files", "csv", "xml"],
        help = "Emit qmd-like Markdown search blocks instead of the default human-readable result blocks."
    )]
    pub(crate) md: bool,
    #[arg(
        long,
        conflicts_with_all = ["json", "files", "csv", "md"],
        help = "Emit qmd-like XML search output instead of the default human-readable result blocks."
    )]
    pub(crate) xml: bool,
    #[arg(
        short = 'c',
        long,
        help = "Search one registered collection because persisted embeddings are collection-scoped."
    )]
    pub(crate) collection: String,
}

#[derive(Debug, Args)]
pub(crate) struct EmbedArgs {
    #[arg(
        short = 'c',
        long,
        help = "Build embeddings for one registered collection so persisted state stays tied to a named corpus."
    )]
    pub(crate) collection: String,
    #[arg(
        long,
        default_value = "local-hash",
        help = "Embedding provider identifier for the current persisted vector slice."
    )]
    pub(crate) provider: String,
    #[arg(
        long,
        default_value = "hash-terms-v1",
        help = "Embedding model identifier for the selected provider."
    )]
    pub(crate) model: String,
    #[arg(
        long,
        default_value_t = 256,
        help = "Embedding vector width for the current provider/model pair."
    )]
    pub(crate) dimensions: usize,
    #[arg(
        short = 'f',
        long,
        help = "Rebuild all stored embeddings even when the previous state is still current."
    )]
    pub(crate) force: bool,
    #[arg(
        long,
        value_enum,
        help = "Compatibility shim for qmd's shared chunk-strategy surface on embed. Accepted now, but the current deterministic embed path does not change behavior from this flag yet."
    )]
    pub(crate) chunk_strategy: Option<ChunkStrategy>,
    #[arg(
        long,
        help = "Compatibility shim for qmd's embedding batch doc cap on the current embed surface. Accepted now, but the current deterministic embed path does not batch documents from this flag yet."
    )]
    pub(crate) max_docs_per_batch: Option<usize>,
    #[arg(
        long,
        help = "Compatibility shim for qmd's embedding batch UTF-8 MB cap on the current embed surface. Accepted now, but the current deterministic embed path does not batch documents from this flag yet."
    )]
    pub(crate) max_batch_mb: Option<usize>,
}

impl SearchArgs {
    pub(crate) fn output_format(&self) -> SearchOutputFormat {
        if self.json {
            SearchOutputFormat::Json
        } else if self.files {
            SearchOutputFormat::Files
        } else if self.csv {
            SearchOutputFormat::Csv
        } else if self.md {
            SearchOutputFormat::Markdown
        } else if self.xml {
            SearchOutputFormat::Xml
        } else {
            SearchOutputFormat::Human
        }
    }

    pub(crate) fn resolved_limit(&self) -> usize {
        if self.all {
            usize::MAX
        } else {
            self.limit.unwrap_or(
                if matches!(
                    self.output_format(),
                    SearchOutputFormat::Json | SearchOutputFormat::Files
                ) {
                    DEFAULT_JSON_SEARCH_LIMIT
                } else {
                    DEFAULT_SEARCH_LIMIT
                },
            )
        }
    }
}

impl QueryArgs {
    pub(crate) fn into_search_args(self) -> SearchArgs {
        self.search
    }
}

impl Deref for QueryArgs {
    type Target = SearchArgs;

    fn deref(&self) -> &Self::Target {
        &self.search
    }
}

impl DerefMut for QueryArgs {
    fn deref_mut(&mut self) -> &mut Self::Target {
        &mut self.search
    }
}

impl VsearchArgs {
    pub(crate) fn output_format(&self) -> SearchOutputFormat {
        if self.json {
            SearchOutputFormat::Json
        } else if self.files {
            SearchOutputFormat::Files
        } else if self.csv {
            SearchOutputFormat::Csv
        } else if self.md {
            SearchOutputFormat::Markdown
        } else if self.xml {
            SearchOutputFormat::Xml
        } else {
            SearchOutputFormat::Human
        }
    }

    pub(crate) fn resolved_limit(&self) -> usize {
        if self.all {
            usize::MAX
        } else {
            self.limit.unwrap_or(
                if matches!(
                    self.output_format(),
                    SearchOutputFormat::Json | SearchOutputFormat::Files
                ) {
                    DEFAULT_JSON_SEARCH_LIMIT
                } else {
                    DEFAULT_SEARCH_LIMIT
                },
            )
        }
    }
}

#[derive(Debug, Args)]
pub(crate) struct GetArgs {
    pub(crate) target: String,
    #[arg(short = 'l', long = "lines", default_value_t = 20)]
    pub(crate) lines: usize,
    #[arg(long)]
    pub(crate) json: bool,
    #[command(flatten)]
    pub(crate) corpus: CorpusArgs,
}

#[derive(Debug, Args)]
pub(crate) struct MultiGetArgs {
    pub(crate) target: String,
    #[arg(hide = true)]
    pub(crate) _extra_targets: Vec<String>,
    #[arg(short = 'l', long = "lines", default_value_t = 20)]
    pub(crate) lines: usize,
    #[arg(
        long,
        default_value_t = DEFAULT_MULTI_GET_MAX_BYTES,
        help = "Skip files larger than N bytes (default 10240) to match qmd."
    )]
    pub(crate) max_bytes: usize,
    #[arg(long, conflicts_with_all = ["json", "files", "csv", "xml"])]
    pub(crate) md: bool,
    #[arg(long, conflicts_with_all = ["md", "files", "csv", "xml"])]
    pub(crate) json: bool,
    #[arg(long, conflicts_with_all = ["md", "json", "csv", "xml"])]
    pub(crate) files: bool,
    #[arg(long, conflicts_with_all = ["md", "json", "files", "xml"])]
    pub(crate) csv: bool,
    #[arg(long, conflicts_with_all = ["md", "json", "files", "csv"])]
    pub(crate) xml: bool,
    #[command(flatten)]
    pub(crate) corpus: CorpusArgs,
}

impl MultiGetArgs {
    pub(crate) fn output_format(&self) -> MultiGetOutputFormat {
        if self.md {
            MultiGetOutputFormat::Markdown
        } else if self.files {
            MultiGetOutputFormat::Files
        } else if self.csv {
            MultiGetOutputFormat::Csv
        } else if self.xml {
            MultiGetOutputFormat::Xml
        } else {
            MultiGetOutputFormat::Json
        }
    }
}

#[derive(Debug, Args)]
pub(crate) struct LsArgs {
    #[arg(long)]
    pub(crate) json: bool,
    #[command(flatten)]
    pub(crate) corpus: CorpusArgs,
}

#[derive(Debug, Args)]
pub(crate) struct StatusArgs {
    #[arg(long)]
    pub(crate) json: bool,
    #[command(flatten)]
    pub(crate) corpus: CorpusArgs,
}

#[derive(Debug, Args)]
pub(crate) struct UpdateArgs {
    pub(crate) collection: Option<String>,
}

#[derive(Debug, Args)]
pub(crate) struct CleanupArgs {
    #[arg(
        short = 'c',
        long,
        help = "Limit cleanup to one registered collection and its persisted embedding artifacts."
    )]
    pub(crate) collection: Option<String>,
    #[arg(
        long,
        help = "Apply the planned cleanup. Without this flag, cleanup only reports what it would change."
    )]
    pub(crate) apply: bool,
    #[arg(
        long,
        help = "Emit structured JSON cleanup output instead of the default human-readable summary."
    )]
    pub(crate) json: bool,
}

pub(crate) fn cleanup_help_routes_to_root_help(args: &[String]) -> bool {
    matches!(args.get(1), Some(command) if command == "cleanup")
        && args[2..]
            .iter()
            .any(|arg| matches!(arg.as_str(), "--help" | "-h"))
}

pub(crate) fn query_help_routes_to_detailed_help(args: &[String]) -> bool {
    matches!(args.get(1), Some(command) if command == "query")
        && args[2..]
            .iter()
            .any(|arg| matches!(arg.as_str(), "--help" | "-h"))
}

fn render_subcommand_help(name: &str) -> Result<String, String> {
    let mut command = Cli::command();
    let subcommand = command
        .find_subcommand_mut(name)
        .ok_or_else(|| format!("missing `{name}` subcommand"))?;
    let mut help = Vec::new();
    subcommand
        .write_long_help(&mut help)
        .map_err(|error| error.to_string())?;
    String::from_utf8(help).map_err(|error| error.to_string())
}

pub(crate) fn render_root_help() -> Result<String, String> {
    let mut command = Cli::command();
    let mut help = Vec::new();
    command
        .write_long_help(&mut help)
        .map_err(|error| error.to_string())?;
    String::from_utf8(help).map_err(|error| error.to_string())
}

pub(crate) fn render_query_help() -> Result<String, String> {
    let help = render_subcommand_help("query")?;
    let (before_options, options_and_rest) = help
        .split_once("\nOptions:\n")
        .ok_or_else(|| "query help missing Options section".to_owned())?;

    Ok(format!(
        "{before_options}\n\n{QUERY_HELP_CONTEXT}\n\n{QUERY_HELP_DETAILS}\n\nOptions:\n{options_and_rest}"
    ))
}

#[derive(Debug, Subcommand)]
pub(crate) enum CollectionCommands {
    /// Register a collection root and glob.
    Add {
        name: String,
        path: String,
        #[arg(long, default_value = "**/*")]
        glob: String,
    },
    /// Remove a registered collection.
    Remove { name: String },
    /// Rename a registered collection.
    Rename { from: String, to: String },
    /// Show one registered collection.
    Show { name: String },
    /// List registered collections.
    List,
}
