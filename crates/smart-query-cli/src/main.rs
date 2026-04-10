use std::process::ExitCode;

use clap::{Args, Parser, Subcommand};
use smart_query_core::MVP_COMMANDS;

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
    Ls,
    Status,
    Update,
    Embed,
    Cleanup,
}

#[derive(Debug, Args)]
struct SearchArgs {
    query: String,
    #[arg(short, long, default_value_t = 10)]
    limit: usize,
}

#[derive(Debug, Args)]
struct GetArgs {
    target: String,
    #[arg(short = 'l', long = "lines", default_value_t = 20)]
    lines: usize,
}

#[derive(Debug, Args)]
struct MultiGetArgs {
    targets: Vec<String>,
    #[arg(long)]
    md: bool,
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
    let command_name = match command {
        Commands::Query(_) => "query",
        Commands::Search(_) => "search",
        Commands::Vsearch(_) => "vsearch",
        Commands::Get(_) => "get",
        Commands::MultiGet(_) => "multi-get",
        Commands::Collection { .. } => "collection",
        Commands::Ls => "ls",
        Commands::Status => "status",
        Commands::Update => "update",
        Commands::Embed => "embed",
        Commands::Cleanup => "cleanup",
    };

    Err(format!(
        "smart-query scaffold created, but `{command_name}` is not implemented yet. Frozen MVP surface: {}",
        MVP_COMMANDS.join(", ")
    ))
}
