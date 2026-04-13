use std::{
    env, fs,
    path::{Path, PathBuf},
    time::SystemTime,
};

use serde::Serialize;
use smart_query_core::{
    CollectionEmbeddingFreshness, CollectionEmbeddingSummary, CollectionFileSummary,
    CollectionFreshnessReport, CollectionRecord, CollectionRegistry, CollectionScanSummary,
    compare_collection_snapshot_to_live, compare_embedding_summary_to_scan, corpus_stats,
};

use crate::{
    cli::StatusArgs,
    formatting::{
        format_timestamp_for_status, format_timestamp_iso, format_unix_seconds_for_status,
        format_unix_seconds_iso, human_size,
    },
    search::extract_markdown_title,
};

use super::corpus::{LoadedCorpus, load_corpus_from, resolve_record_path};

pub(crate) fn run_status(args: StatusArgs) -> Result<(), String> {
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
    let active_collection_record = collection_name
        .as_deref()
        .map(|name| registry.show(name).map_err(|error| error.to_string()))
        .transpose()?;
    let active_collection_freshness = active_collection_record
        .as_ref()
        .and_then(|record| collection_freshness_status(&cwd, record));
    let mut registered_collections = registry
        .list()
        .into_iter()
        .filter(|record| {
            collection_name
                .as_deref()
                .map(|name| record.name == name)
                .unwrap_or(true)
        })
        .map(|record| {
            let owned_freshness = if collection_name.as_deref() == Some(record.name.as_str()) {
                active_collection_freshness.clone()
            } else if collection_name.is_none() {
                collection_freshness_status(&cwd, &record)
            } else {
                None
            };
            build_status_collection(&cwd, &record, owned_freshness.as_ref())
        })
        .collect::<Result<Vec<_>, _>>()?;
    if let Some(record) = active_collection_record
        .as_ref()
        .filter(|record| record.scan.is_none())
    {
        registered_collections = vec![build_live_status_collection(
            record,
            &loaded,
            latest_modified,
        )?];
    }
    let registry = build_status_registry(&registered_collections);
    let index = if let Some(record) = active_collection_record.as_ref() {
        match record.scan.as_ref() {
            Some(scan) => StatusIndex {
                state: describe_collection_snapshot(scan, active_collection_freshness.as_ref()).1,
                storage: "registry metadata in state/collections.json".to_owned(),
                size_display: format!(
                    "{} files / {} lines / {} tracked",
                    scan.document_count,
                    scan.total_lines,
                    human_size(scan.total_size_bytes)
                ),
            },
            None => StatusIndex {
                state: "registered but never updated".to_owned(),
                storage: "registry metadata in state/collections.json".to_owned(),
                size_display: "metadata only (run `smart-query update`)".to_owned(),
            },
        }
    } else {
        StatusIndex {
            state: "direct scan only (no registry snapshot selected)".to_owned(),
            storage: "ephemeral filesystem walk per command".to_owned(),
            size_display: "not built".to_owned(),
        }
    };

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
        registry,
        indexing_mode: "direct-scan registry-backed collection snapshots".to_owned(),
        index,
        models: StatusModels {
            embedding: describe_embedding_model(
                active_collection_record
                    .as_ref()
                    .and_then(|record| record.embedding.as_ref()),
                &registered_collections,
            )?,
            reranking: "not configured".to_owned(),
            generation: "n/a (retrieval-only engine)".to_owned(),
        },
        device: StatusDevice {
            gpu: "not probed".to_owned(),
            devices: vec!["host default".to_owned()],
            vram: "n/a".to_owned(),
            cpu: "host default".to_owned(),
            notes:
                "current runnable slice is a direct lexical scan with no accelerator integration"
                    .to_owned(),
        },
        implemented_commands: vec![
            "query",
            "search",
            "vsearch",
            "get",
            "multi-get",
            "collection",
            "ls",
            "status",
            "update",
            "embed",
            "cleanup",
        ],
        scaffold_commands: vec![],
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

fn describe_embedding_model(
    active_summary: Option<&CollectionEmbeddingSummary>,
    registered_collections: &[StatusCollection],
) -> Result<String, String> {
    if let Some(summary) = active_summary {
        return Ok(format!(
            "{}/{} ({} dims, {} docs, {} chunks, built {})",
            summary.provider,
            summary.model,
            summary.dimensions,
            summary.document_count,
            summary.chunk_count,
            format_unix_seconds_for_status(summary.built_at_unix_seconds)?,
        ));
    }

    let embedded_collections = registered_collections
        .iter()
        .filter(|collection| collection.embedding.is_some())
        .count();
    if embedded_collections == 0 {
        Ok("not configured".to_owned())
    } else {
        Ok(format!(
            "configured for {embedded_collections} registered collection(s)"
        ))
    }
}

pub(crate) fn build_status_collection(
    repo_root: &Path,
    record: &CollectionRecord,
    freshness: Option<&CollectionFreshnessStatus>,
) -> Result<StatusCollection, String> {
    let root = resolve_record_path(repo_root, &record.root);
    let display_root = resolve_record_path(repo_root, &record.display_root);
    let scan = record.scan.as_ref();
    let latest_modified_at = scan
        .and_then(|scan| scan.latest_modified_unix_seconds)
        .map(format_unix_seconds_iso)
        .transpose()?;
    let latest_modified_display = scan
        .and_then(|scan| scan.latest_modified_unix_seconds)
        .map(format_unix_seconds_for_status)
        .transpose()?;
    let last_scanned_at = scan
        .map(|scan| format_unix_seconds_iso(scan.last_scanned_unix_seconds))
        .transpose()?;
    let last_scanned_display = scan
        .map(|scan| format_unix_seconds_for_status(scan.last_scanned_unix_seconds))
        .transpose()?;
    let embedding_lifecycle_state =
        describe_embedding_lifecycle_state(record.embedding.as_ref(), scan);
    let lifecycle_state = match scan {
        Some(scan) => {
            let mut details = Vec::new();
            if let Some(status) = freshness {
                details.push(describe_collection_freshness_status(status));
            }
            if let Some(embedding_state) = embedding_lifecycle_state.as_ref() {
                details.push(format!("embedding {embedding_state}"));
            }

            format!(
                "last updated {}{}",
                format_unix_seconds_for_status(scan.last_scanned_unix_seconds)?,
                if details.is_empty() {
                    String::new()
                } else {
                    format!(" ({})", details.join("; "))
                }
            )
        }
        None => "registered (never updated)".to_owned(),
    };
    let (health, index_state) = match scan {
        Some(scan) => describe_collection_snapshot(scan, freshness),
        None => ("update required".to_owned(), "not built".to_owned()),
    };
    let freshness_error = freshness.and_then(|status| match status {
        CollectionFreshnessStatus::Report(_) => None,
        CollectionFreshnessStatus::Error(error) => Some(error.clone()),
    });

    Ok(StatusCollection {
        name: record.name.clone(),
        root,
        display_root,
        glob: record.glob.clone(),
        embedding: record.embedding.clone(),
        qmd_uri_prefix: format!("qmd://{}/", record.name),
        document_count: scan.map(|scan| scan.document_count).unwrap_or(0),
        total_lines: scan.map(|scan| scan.total_lines).unwrap_or(0),
        total_size_bytes: scan.map(|scan| scan.total_size_bytes).unwrap_or(0),
        latest_modified_at,
        latest_modified_display,
        last_scanned_at,
        last_scanned_display,
        health,
        index_state,
        lifecycle_state,
        update_command: format!("smart-query update {}", record.name),
        metadata_source: if let Some(status) = freshness {
            match status {
                CollectionFreshnessStatus::Report(_) => {
                    "registry snapshot + live freshness check".to_owned()
                }
                CollectionFreshnessStatus::Error(_) => {
                    "registry snapshot (live freshness check failed)".to_owned()
                }
            }
        } else if scan.is_some() {
            "registry snapshot".to_owned()
        } else {
            "registry metadata only".to_owned()
        },
        freshness: freshness.and_then(|status| match status {
            CollectionFreshnessStatus::Report(report) => {
                Some(build_status_collection_freshness(report))
            }
            CollectionFreshnessStatus::Error(_) => None,
        }),
        freshness_error,
        files: scan
            .map(|scan| build_status_collection_files(&scan.files, &record.name))
            .transpose()?
            .unwrap_or_default(),
    })
}

fn build_live_status_collection(
    record: &CollectionRecord,
    loaded: &LoadedCorpus,
    latest_modified: Option<SystemTime>,
) -> Result<StatusCollection, String> {
    let stats = corpus_stats(&loaded.documents);
    let live_file_summaries = build_live_collection_file_summaries(loaded)?;
    let scanned_at = SystemTime::now();

    Ok(StatusCollection {
        name: record.name.clone(),
        root: loaded.corpus_root.clone(),
        display_root: loaded
            .collection
            .as_ref()
            .map(|collection| collection.display_root.clone())
            .unwrap_or_else(|| PathBuf::from(".")),
        glob: record.glob.clone(),
        embedding: record.embedding.clone(),
        qmd_uri_prefix: format!("qmd://{}/", record.name),
        document_count: stats.document_count,
        total_lines: stats.total_lines,
        total_size_bytes: live_file_summaries.iter().map(|file| file.size_bytes).sum(),
        latest_modified_at: latest_modified.map(format_timestamp_iso).transpose()?,
        latest_modified_display: latest_modified
            .map(format_timestamp_for_status)
            .transpose()?,
        last_scanned_at: Some(format_timestamp_iso(scanned_at)?),
        last_scanned_display: Some(format_timestamp_for_status(scanned_at)?),
        health: "live scan only".to_owned(),
        index_state: "metadata snapshot not saved yet".to_owned(),
        lifecycle_state:
            "loaded from collection root for this run (run `smart-query update` to persist)"
                .to_owned(),
        update_command: format!("smart-query update {}", record.name),
        metadata_source: "live filesystem scan".to_owned(),
        freshness: None,
        freshness_error: None,
        files: build_status_collection_files(&live_file_summaries, &record.name)?,
    })
}

fn describe_collection_snapshot(
    scan: &CollectionScanSummary,
    freshness: Option<&CollectionFreshnessStatus>,
) -> (String, String) {
    if scan.document_count == 0 {
        (
            "empty snapshot".to_owned(),
            "metadata snapshot only".to_owned(),
        )
    } else if scan.files.len() != scan.document_count {
        (
            format!(
                "snapshot incomplete ({} of {} file records)",
                scan.files.len(),
                scan.document_count
            ),
            "metadata snapshot incomplete".to_owned(),
        )
    } else if let Some(status) = freshness {
        match status {
            CollectionFreshnessStatus::Report(report) => {
                if report.is_in_sync() {
                    (
                        "snapshot ready".to_owned(),
                        "metadata snapshot current".to_owned(),
                    )
                } else {
                    (
                        format!(
                            "snapshot drift detected ({})",
                            format_collection_drift_counts(report)
                        ),
                        "metadata snapshot stale".to_owned(),
                    )
                }
            }
            CollectionFreshnessStatus::Error(error) => (
                format!("snapshot live check failed ({error})"),
                "metadata snapshot unchecked".to_owned(),
            ),
        }
    } else {
        (
            "snapshot ready".to_owned(),
            "metadata snapshot only".to_owned(),
        )
    }
}

fn build_status_collection_freshness(
    report: &CollectionFreshnessReport,
) -> StatusCollectionFreshness {
    StatusCollectionFreshness {
        state: describe_collection_freshness_state(report),
        unchanged_files: report.unchanged_files,
        modified_files: report.modified_files,
        added_files: report.added_files,
        deleted_files: report.deleted_files,
    }
}

fn describe_collection_freshness_state(report: &CollectionFreshnessReport) -> String {
    if report.is_in_sync() {
        "snapshot matches live filesystem".to_owned()
    } else {
        format!(
            "drift detected ({})",
            format_collection_drift_counts(report)
        )
    }
}

fn describe_collection_freshness_status(status: &CollectionFreshnessStatus) -> String {
    match status {
        CollectionFreshnessStatus::Report(report) => describe_collection_freshness_state(report),
        CollectionFreshnessStatus::Error(error) => {
            format!("live freshness check failed: {error}")
        }
    }
}

fn describe_embedding_lifecycle_state(
    summary: Option<&CollectionEmbeddingSummary>,
    scan: Option<&CollectionScanSummary>,
) -> Option<String> {
    let summary = summary?;
    let scan = scan?;

    Some(match compare_embedding_summary_to_scan(summary, scan) {
        Some(CollectionEmbeddingFreshness::Current) => "current for latest snapshot".to_owned(),
        Some(CollectionEmbeddingFreshness::Stale) => "stale vs latest snapshot".to_owned(),
        None => "freshness unknown (built before snapshot metadata)".to_owned(),
    })
}

pub(crate) fn collection_freshness_status(
    repo_root: &Path,
    record: &CollectionRecord,
) -> Option<CollectionFreshnessStatus> {
    record.scan.as_ref()?;

    Some(
        match compare_collection_snapshot_to_live(repo_root, record) {
            Ok(Some(report)) => CollectionFreshnessStatus::Report(report),
            Ok(None) => return None,
            Err(error) => CollectionFreshnessStatus::Error(error.to_string()),
        },
    )
}

fn format_collection_drift_counts(report: &CollectionFreshnessReport) -> String {
    let mut parts = Vec::new();

    if report.modified_files > 0 {
        parts.push(format!("{} modified", report.modified_files));
    }
    if report.added_files > 0 {
        parts.push(format!("{} added", report.added_files));
    }
    if report.deleted_files > 0 {
        parts.push(format!("{} deleted", report.deleted_files));
    }

    if parts.is_empty() {
        format!("{} unchanged", report.unchanged_files)
    } else {
        parts.join(", ")
    }
}

fn build_status_collection_files(
    files: &[CollectionFileSummary],
    collection_name: &str,
) -> Result<Vec<StatusCollectionFile>, String> {
    files
        .iter()
        .map(|file| {
            Ok(StatusCollectionFile {
                path: format!("qmd://{collection_name}/{}", file.path.display()),
                size_bytes: file.size_bytes,
                line_count: file.line_count,
                modified_at: format_unix_seconds_iso(file.modified_unix_seconds)?,
                modified_display: format_unix_seconds_for_status(file.modified_unix_seconds)?,
                title: file.title.clone(),
            })
        })
        .collect()
}

fn build_live_collection_file_summaries(
    loaded: &LoadedCorpus,
) -> Result<Vec<CollectionFileSummary>, String> {
    let mut files = loaded
        .documents
        .iter()
        .map(|document| {
            let path = loaded.corpus_root.join(document.collection_path());
            let metadata = fs::metadata(&path)
                .map_err(|error| format!("failed to read file metadata for {:?}: {error}", path))?;
            let modified = metadata
                .modified()
                .map_err(|error| format!("failed to read modified time for {:?}: {error}", path))?;

            Ok(CollectionFileSummary {
                path: document.collection_path().to_path_buf(),
                size_bytes: metadata.len(),
                line_count: document.line_count(),
                modified_unix_seconds: modified
                    .duration_since(std::time::UNIX_EPOCH)
                    .map_err(|error| {
                        format!("failed to convert modified time for {:?}: {error}", path)
                    })?
                    .as_secs(),
                title: extract_markdown_title(document.text()),
            })
        })
        .collect::<Result<Vec<_>, String>>()?;
    files.sort_by(|left, right| left.path.cmp(&right.path));
    Ok(files)
}

pub(crate) fn build_status_registry(registered_collections: &[StatusCollection]) -> StatusRegistry {
    let mut registry = StatusRegistry {
        state: String::new(),
        registered_collections: registered_collections.len(),
        snapshot_backed_collections: 0,
        metadata_only_collections: 0,
        live_scan_only_collections: 0,
        tracked_files: 0,
        tracked_lines: 0,
        tracked_size_bytes: 0,
        health: StatusRegistryHealth {
            current_snapshots: 0,
            stale_snapshots: 0,
            unchecked_snapshots: 0,
            incomplete_snapshots: 0,
            snapshot_only_collections: 0,
            unchanged_files: 0,
            modified_files: 0,
            added_files: 0,
            deleted_files: 0,
        },
    };

    for collection in registered_collections {
        registry.tracked_files += collection.files.len();
        registry.tracked_lines += collection.total_lines;
        registry.tracked_size_bytes += collection.total_size_bytes;

        match collection.metadata_source.as_str() {
            "registry metadata only" => registry.metadata_only_collections += 1,
            "live filesystem scan" => registry.live_scan_only_collections += 1,
            source if source.starts_with("registry snapshot") => {
                registry.snapshot_backed_collections += 1
            }
            _ => {}
        }

        if let Some(freshness) = collection.freshness.as_ref() {
            if freshness.modified_files == 0
                && freshness.added_files == 0
                && freshness.deleted_files == 0
            {
                registry.health.current_snapshots += 1;
            } else {
                registry.health.stale_snapshots += 1;
            }
            registry.health.unchanged_files += freshness.unchanged_files;
            registry.health.modified_files += freshness.modified_files;
            registry.health.added_files += freshness.added_files;
            registry.health.deleted_files += freshness.deleted_files;
            continue;
        }

        if collection.freshness_error.is_some() {
            registry.health.unchecked_snapshots += 1;
            continue;
        }

        match collection.index_state.as_str() {
            "metadata snapshot current" => registry.health.current_snapshots += 1,
            "metadata snapshot stale" => registry.health.stale_snapshots += 1,
            "metadata snapshot unchecked" => registry.health.unchecked_snapshots += 1,
            "metadata snapshot incomplete" => registry.health.incomplete_snapshots += 1,
            "metadata snapshot only" => registry.health.snapshot_only_collections += 1,
            _ => {}
        }
    }

    registry.state = describe_status_registry_state(&registry);
    registry
}

fn describe_status_registry_state(registry: &StatusRegistry) -> String {
    if registry.registered_collections == 0 {
        "no registered collections".to_owned()
    } else if registry.health.unchecked_snapshots > 0 || registry.health.incomplete_snapshots > 0 {
        "attention required".to_owned()
    } else if registry.health.stale_snapshots > 0 {
        "drift detected".to_owned()
    } else if registry.snapshot_backed_collections == 0 && registry.metadata_only_collections > 0 {
        "update required".to_owned()
    } else if registry.metadata_only_collections > 0
        || registry.live_scan_only_collections > 0
        || registry.health.snapshot_only_collections > 0
    {
        "partial snapshot coverage".to_owned()
    } else {
        "healthy".to_owned()
    }
}

pub(crate) fn render_status_output(status: &StatusOutput, json: bool) -> Result<String, String> {
    if json {
        serde_json::to_string_pretty(status).map_err(|error| error.to_string())
    } else {
        let registry_coverage = [
            format!("{} registered", status.registry.registered_collections),
            format!(
                "{} snapshot-backed",
                status.registry.snapshot_backed_collections
            ),
            format!(
                "{} metadata-only",
                status.registry.metadata_only_collections
            ),
            format!(
                "{} live-scan-only",
                status.registry.live_scan_only_collections
            ),
        ]
        .join(", ");
        let registry_snapshots = [
            format!("{} current", status.registry.health.current_snapshots),
            format!("{} stale", status.registry.health.stale_snapshots),
            format!("{} unchecked", status.registry.health.unchecked_snapshots),
            format!("{} incomplete", status.registry.health.incomplete_snapshots),
            format!(
                "{} snapshot-only",
                status.registry.health.snapshot_only_collections
            ),
        ]
        .join(", ");
        let registry_drift = [
            format!("{} unchanged", status.registry.health.unchanged_files),
            format!("{} modified", status.registry.health.modified_files),
            format!("{} added", status.registry.health.added_files),
            format!("{} deleted", status.registry.health.deleted_files),
        ]
        .join(", ");
        let collection_section = if status.registered_collections.is_empty() {
            "Collections\n  None registered".to_owned()
        } else {
            let lines = status
                .registered_collections
                .iter()
                .map(|collection| {
                    let mut lines = vec![
                        format!("  {} ({})", collection.name, collection.qmd_uri_prefix),
                        format!("    Root:     {}", collection.root.display()),
                        format!("    Display:  {}", collection.display_root.display()),
                        format!("    Pattern:  {}", collection.glob),
                        format!("    Files:    {}", collection.document_count),
                        format!("    Lines:    {}", collection.total_lines),
                        format!("    Bytes:    {}", human_size(collection.total_size_bytes)),
                        format!(
                            "    Updated:  {}",
                            collection
                                .latest_modified_display
                                .as_deref()
                                .unwrap_or("unknown")
                        ),
                        format!(
                            "    Scanned:  {}",
                            collection
                                .last_scanned_display
                                .as_deref()
                                .unwrap_or("unknown")
                        ),
                        format!("    Health:   {}", collection.health),
                        format!("    Index:    {}", collection.index_state),
                        format!("    State:    {}", collection.lifecycle_state),
                    ];
                    if let Some(freshness) = collection.freshness.as_ref() {
                        lines.push(format!("    Freshness: {}", freshness.state));
                    }
                    if let Some(freshness_error) = collection.freshness_error.as_deref() {
                        lines.push(format!(
                            "    Freshness: live check failed ({freshness_error})"
                        ));
                    }
                    if let Some(embedding) = collection.embedding.as_ref() {
                        lines.push(format!(
                            "    Embedding: {}/{} ({} dims, {} chunks, built {})",
                            embedding.provider,
                            embedding.model,
                            embedding.dimensions,
                            embedding.chunk_count,
                            format_unix_seconds_for_status(embedding.built_at_unix_seconds)?,
                        ));
                    }
                    lines.extend([
                        format!("    Refresh:  {}", collection.update_command),
                        format!("    Source:   {}", collection.metadata_source),
                        format!("    Metadata: {} file snapshot(s)", collection.files.len()),
                    ]);
                    Ok::<Vec<String>, String>(lines)
                })
                .collect::<Result<Vec<_>, _>>()?
                .into_iter()
                .flatten()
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
            "Registry".to_owned(),
            format!("  State:     {}", status.registry.state),
            format!("  Coverage:  {registry_coverage}"),
            format!("  Snapshots: {registry_snapshots}"),
            format!("  Drift:     {registry_drift}"),
            format!(
                "  Tracked:   {} files / {} lines / {}",
                status.registry.tracked_files,
                status.registry.tracked_lines,
                human_size(status.registry.tracked_size_bytes)
            ),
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

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub(crate) struct StatusCollection {
    pub(crate) name: String,
    pub(crate) root: PathBuf,
    pub(crate) display_root: PathBuf,
    pub(crate) glob: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub(crate) embedding: Option<CollectionEmbeddingSummary>,
    pub(crate) qmd_uri_prefix: String,
    pub(crate) document_count: usize,
    pub(crate) total_lines: usize,
    pub(crate) total_size_bytes: u64,
    pub(crate) latest_modified_at: Option<String>,
    pub(crate) latest_modified_display: Option<String>,
    pub(crate) last_scanned_at: Option<String>,
    pub(crate) last_scanned_display: Option<String>,
    pub(crate) health: String,
    pub(crate) index_state: String,
    pub(crate) lifecycle_state: String,
    pub(crate) update_command: String,
    pub(crate) metadata_source: String,
    pub(crate) freshness: Option<StatusCollectionFreshness>,
    pub(crate) freshness_error: Option<String>,
    pub(crate) files: Vec<StatusCollectionFile>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub(crate) struct StatusCollectionFreshness {
    pub(crate) state: String,
    pub(crate) unchanged_files: usize,
    pub(crate) modified_files: usize,
    pub(crate) added_files: usize,
    pub(crate) deleted_files: usize,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub(crate) enum CollectionFreshnessStatus {
    Report(CollectionFreshnessReport),
    Error(String),
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub(crate) struct StatusCollectionFile {
    pub(crate) path: String,
    pub(crate) size_bytes: u64,
    pub(crate) line_count: usize,
    pub(crate) modified_at: String,
    pub(crate) modified_display: String,
    pub(crate) title: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub(crate) struct StatusIndex {
    pub(crate) state: String,
    pub(crate) storage: String,
    pub(crate) size_display: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub(crate) struct StatusModels {
    pub(crate) embedding: String,
    pub(crate) reranking: String,
    pub(crate) generation: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub(crate) struct StatusDevice {
    pub(crate) gpu: String,
    pub(crate) devices: Vec<String>,
    pub(crate) vram: String,
    pub(crate) cpu: String,
    pub(crate) notes: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub(crate) struct StatusRegistry {
    pub(crate) state: String,
    pub(crate) registered_collections: usize,
    pub(crate) snapshot_backed_collections: usize,
    pub(crate) metadata_only_collections: usize,
    pub(crate) live_scan_only_collections: usize,
    pub(crate) tracked_files: usize,
    pub(crate) tracked_lines: usize,
    pub(crate) tracked_size_bytes: u64,
    pub(crate) health: StatusRegistryHealth,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub(crate) struct StatusRegistryHealth {
    pub(crate) current_snapshots: usize,
    pub(crate) stale_snapshots: usize,
    pub(crate) unchecked_snapshots: usize,
    pub(crate) incomplete_snapshots: usize,
    pub(crate) snapshot_only_collections: usize,
    pub(crate) unchanged_files: usize,
    pub(crate) modified_files: usize,
    pub(crate) added_files: usize,
    pub(crate) deleted_files: usize,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub(crate) struct StatusOutput {
    pub(crate) corpus_root: PathBuf,
    pub(crate) collection: Option<String>,
    pub(crate) collection_root: Option<PathBuf>,
    pub(crate) display_root: Option<PathBuf>,
    pub(crate) qmd_uri_prefix: Option<String>,
    pub(crate) document_count: usize,
    pub(crate) total_lines: usize,
    pub(crate) latest_modified_at: Option<String>,
    pub(crate) latest_modified_display: Option<String>,
    pub(crate) registry: StatusRegistry,
    pub(crate) indexing_mode: String,
    pub(crate) index: StatusIndex,
    pub(crate) models: StatusModels,
    pub(crate) device: StatusDevice,
    pub(crate) implemented_commands: Vec<&'static str>,
    pub(crate) scaffold_commands: Vec<&'static str>,
    pub(crate) registered_collections: Vec<StatusCollection>,
}
