use std::{
    collections::BTreeMap,
    env,
    path::{Path, PathBuf},
};

use smart_query_core::{
    CollectionEmbeddingFreshness, CollectionEmbeddingSummary, CollectionRecord, CollectionRegistry,
    CollectionScanSummary, compare_embedding_summary_to_scan,
};

use crate::{
    cli::{CollectionCommands, UpdateArgs},
    formatting::{format_unix_seconds_for_status, human_size},
    resolve_record_path,
};

pub(crate) fn run_update(args: UpdateArgs) -> Result<(), String> {
    let cwd = env::current_dir().map_err(|error| error.to_string())?;
    let mut registry = CollectionRegistry::load(&cwd).map_err(|error| error.to_string())?;
    let previous_records = registry
        .list()
        .into_iter()
        .map(|record| (record.name.clone(), record))
        .collect::<BTreeMap<_, _>>();
    let records = match args.collection.as_deref() {
        Some(name) => vec![registry.refresh(name).map_err(|error| error.to_string())?],
        None => registry.refresh_all().map_err(|error| error.to_string())?,
    };
    let previous_records = records
        .iter()
        .filter_map(|record| {
            previous_records
                .get(&record.name)
                .cloned()
                .map(|previous| (record.name.clone(), previous))
        })
        .collect::<BTreeMap<_, _>>();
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
                "- {} (qmd://{}/): {} files, {} lines, {}, scanned {}{}",
                record.name,
                record.name,
                scan.document_count,
                scan.total_lines,
                human_size(scan.total_size_bytes),
                updated,
                describe_update_embedding_transition(
                    previous_records.get(&record.name),
                    record,
                    scan,
                )
                .map(|state| format!(", {state}"))
                .unwrap_or_default()
            ))
        })
        .collect::<Result<Vec<_>, String>>()?
        .join("\n");

    println!("{scope}\n{details}");
    Ok(())
}

pub(crate) fn describe_update_embedding_state(
    embedding: Option<&CollectionEmbeddingSummary>,
    scan: &CollectionScanSummary,
) -> Option<String> {
    let embedding = embedding?;

    Some(match compare_embedding_summary_to_scan(embedding, scan) {
        Some(CollectionEmbeddingFreshness::Current) => {
            "embedding current for latest snapshot".to_owned()
        }
        Some(CollectionEmbeddingFreshness::Stale) => {
            "embedding stale vs latest snapshot".to_owned()
        }
        None => "embedding freshness unknown".to_owned(),
    })
}

pub(crate) fn describe_update_embedding_transition(
    previous_record: Option<&CollectionRecord>,
    refreshed_record: &CollectionRecord,
    scan: &CollectionScanSummary,
) -> Option<String> {
    if let Some(embedding) = refreshed_record.embedding.as_ref() {
        return describe_update_embedding_state(Some(embedding), scan);
    }

    let previous_embedding = previous_record?.embedding.as_ref()?;
    match compare_embedding_summary_to_scan(previous_embedding, scan) {
        Some(CollectionEmbeddingFreshness::Current) => None,
        Some(CollectionEmbeddingFreshness::Stale) => Some(format!(
            "embedding invalidated after snapshot change, rerun `smart-query embed -c {}`",
            refreshed_record.name
        )),
        None => Some(format!(
            "embedding invalidated because freshness was unknown, rerun `smart-query embed -c {}`",
            refreshed_record.name
        )),
    }
}

pub(crate) fn run_collection(command: CollectionCommands) -> Result<(), String> {
    let cwd = env::current_dir().map_err(|error| error.to_string())?;
    let mut registry = CollectionRegistry::load(&cwd).map_err(|error| error.to_string())?;

    match command {
        CollectionCommands::Add { name, path, glob } => {
            let record = registry
                .add(name, PathBuf::from(path), PathBuf::from("."), glob)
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
        "glob": record.glob,
        "scan": record.scan,
        "resolved_root": resolved_root,
        "resolved_display_root": resolved_display_root,
        "qmd_uri_prefix": format!("qmd://{}/", record.name),
        "update_command": format!("smart-query update {}", record.name),
    })
}
