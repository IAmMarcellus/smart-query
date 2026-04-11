use std::{env, fs};

use serde::Serialize;
use smart_query_core::{
    CollectionFileFreshnessState, CollectionFreshnessReport, CollectionRecord,
    compare_collection_snapshot_to_live,
};

use crate::{
    cli::LsArgs,
    corpus::{LoadedCorpus, load_corpus},
    formatting::{
        PathFormatter, format_timestamp_for_ls, format_timestamp_iso, format_unix_seconds_for_ls,
        format_unix_seconds_iso, human_size,
    },
};

pub(crate) fn run_ls(args: LsArgs) -> Result<(), String> {
    let loaded = load_corpus(&args.corpus, None)?;
    let path_formatter = PathFormatter::new(&loaded.documents, loaded.collection_name());
    let cwd = env::current_dir().map_err(|error| error.to_string())?;
    let selected_collection_record = match loaded.collection_name() {
        Some(name) => Some(
            smart_query_core::CollectionRegistry::load(&cwd)
                .map_err(|error| error.to_string())?
                .show(name)
                .map_err(|error| error.to_string())?,
        ),
        None => None,
    };
    let selected_collection_freshness = selected_collection_record
        .as_ref()
        .and_then(|record| record.scan.as_ref().map(|_| record))
        .map(|record| {
            compare_collection_snapshot_to_live(&cwd, record).map_err(|error| error.to_string())
        })
        .transpose()?
        .flatten();
    let entries = build_ls_entries(
        &loaded,
        &path_formatter,
        selected_collection_record.as_ref(),
        selected_collection_freshness.as_ref(),
    )?;

    println!("{}", render_ls_output(&entries, args.json)?);
    Ok(())
}

fn build_ls_entries(
    loaded: &LoadedCorpus,
    path_formatter: &PathFormatter,
    selected_collection_record: Option<&CollectionRecord>,
    selected_collection_freshness: Option<&CollectionFreshnessReport>,
) -> Result<Vec<LsEntry>, String> {
    if let Some(entries) = selected_collection_record.and_then(|record| {
        ls_entries_from_scan(
            record,
            loaded.collection_name(),
            selected_collection_freshness,
        )
    }) {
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
                metadata_source: "live filesystem metadata".to_owned(),
                collection_glob: selected_collection_record.map(|record| record.glob.clone()),
                last_scanned_at: None,
                freshness_state: None,
                snapshot_size_bytes: None,
                snapshot_modified_at: None,
                snapshot_modified_display: None,
            })
        })
        .collect::<Result<Vec<_>, _>>()?;

    entries.sort_by(|left, right| left.path.cmp(&right.path));
    Ok(entries)
}

pub(crate) fn ls_entries_from_scan(
    record: &CollectionRecord,
    collection_name: Option<&str>,
    freshness: Option<&CollectionFreshnessReport>,
) -> Option<Vec<LsEntry>> {
    let collection_name = collection_name?;
    let scan = record.scan.as_ref()?;
    if scan.files.is_empty() && freshness.is_none_or(|report| report.files.is_empty()) {
        return None;
    }

    let mut entries = match freshness {
        Some(report) => report
            .files
            .iter()
            .map(|file| {
                let effective = match file.state {
                    CollectionFileFreshnessState::Deleted => file.snapshot.as_ref(),
                    CollectionFileFreshnessState::InSync
                    | CollectionFileFreshnessState::Modified
                    | CollectionFileFreshnessState::Added => {
                        file.live.as_ref().or(file.snapshot.as_ref())
                    }
                }?;
                let snapshot_modified_at = file
                    .snapshot
                    .as_ref()
                    .map(|snapshot| format_unix_seconds_iso(snapshot.modified_unix_seconds))
                    .transpose()
                    .unwrap_or_else(|_| Some("unknown".to_owned()));
                let snapshot_modified_display = file
                    .snapshot
                    .as_ref()
                    .map(|snapshot| format_unix_seconds_for_ls(snapshot.modified_unix_seconds))
                    .transpose()
                    .unwrap_or_else(|_| Some("unknown".to_owned()));

                Some(LsEntry {
                    path: format!("qmd://{collection_name}/{}", file.path.display()),
                    size_bytes: effective.size_bytes,
                    modified_at: format_unix_seconds_iso(effective.modified_unix_seconds)
                        .unwrap_or_else(|_| "unknown".to_owned()),
                    modified_display: format_unix_seconds_for_ls(effective.modified_unix_seconds)
                        .unwrap_or_else(|_| "unknown".to_owned()),
                    metadata_source: match file.state {
                        CollectionFileFreshnessState::InSync => {
                            "registry snapshot + live freshness check".to_owned()
                        }
                        CollectionFileFreshnessState::Modified
                        | CollectionFileFreshnessState::Added => {
                            "live filesystem metadata + snapshot freshness check".to_owned()
                        }
                        CollectionFileFreshnessState::Deleted => {
                            "registry snapshot (missing on disk)".to_owned()
                        }
                    },
                    collection_glob: Some(record.glob.clone()),
                    last_scanned_at: Some(
                        format_unix_seconds_iso(scan.last_scanned_unix_seconds)
                            .unwrap_or_else(|_| "unknown".to_owned()),
                    ),
                    freshness_state: Some(describe_file_freshness_state(file.state).to_owned()),
                    snapshot_size_bytes: file.snapshot.as_ref().map(|snapshot| snapshot.size_bytes),
                    snapshot_modified_at,
                    snapshot_modified_display,
                })
            })
            .collect::<Option<Vec<_>>>()?,
        None => scan
            .files
            .iter()
            .map(|file| LsEntry {
                path: format!("qmd://{collection_name}/{}", file.path.display()),
                size_bytes: file.size_bytes,
                modified_at: format_unix_seconds_iso(file.modified_unix_seconds)
                    .unwrap_or_else(|_| "unknown".to_owned()),
                modified_display: format_unix_seconds_for_ls(file.modified_unix_seconds)
                    .unwrap_or_else(|_| "unknown".to_owned()),
                metadata_source: "registry snapshot".to_owned(),
                collection_glob: Some(record.glob.clone()),
                last_scanned_at: Some(
                    format_unix_seconds_iso(scan.last_scanned_unix_seconds)
                        .unwrap_or_else(|_| "unknown".to_owned()),
                ),
                freshness_state: None,
                snapshot_size_bytes: None,
                snapshot_modified_at: None,
                snapshot_modified_display: None,
            })
            .collect(),
    };
    entries.sort_by(|left, right| left.path.cmp(&right.path));

    Some(entries)
}

pub(crate) fn render_ls_output(entries: &[LsEntry], json: bool) -> Result<String, String> {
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

fn describe_file_freshness_state(state: CollectionFileFreshnessState) -> &'static str {
    match state {
        CollectionFileFreshnessState::InSync => "in sync with snapshot",
        CollectionFileFreshnessState::Modified => "modified since snapshot",
        CollectionFileFreshnessState::Added => "added since snapshot",
        CollectionFileFreshnessState::Deleted => "missing since snapshot",
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub(crate) struct LsEntry {
    pub(crate) path: String,
    pub(crate) size_bytes: u64,
    pub(crate) modified_at: String,
    pub(crate) modified_display: String,
    pub(crate) metadata_source: String,
    pub(crate) collection_glob: Option<String>,
    pub(crate) last_scanned_at: Option<String>,
    pub(crate) freshness_state: Option<String>,
    pub(crate) snapshot_size_bytes: Option<u64>,
    pub(crate) snapshot_modified_at: Option<String>,
    pub(crate) snapshot_modified_display: Option<String>,
}
