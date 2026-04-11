use std::path::PathBuf;

use clap::{Args, Parser, Subcommand};
use smart_query_core::DEFAULT_SEARCH_LIMIT;

pub(crate) const DEFAULT_JSON_SEARCH_LIMIT: usize = 20;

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
pub(crate) struct CorpusArgs {
    #[arg(long, default_value = "fixtures/corpus")]
    pub(crate) corpus_root: PathBuf,
    #[arg(short = 'c', long)]
    pub(crate) collection: Option<String>,
}

#[derive(Debug, Args)]
pub(crate) struct SearchArgs {
    pub(crate) query: String,
    #[arg(
        short = 'n',
        long,
        help = "Max results (default 5, or 20 with --json to match qmd)."
    )]
    pub(crate) limit: Option<usize>,
    #[arg(
        long,
        help = "Emit structured JSON search output instead of the default human-readable result blocks."
    )]
    pub(crate) json: bool,
    #[command(flatten)]
    pub(crate) corpus: CorpusArgs,
}

impl SearchArgs {
    pub(crate) fn resolved_limit(&self) -> usize {
        self.limit.unwrap_or(if self.json {
            DEFAULT_JSON_SEARCH_LIMIT
        } else {
            DEFAULT_SEARCH_LIMIT
        })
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
    pub(crate) targets: Vec<String>,
    #[arg(short = 'l', long = "lines", default_value_t = 20)]
    pub(crate) lines: usize,
    #[arg(long)]
    pub(crate) md: bool,
    #[command(flatten)]
    pub(crate) corpus: CorpusArgs,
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

#[derive(Debug, Subcommand)]
pub(crate) enum CollectionCommands {
    Add {
        name: String,
        path: String,
        #[arg(long, default_value = "**/*")]
        glob: String,
    },
    Remove {
        name: String,
    },
    Rename {
        from: String,
        to: String,
    },
    Show {
        name: String,
    },
    List,
}
