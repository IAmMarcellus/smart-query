use std::env;

use smart_query_core::{EmbeddingBuildOptions, embed_collection};

use crate::{cli::EmbedArgs, formatting::format_unix_seconds_for_status};

pub(crate) fn run_embed(args: EmbedArgs) -> Result<(), String> {
    let collection_name = args
        .corpus
        .collection
        .as_deref()
        .ok_or_else(|| {
            "embed currently requires --collection so persisted vector state stays tied to a registered corpus".to_owned()
        })?;
    let cwd = env::current_dir().map_err(|error| error.to_string())?;
    let report = embed_collection(
        &cwd,
        collection_name,
        EmbeddingBuildOptions {
            provider: args.provider,
            model: args.model,
            dimensions: args.dimensions,
            force: args.force,
        },
    )
    .map_err(|error| error.to_string())?;

    println!(
        "smart-query embed\n\n  Collection:   {}\n  Provider:     {}/{}\n  Dimensions:   {}\n  Documents:    {}\n  Chunks:       {}\n  Reused:       {}\n  Rebuilt:      {}\n  Removed:      {}\n  Invalidated:  {}\n  Built:        {}\n  State:        {}",
        report.collection,
        report.provider,
        report.model,
        report.dimensions,
        report.document_count,
        report.chunk_count,
        report.reused_documents,
        report.rebuilt_documents,
        report.removed_documents,
        report.invalidated_documents,
        format_unix_seconds_for_status(report.built_at_unix_seconds)?,
        report.state_path.display(),
    );

    Ok(())
}
