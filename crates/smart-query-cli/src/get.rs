use smart_query_core::{DocumentSlice, get_slice};

use crate::{cli::GetArgs, formatting::PathFormatter, multi_get::collection_name_from_target};

pub(crate) fn run_get(args: GetArgs) -> Result<(), String> {
    let loaded = super::load_corpus(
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

pub(crate) fn render_get_output(slice: &DocumentSlice, json: bool) -> Result<String, String> {
    if json {
        serde_json::to_string_pretty(slice).map_err(|error| error.to_string())
    } else {
        Ok(slice.snippet.clone())
    }
}
