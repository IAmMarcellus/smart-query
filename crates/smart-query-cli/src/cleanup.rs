use std::{
    collections::{BTreeMap, BTreeSet},
    env, fs,
    path::{Path, PathBuf},
};

use serde::Serialize;
use smart_query_core::{
    CollectionEmbeddingState, CollectionEmbeddingSummary, CollectionRecord, CollectionRegistry,
    EMBEDDING_CHUNKING_STRATEGY, EMBEDDING_STATE_DIR, EMBEDDING_STATE_VERSION,
    compare_embedding_summary_to_scan, embedding_state_path, load_collection_embedding_state,
};

use crate::{cli::CleanupArgs, corpus::resolve_record_path};

pub(crate) fn run_cleanup(args: CleanupArgs) -> Result<(), String> {
    let cwd = env::current_dir().map_err(|error| error.to_string())?;
    let output = run_cleanup_from(&cwd, args)?;
    println!("{output}");
    Ok(())
}

fn run_cleanup_from(repo_root: &Path, args: CleanupArgs) -> Result<String, String> {
    let mut registry = CollectionRegistry::load(repo_root).map_err(|error| error.to_string())?;
    let plan = plan_cleanup(repo_root, &registry, args.collection.as_deref())?;

    if args.apply {
        apply_cleanup(&mut registry, &plan).map_err(|error| error.to_string())?;
    }

    render_cleanup_output(repo_root, &plan, args.apply, args.json)
}

#[derive(Debug)]
struct CleanupPlan {
    scope: CleanupScope,
    registry_repairs: Vec<CleanupRegistryRepair>,
    state_file_removals: Vec<CleanupStateFileRemoval>,
}

#[derive(Debug, Clone)]
struct CleanupScope {
    collection: Option<String>,
    canonical_state_path: Option<PathBuf>,
    summary_state_paths: BTreeSet<PathBuf>,
}

#[derive(Debug)]
struct CleanupRegistryRepair {
    collection: String,
    state_path: PathBuf,
    reason: String,
}

#[derive(Debug, Clone)]
struct InvalidSummaryContext {
    collection: String,
    reason: String,
}

#[derive(Debug)]
struct CleanupStateFileRemoval {
    path: PathBuf,
    collection: Option<String>,
    reason: String,
}

#[derive(Debug, Serialize)]
struct CleanupOutput {
    dry_run: bool,
    scope: String,
    summary: CleanupSummary,
    registry_repairs: Vec<CleanupRegistryRepairOutput>,
    state_file_removals: Vec<CleanupStateFileRemovalOutput>,
}

#[derive(Debug, Serialize)]
struct CleanupSummary {
    registry_repairs: usize,
    state_file_removals: usize,
    total_actions: usize,
}

#[derive(Debug, Serialize)]
struct CleanupRegistryRepairOutput {
    collection: String,
    action: &'static str,
    state_path: String,
    reason: String,
}

#[derive(Debug, Serialize)]
struct CleanupStateFileRemovalOutput {
    path: String,
    action: &'static str,
    collection: Option<String>,
    reason: String,
}

fn plan_cleanup(
    repo_root: &Path,
    registry: &CollectionRegistry,
    collection: Option<&str>,
) -> Result<CleanupPlan, String> {
    let scope = build_scope(repo_root, registry, collection)?;
    let records = registry.list();
    let mut referenced_paths = BTreeSet::new();
    let mut invalid_summary_contexts = BTreeMap::new();
    let mut registry_repairs = Vec::new();

    for record in &records {
        let in_scope = scope
            .collection
            .as_ref()
            .is_none_or(|name| name == &record.name);
        let Some(summary) = record.embedding.as_ref() else {
            continue;
        };

        let state_path = resolve_record_path(repo_root, &summary.state_path);
        if let Some(reason) = evaluate_embedding_summary(repo_root, record, summary, &state_path) {
            if in_scope {
                invalid_summary_contexts.insert(
                    state_path.clone(),
                    InvalidSummaryContext {
                        collection: record.name.clone(),
                        reason: reason.clone(),
                    },
                );
                registry_repairs.push(CleanupRegistryRepair {
                    collection: record.name.clone(),
                    state_path,
                    reason,
                });
            }
        } else {
            referenced_paths.insert(state_path);
        }
    }

    let mut state_file_removals = Vec::new();
    for state_path in list_embedding_state_files(repo_root)? {
        if referenced_paths.contains(&state_path) {
            continue;
        }

        let loaded_state = load_collection_embedding_state(&state_path);
        let state_collection = loaded_state
            .as_ref()
            .ok()
            .and_then(|state| state.as_ref())
            .map(|state| state.collection.as_str());
        let canonical_for_other_collection = scope.collection.as_ref().is_some_and(|collection| {
            is_canonical_state_path_for_other_collection(
                repo_root,
                registry,
                collection,
                &state_path,
            )
        });
        if !scope.includes_file(
            &state_path,
            state_collection,
            canonical_for_other_collection,
        ) {
            continue;
        }

        match loaded_state {
            Ok(Some(state)) => {
                let invalid_summary_context = invalid_summary_contexts.get(&state_path);
                let inferred_collection = invalid_summary_context
                    .map(|context| context.collection.clone())
                    .or_else(|| {
                        (scope.collection.as_deref() == Some(state.collection.as_str())
                            && !canonical_for_other_collection)
                            .then(|| state.collection.clone())
                    })
                    .or_else(|| {
                        infer_registry_collection_for_state_path(repo_root, registry, &state_path)
                    })
                    .or_else(|| Some(state.collection.clone()));
                if let Some(reason) = classify_unreferenced_state(
                    repo_root,
                    registry,
                    &state_path,
                    &state,
                    invalid_summary_context,
                    scope.collection.as_deref(),
                    canonical_for_other_collection,
                ) {
                    state_file_removals.push(CleanupStateFileRemoval {
                        path: state_path,
                        collection: inferred_collection,
                        reason,
                    });
                }
            }
            Ok(None) => {}
            Err(error) => {
                let invalid_summary_context = invalid_summary_contexts.get(&state_path);
                let inferred_collection = invalid_summary_context
                    .map(|context| context.collection.clone())
                    .or_else(|| {
                        infer_registry_collection_for_state_path(repo_root, registry, &state_path)
                    });
                state_file_removals.push(CleanupStateFileRemoval {
                    path: state_path,
                    collection: inferred_collection,
                    reason: invalid_summary_context
                        .map(|context| {
                            format!(
                                "embedding state is no longer trusted by collection `{}` ({})",
                                context.collection, context.reason
                            )
                        })
                        .unwrap_or_else(|| format!("invalid persisted embedding state ({error})")),
                });
            }
        }
    }

    Ok(CleanupPlan {
        scope,
        registry_repairs,
        state_file_removals,
    })
}

fn build_scope(
    repo_root: &Path,
    registry: &CollectionRegistry,
    collection: Option<&str>,
) -> Result<CleanupScope, String> {
    let Some(collection) = collection else {
        return Ok(CleanupScope {
            collection: None,
            canonical_state_path: None,
            summary_state_paths: BTreeSet::new(),
        });
    };

    let record = registry
        .show(collection)
        .map_err(|error| error.to_string())?;
    let canonical_state_path = embedding_state_path(repo_root, collection);
    let mut summary_state_paths = BTreeSet::new();
    if let Some(summary) = record.embedding.as_ref() {
        summary_state_paths.insert(resolve_record_path(repo_root, &summary.state_path));
    }

    Ok(CleanupScope {
        collection: Some(collection.to_owned()),
        canonical_state_path: Some(canonical_state_path),
        summary_state_paths,
    })
}

impl CleanupScope {
    fn label(&self) -> String {
        self.collection
            .clone()
            .unwrap_or_else(|| "all collections".to_owned())
    }

    fn includes_file(
        &self,
        path: &Path,
        state_collection: Option<&str>,
        canonical_for_other_collection: bool,
    ) -> bool {
        match self.collection.as_deref() {
            None => true,
            Some(collection) => {
                self.canonical_state_path
                    .as_ref()
                    .is_some_and(|candidate| candidate == path)
                    || self.summary_state_paths.contains(path)
                    || (!canonical_for_other_collection && state_collection == Some(collection))
            }
        }
    }
}

fn is_canonical_state_path_for_other_collection(
    repo_root: &Path,
    registry: &CollectionRegistry,
    scoped_collection: &str,
    state_path: &Path,
) -> bool {
    registry.list().into_iter().any(|record| {
        if record.name == scoped_collection {
            return false;
        }

        let canonical_state_path = embedding_state_path(repo_root, &record.name);
        canonical_state_path == state_path
    })
}

fn evaluate_embedding_summary(
    repo_root: &Path,
    record: &CollectionRecord,
    summary: &CollectionEmbeddingSummary,
    state_path: &Path,
) -> Option<String> {
    let Some(scan) = record.scan.as_ref() else {
        return Some(
            "collection has no persisted scan snapshot to verify embedding freshness".to_owned(),
        );
    };

    match compare_embedding_summary_to_scan(summary, scan) {
        Some(smart_query_core::CollectionEmbeddingFreshness::Current) => {}
        Some(smart_query_core::CollectionEmbeddingFreshness::Stale) => {
            return Some(
                "embedding summary is stale versus the persisted collection snapshot".to_owned(),
            );
        }
        None => {
            return Some(
                "embedding summary freshness is unknown because its source snapshot is missing"
                    .to_owned(),
            );
        }
    }

    let state = match load_collection_embedding_state(state_path) {
        Ok(Some(state)) => state,
        Ok(None) => {
            return Some(format!(
                "embedding summary points to missing state file `{}`",
                display_path(repo_root, state_path)
            ));
        }
        Err(error) => {
            return Some(format!(
                "embedding summary points to unreadable state file `{}` ({error})",
                display_path(repo_root, state_path)
            ));
        }
    };

    validate_state_against_record(record, summary, &state)
}

fn validate_state_against_record(
    record: &CollectionRecord,
    summary: &CollectionEmbeddingSummary,
    state: &CollectionEmbeddingState,
) -> Option<String> {
    if state.version != EMBEDDING_STATE_VERSION {
        return Some(format!(
            "embedding state version {} does not match supported version {}",
            state.version, EMBEDDING_STATE_VERSION
        ));
    }
    if state.collection != record.name {
        return Some(format!(
            "embedding state belongs to collection `{}` instead of `{}`",
            state.collection, record.name
        ));
    }
    if state.provider != summary.provider
        || state.model != summary.model
        || state.dimensions != summary.dimensions
    {
        return Some(
            "embedding summary metadata does not match the persisted embedding state".to_owned(),
        );
    }
    if state.chunking_strategy != EMBEDDING_CHUNKING_STRATEGY {
        return Some(format!(
            "embedding state chunking strategy `{}` is unsupported",
            state.chunking_strategy
        ));
    }
    if state.source_root != record.root
        || state.display_root != record.display_root
        || state.glob != record.glob
    {
        return Some(
            "embedding state source settings no longer match the registered collection".to_owned(),
        );
    }

    let Some(state_snapshot) = state.source_snapshot.as_ref() else {
        return Some("persisted embedding state is missing source snapshot metadata".to_owned());
    };
    if summary.source_snapshot.as_ref() != Some(state_snapshot) {
        return Some(
            "embedding summary and persisted embedding state disagree about the source snapshot"
                .to_owned(),
        );
    }

    let document_count = state.documents.len();
    let chunk_count = state
        .documents
        .iter()
        .map(|document| document.chunks.len())
        .sum::<usize>();
    if summary.document_count != document_count || summary.chunk_count != chunk_count {
        return Some(
            "embedding summary counts do not match the persisted embedding state".to_owned(),
        );
    }

    None
}

fn classify_unreferenced_state(
    repo_root: &Path,
    registry: &CollectionRegistry,
    state_path: &Path,
    state: &CollectionEmbeddingState,
    invalid_summary_context: Option<&InvalidSummaryContext>,
    scoped_collection: Option<&str>,
    canonical_for_other_collection: bool,
) -> Option<String> {
    if let Some(context) = invalid_summary_context {
        return Some(format!(
            "embedding state is no longer trusted by collection `{}` ({})",
            context.collection, context.reason
        ));
    }

    if scoped_collection == Some(state.collection.as_str()) && !canonical_for_other_collection {
        if let Ok(record) = registry.show(&state.collection) {
            return match record.embedding {
                None => Some(format!(
                    "embedding state is unreferenced because collection `{}` has no current embedding summary",
                    state.collection
                )),
                Some(summary) => {
                    let current_state_path = resolve_record_path(repo_root, &summary.state_path);
                    if current_state_path != state_path {
                        Some(format!(
                            "embedding state is unreferenced because collection `{}` now points to `{}`",
                            state.collection,
                            display_path(repo_root, &current_state_path)
                        ))
                    } else {
                        Some(format!(
                            "embedding state is no longer trusted by collection `{}`",
                            state.collection
                        ))
                    }
                }
            };
        }
    }

    if let Some(path_collection) =
        infer_registry_collection_for_state_path(repo_root, registry, state_path)
            .filter(|collection| collection != &state.collection)
    {
        return Some(format!(
            "embedding state is no longer trusted by collection `{}` (embedding state belongs to collection `{}` instead of `{}`)",
            path_collection, state.collection, path_collection
        ));
    }

    let owner = registry.show(&state.collection).ok();
    match owner {
        None => Some(format!(
            "embedding state belongs to removed collection `{}`",
            state.collection
        )),
        Some(record) => match record.embedding {
            None => Some(format!(
                "embedding state is unreferenced because collection `{}` has no current embedding summary",
                state.collection
            )),
            Some(summary) => {
                let current_state_path = resolve_record_path(repo_root, &summary.state_path);
                if current_state_path != state_path {
                    Some(format!(
                        "embedding state is unreferenced because collection `{}` now points to `{}`",
                        state.collection,
                        display_path(repo_root, &current_state_path)
                    ))
                } else {
                    Some(format!(
                        "embedding state is no longer trusted by collection `{}`",
                        state.collection
                    ))
                }
            }
        },
    }
}

fn infer_registry_collection_for_state_path(
    repo_root: &Path,
    registry: &CollectionRegistry,
    state_path: &Path,
) -> Option<String> {
    registry.list().into_iter().find_map(|record| {
        let canonical_state_path = embedding_state_path(repo_root, &record.name);
        if canonical_state_path == state_path {
            return Some(record.name);
        }

        record.embedding.as_ref().and_then(|summary| {
            let summary_state_path = resolve_record_path(repo_root, &summary.state_path);
            (summary_state_path == state_path).then(|| record.name.clone())
        })
    })
}

fn list_embedding_state_files(repo_root: &Path) -> Result<Vec<PathBuf>, String> {
    let state_dir = repo_root.join(EMBEDDING_STATE_DIR);
    if !state_dir.exists() {
        return Ok(Vec::new());
    }

    let mut files = fs::read_dir(&state_dir)
        .map_err(|error| {
            format!(
                "failed to read embedding state directory {:?}: {error}",
                state_dir
            )
        })?
        .filter_map(|entry| entry.ok().map(|entry| entry.path()))
        .filter(|path| path.extension().is_some_and(|ext| ext == "json"))
        .collect::<Vec<_>>();
    files.sort();
    Ok(files)
}

fn apply_cleanup(
    registry: &mut CollectionRegistry,
    plan: &CleanupPlan,
) -> smart_query_core::Result<()> {
    let mut registry_changed = false;
    for repair in &plan.registry_repairs {
        registry.set_embedding_summary(&repair.collection, None)?;
        registry_changed = true;
    }
    if registry_changed {
        registry.save()?;
    }

    for removal in &plan.state_file_removals {
        if removal.path.exists() {
            fs::remove_file(&removal.path).map_err(|source| {
                smart_query_core::SmartQueryError::Io {
                    path: removal.path.clone(),
                    source,
                }
            })?;
        }
    }

    Ok(())
}

fn render_cleanup_output(
    repo_root: &Path,
    plan: &CleanupPlan,
    apply: bool,
    json: bool,
) -> Result<String, String> {
    let output = CleanupOutput {
        dry_run: !apply,
        scope: plan.scope.label(),
        summary: CleanupSummary {
            registry_repairs: plan.registry_repairs.len(),
            state_file_removals: plan.state_file_removals.len(),
            total_actions: plan.registry_repairs.len() + plan.state_file_removals.len(),
        },
        registry_repairs: plan
            .registry_repairs
            .iter()
            .map(|repair| CleanupRegistryRepairOutput {
                collection: repair.collection.clone(),
                action: "clear_embedding_summary",
                state_path: display_path(repo_root, &repair.state_path),
                reason: repair.reason.clone(),
            })
            .collect(),
        state_file_removals: plan
            .state_file_removals
            .iter()
            .map(|removal| CleanupStateFileRemovalOutput {
                path: display_path(repo_root, &removal.path),
                action: "remove_state_file",
                collection: removal.collection.clone(),
                reason: removal.reason.clone(),
            })
            .collect(),
    };

    if json {
        return serde_json::to_string_pretty(&output).map_err(|error| error.to_string());
    }

    Ok(render_cleanup_human(&output))
}

fn render_cleanup_human(output: &CleanupOutput) -> String {
    let mut lines = vec![format!(
        "smart-query cleanup ({})",
        if output.dry_run { "dry run" } else { "applied" }
    )];
    lines.push(format!("Scope: {}", output.scope));

    if output.summary.total_actions == 0 {
        lines.push("Nothing to clean.".to_owned());
        return lines.join("\n");
    }

    lines.push(format!(
        "Registry repairs: {}",
        output.summary.registry_repairs
    ));
    lines.push(format!(
        "State file removals: {}",
        output.summary.state_file_removals
    ));

    if !output.registry_repairs.is_empty() {
        lines.push(String::new());
        lines.push(if output.dry_run {
            "Would clear registry embedding summaries:".to_owned()
        } else {
            "Cleared registry embedding summaries:".to_owned()
        });
        lines.extend(output.registry_repairs.iter().map(|repair| {
            format!(
                "- {} ({}) : {}",
                repair.collection, repair.state_path, repair.reason
            )
        }));
    }

    if !output.state_file_removals.is_empty() {
        lines.push(String::new());
        lines.push(if output.dry_run {
            "Would remove persisted state files:".to_owned()
        } else {
            "Removed persisted state files:".to_owned()
        });
        lines.extend(output.state_file_removals.iter().map(|removal| {
            match removal.collection.as_deref() {
                Some(collection) => {
                    format!("- {} [{}] : {}", removal.path, collection, removal.reason)
                }
                None => format!("- {} : {}", removal.path, removal.reason),
            }
        }));
    }

    lines.join("\n")
}

fn display_path(repo_root: &Path, path: &Path) -> String {
    path.strip_prefix(repo_root)
        .unwrap_or(path)
        .display()
        .to_string()
}

#[cfg(test)]
mod tests {
    use std::{fs, path::Path};

    use serde_json::Value;
    use tempfile::tempdir;

    use smart_query_core::{
        CollectionEmbeddingSummary, CollectionRegistry, EmbeddingBuildOptions,
        EmbeddingSourceSnapshot, embed_collection, embedding_state_path,
    };

    use super::run_cleanup_from;
    use crate::cli::CleanupArgs;

    #[test]
    fn cleanup_dry_run_reports_noop_when_state_is_current() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
        fs::write(
            repo.path().join("fixtures/corpus/memory-notes.md"),
            "# Memory\ntrustworthy retrieval\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
            .unwrap();
        registry.save().unwrap();
        embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: None,
                apply: false,
                json: false,
            },
        )
        .unwrap();

        assert!(output.contains("smart-query cleanup (dry run)"));
        assert!(output.contains("Nothing to clean."));
    }

    #[test]
    fn cleanup_json_dry_run_reports_noop_when_state_is_current() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
        fs::write(
            repo.path().join("fixtures/corpus/memory-notes.md"),
            "# Memory\ntrustworthy retrieval\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
            .unwrap();
        registry.save().unwrap();
        embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: None,
                apply: false,
                json: true,
            },
        )
        .unwrap();

        let output: Value = serde_json::from_str(&output).unwrap();
        assert_eq!(output["dry_run"], Value::Bool(true));
        assert_eq!(output["summary"]["total_actions"], Value::from(0));
        assert_eq!(output["registry_repairs"].as_array().unwrap().len(), 0);
        assert_eq!(output["state_file_removals"].as_array().unwrap().len(), 0);
    }

    #[test]
    fn cleanup_dry_run_reports_stale_summary_and_untrusted_state_reason() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
        fs::write(
            repo.path().join("fixtures/corpus/memory-notes.md"),
            "# Memory\ntrustworthy retrieval\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
            .unwrap();
        registry.save().unwrap();
        embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        let mut summary = registry.show("sq-fixtures").unwrap().embedding.unwrap();
        summary.source_snapshot.as_mut().unwrap().total_lines += 1;
        registry
            .set_embedding_summary("sq-fixtures", Some(summary))
            .unwrap();
        registry.save().unwrap();

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: None,
                apply: false,
                json: false,
            },
        )
        .unwrap();

        assert!(output.contains("Registry repairs: 1"));
        assert!(output.contains("State file removals: 1"));
        assert!(
            output.contains("embedding summary is stale versus the persisted collection snapshot")
        );
        assert!(output.contains(
            "embedding state is no longer trusted by collection `sq-fixtures` (embedding summary is stale versus the persisted collection snapshot)"
        ));
    }

    #[test]
    fn cleanup_dry_run_reports_missing_summary_snapshot_and_untrusted_state_reason() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
        fs::write(
            repo.path().join("fixtures/corpus/memory-notes.md"),
            "# Memory\ntrustworthy retrieval\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
            .unwrap();
        registry.save().unwrap();
        embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        let mut summary = registry.show("sq-fixtures").unwrap().embedding.unwrap();
        summary.source_snapshot = None;
        registry
            .set_embedding_summary("sq-fixtures", Some(summary))
            .unwrap();
        registry.save().unwrap();

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: None,
                apply: false,
                json: false,
            },
        )
        .unwrap();

        assert!(output.contains("Registry repairs: 1"));
        assert!(output.contains("State file removals: 1"));
        assert!(output.contains(
            "embedding summary freshness is unknown because its source snapshot is missing"
        ));
        assert!(output.contains(
            "embedding state is no longer trusted by collection `sq-fixtures` (embedding summary freshness is unknown because its source snapshot is missing)"
        ));
    }

    #[test]
    fn cleanup_dry_run_reports_missing_state_snapshot_and_untrusted_state_reason() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
        fs::write(
            repo.path().join("fixtures/corpus/memory-notes.md"),
            "# Memory\ntrustworthy retrieval\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
            .unwrap();
        registry.save().unwrap();
        embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

        let state_path = embedding_state_path(repo.path(), "sq-fixtures");
        let mut state_json: Value =
            serde_json::from_str(&fs::read_to_string(&state_path).unwrap()).unwrap();
        state_json["source_snapshot"] = Value::Null;
        fs::write(
            &state_path,
            serde_json::to_string_pretty(&state_json).unwrap(),
        )
        .unwrap();

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: None,
                apply: false,
                json: false,
            },
        )
        .unwrap();

        assert!(output.contains("Registry repairs: 1"));
        assert!(output.contains("State file removals: 1"));
        assert!(output.contains("persisted embedding state is missing source snapshot metadata"));
        assert!(output.contains(
            "embedding state is no longer trusted by collection `sq-fixtures` (persisted embedding state is missing source snapshot metadata)"
        ));
    }

    #[test]
    fn cleanup_dry_run_reports_missing_state_file_without_removal() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
        fs::write(
            repo.path().join("fixtures/corpus/memory-notes.md"),
            "# Memory\ntrustworthy retrieval\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
            .unwrap();
        registry.save().unwrap();
        embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

        let state_path = embedding_state_path(repo.path(), "sq-fixtures");
        fs::remove_file(&state_path).unwrap();

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: None,
                apply: false,
                json: false,
            },
        )
        .unwrap();

        assert!(output.contains("Registry repairs: 1"));
        assert!(output.contains("State file removals: 0"));
        assert!(output.contains(
            "embedding summary points to missing state file `state/embeddings/sq-fixtures.json`"
        ));
        assert!(!output.contains("Would remove persisted state files:"));
    }

    #[test]
    fn cleanup_dry_run_reports_unreadable_state_file_with_collection_context() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
        fs::write(
            repo.path().join("fixtures/corpus/memory-notes.md"),
            "# Memory\ntrustworthy retrieval\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
            .unwrap();
        registry.save().unwrap();
        embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

        let state_path = embedding_state_path(repo.path(), "sq-fixtures");
        fs::write(&state_path, "{ definitely-not-valid-json").unwrap();

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: None,
                apply: false,
                json: false,
            },
        )
        .unwrap();

        assert!(output.contains("Registry repairs: 1"));
        assert!(output.contains("State file removals: 1"));
        assert!(output.contains(
            "embedding summary points to unreadable state file `state/embeddings/sq-fixtures.json`"
        ));
        assert!(output.contains(
            "- state/embeddings/sq-fixtures.json [sq-fixtures] : embedding state is no longer trusted by collection `sq-fixtures` (embedding summary points to unreadable state file `state/embeddings/sq-fixtures.json`"
        ));
    }

    #[test]
    fn cleanup_json_dry_run_reports_unreadable_state_file_with_collection_context() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
        fs::write(
            repo.path().join("fixtures/corpus/memory-notes.md"),
            "# Memory\ntrustworthy retrieval\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
            .unwrap();
        registry.save().unwrap();
        embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

        let state_path = embedding_state_path(repo.path(), "sq-fixtures");
        fs::write(&state_path, "{ definitely-not-valid-json").unwrap();

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: None,
                apply: false,
                json: true,
            },
        )
        .unwrap();

        let output: Value = serde_json::from_str(&output).unwrap();
        assert_eq!(output["summary"]["registry_repairs"], Value::from(1));
        assert_eq!(output["summary"]["state_file_removals"], Value::from(1));
        assert_eq!(
            output["state_file_removals"][0]["collection"],
            Value::String("sq-fixtures".to_owned())
        );
        assert!(
            output["state_file_removals"][0]["reason"]
                .as_str()
                .unwrap()
                .contains("embedding state is no longer trusted by collection `sq-fixtures`")
        );
    }

    #[test]
    fn cleanup_dry_run_attributes_unreadable_unreferenced_state_to_registry_collection() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
        fs::create_dir_all(repo.path().join("state/embeddings")).unwrap();
        fs::write(
            repo.path().join("fixtures/corpus/memory-notes.md"),
            "# Memory\ntrustworthy retrieval\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
            .unwrap();
        registry.save().unwrap();

        let state_path = embedding_state_path(repo.path(), "sq-fixtures");
        fs::write(&state_path, "{ definitely-not-valid-json").unwrap();

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: None,
                apply: false,
                json: false,
            },
        )
        .unwrap();

        assert!(output.contains("Registry repairs: 0"));
        assert!(output.contains("State file removals: 1"));
        assert!(output.contains(
            "- state/embeddings/sq-fixtures.json [sq-fixtures] : invalid persisted embedding state"
        ));
    }

    #[test]
    fn cleanup_json_dry_run_attributes_unreadable_unreferenced_state_to_registry_collection() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
        fs::create_dir_all(repo.path().join("state/embeddings")).unwrap();
        fs::write(
            repo.path().join("fixtures/corpus/memory-notes.md"),
            "# Memory\ntrustworthy retrieval\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
            .unwrap();
        registry.save().unwrap();

        let state_path = embedding_state_path(repo.path(), "sq-fixtures");
        fs::write(&state_path, "{ definitely-not-valid-json").unwrap();

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: None,
                apply: false,
                json: true,
            },
        )
        .unwrap();

        let output: Value = serde_json::from_str(&output).unwrap();
        assert_eq!(output["summary"]["registry_repairs"], Value::from(0));
        assert_eq!(output["summary"]["state_file_removals"], Value::from(1));
        assert_eq!(
            output["state_file_removals"][0]["collection"],
            Value::String("sq-fixtures".to_owned())
        );
        assert!(
            output["state_file_removals"][0]["reason"]
                .as_str()
                .unwrap()
                .contains("invalid persisted embedding state")
        );
    }

    #[test]
    fn cleanup_dry_run_prefers_referencing_collection_context_for_wrong_collection_state() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/alpha")).unwrap();
        fs::create_dir_all(repo.path().join("fixtures/beta")).unwrap();
        fs::write(
            repo.path().join("fixtures/alpha/shared.md"),
            "# Shared\ntrustworthy retrieval\n",
        )
        .unwrap();
        fs::write(
            repo.path().join("fixtures/beta/shared.md"),
            "# Shared\ntrustworthy retrieval\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("alpha", "fixtures/alpha", ".", "*.md")
            .unwrap();
        registry.add("beta", "fixtures/beta", ".", "*.md").unwrap();
        registry.save().unwrap();
        embed_collection(repo.path(), "beta", EmbeddingBuildOptions::default()).unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        let beta_summary = registry.show("beta").unwrap().embedding.unwrap();
        let alpha_scan = registry.show("alpha").unwrap().scan.unwrap();
        registry.set_embedding_summary("beta", None).unwrap();
        registry
            .set_embedding_summary(
                "alpha",
                Some(CollectionEmbeddingSummary {
                    provider: beta_summary.provider,
                    model: beta_summary.model,
                    dimensions: beta_summary.dimensions,
                    document_count: alpha_scan.document_count,
                    chunk_count: alpha_scan.document_count,
                    built_at_unix_seconds: beta_summary.built_at_unix_seconds,
                    state_path: Path::new("state/embeddings/beta.json").to_path_buf(),
                    source_snapshot: Some(EmbeddingSourceSnapshot {
                        document_count: alpha_scan.document_count,
                        total_lines: alpha_scan.total_lines,
                        total_size_bytes: alpha_scan.total_size_bytes,
                        latest_modified_unix_seconds: alpha_scan.latest_modified_unix_seconds,
                    }),
                }),
            )
            .unwrap();
        registry.save().unwrap();

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: None,
                apply: false,
                json: false,
            },
        )
        .unwrap();

        assert!(output.contains("Registry repairs: 1"));
        assert!(output.contains("State file removals: 1"));
        assert!(output.contains("embedding state belongs to collection `beta` instead of `alpha`"));
        assert!(output.contains(
            "- state/embeddings/beta.json [alpha] : embedding state is no longer trusted by collection `alpha` (embedding state belongs to collection `beta` instead of `alpha`)"
        ));
        assert!(!output.contains("collection `beta` has no current embedding summary"));
    }

    #[test]
    fn cleanup_json_dry_run_prefers_referencing_collection_context_for_wrong_collection_state() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/alpha")).unwrap();
        fs::create_dir_all(repo.path().join("fixtures/beta")).unwrap();
        fs::write(
            repo.path().join("fixtures/alpha/shared.md"),
            "# Shared\ntrustworthy retrieval\n",
        )
        .unwrap();
        fs::write(
            repo.path().join("fixtures/beta/shared.md"),
            "# Shared\ntrustworthy retrieval\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("alpha", "fixtures/alpha", ".", "*.md")
            .unwrap();
        registry.add("beta", "fixtures/beta", ".", "*.md").unwrap();
        registry.save().unwrap();
        embed_collection(repo.path(), "beta", EmbeddingBuildOptions::default()).unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        let beta_summary = registry.show("beta").unwrap().embedding.unwrap();
        let alpha_scan = registry.show("alpha").unwrap().scan.unwrap();
        registry.set_embedding_summary("beta", None).unwrap();
        registry
            .set_embedding_summary(
                "alpha",
                Some(CollectionEmbeddingSummary {
                    provider: beta_summary.provider,
                    model: beta_summary.model,
                    dimensions: beta_summary.dimensions,
                    document_count: alpha_scan.document_count,
                    chunk_count: alpha_scan.document_count,
                    built_at_unix_seconds: beta_summary.built_at_unix_seconds,
                    state_path: Path::new("state/embeddings/beta.json").to_path_buf(),
                    source_snapshot: Some(EmbeddingSourceSnapshot {
                        document_count: alpha_scan.document_count,
                        total_lines: alpha_scan.total_lines,
                        total_size_bytes: alpha_scan.total_size_bytes,
                        latest_modified_unix_seconds: alpha_scan.latest_modified_unix_seconds,
                    }),
                }),
            )
            .unwrap();
        registry.save().unwrap();

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: None,
                apply: false,
                json: true,
            },
        )
        .unwrap();

        let output: Value = serde_json::from_str(&output).unwrap();
        assert_eq!(output["summary"]["registry_repairs"], Value::from(1));
        assert_eq!(output["summary"]["state_file_removals"], Value::from(1));
        assert_eq!(
            output["state_file_removals"][0]["collection"],
            Value::String("alpha".to_owned())
        );
        assert_eq!(
            output["state_file_removals"][0]["reason"],
            Value::String(
                "embedding state is no longer trusted by collection `alpha` (embedding state belongs to collection `beta` instead of `alpha`)"
                    .to_owned()
            )
        );
    }

    #[test]
    fn cleanup_scoped_to_collection_clears_wrong_collection_summary_without_removing_valid_other_state()
     {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/alpha")).unwrap();
        fs::create_dir_all(repo.path().join("fixtures/beta")).unwrap();
        fs::write(
            repo.path().join("fixtures/alpha/shared.md"),
            "# Shared\ntrustworthy retrieval\n",
        )
        .unwrap();
        fs::write(
            repo.path().join("fixtures/beta/shared.md"),
            "# Shared\ntrustworthy retrieval\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("alpha", "fixtures/alpha", ".", "*.md")
            .unwrap();
        registry.add("beta", "fixtures/beta", ".", "*.md").unwrap();
        registry.save().unwrap();
        embed_collection(repo.path(), "beta", EmbeddingBuildOptions::default()).unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        let beta_summary = registry.show("beta").unwrap().embedding.unwrap();
        let alpha_scan = registry.show("alpha").unwrap().scan.unwrap();
        registry
            .set_embedding_summary(
                "alpha",
                Some(CollectionEmbeddingSummary {
                    provider: beta_summary.provider,
                    model: beta_summary.model,
                    dimensions: beta_summary.dimensions,
                    document_count: alpha_scan.document_count,
                    chunk_count: alpha_scan.document_count,
                    built_at_unix_seconds: beta_summary.built_at_unix_seconds,
                    state_path: Path::new("state/embeddings/beta.json").to_path_buf(),
                    source_snapshot: Some(EmbeddingSourceSnapshot {
                        document_count: alpha_scan.document_count,
                        total_lines: alpha_scan.total_lines,
                        total_size_bytes: alpha_scan.total_size_bytes,
                        latest_modified_unix_seconds: alpha_scan.latest_modified_unix_seconds,
                    }),
                }),
            )
            .unwrap();
        registry.save().unwrap();

        let beta_state_path = embedding_state_path(repo.path(), "beta");
        assert!(beta_state_path.exists());

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: Some("alpha".to_owned()),
                apply: false,
                json: false,
            },
        )
        .unwrap();

        assert!(output.contains("Scope: alpha"));
        assert!(output.contains("Registry repairs: 1"));
        assert!(output.contains("State file removals: 0"));
        assert!(output.contains("embedding state belongs to collection `beta` instead of `alpha`"));
        assert!(!output.contains("Would remove persisted state files:"));
        assert!(beta_state_path.exists());
    }

    #[test]
    fn cleanup_apply_scoped_to_collection_clears_wrong_collection_summary_without_removing_valid_other_state()
     {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/alpha")).unwrap();
        fs::create_dir_all(repo.path().join("fixtures/beta")).unwrap();
        fs::write(
            repo.path().join("fixtures/alpha/shared.md"),
            "# Shared\ntrustworthy retrieval\n",
        )
        .unwrap();
        fs::write(
            repo.path().join("fixtures/beta/shared.md"),
            "# Shared\ntrustworthy retrieval\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("alpha", "fixtures/alpha", ".", "*.md")
            .unwrap();
        registry.add("beta", "fixtures/beta", ".", "*.md").unwrap();
        registry.save().unwrap();
        embed_collection(repo.path(), "beta", EmbeddingBuildOptions::default()).unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        let beta_summary = registry.show("beta").unwrap().embedding.unwrap();
        let alpha_scan = registry.show("alpha").unwrap().scan.unwrap();
        registry
            .set_embedding_summary(
                "alpha",
                Some(CollectionEmbeddingSummary {
                    provider: beta_summary.provider,
                    model: beta_summary.model,
                    dimensions: beta_summary.dimensions,
                    document_count: alpha_scan.document_count,
                    chunk_count: alpha_scan.document_count,
                    built_at_unix_seconds: beta_summary.built_at_unix_seconds,
                    state_path: Path::new("state/embeddings/beta.json").to_path_buf(),
                    source_snapshot: Some(EmbeddingSourceSnapshot {
                        document_count: alpha_scan.document_count,
                        total_lines: alpha_scan.total_lines,
                        total_size_bytes: alpha_scan.total_size_bytes,
                        latest_modified_unix_seconds: alpha_scan.latest_modified_unix_seconds,
                    }),
                }),
            )
            .unwrap();
        registry.save().unwrap();

        let beta_state_path = embedding_state_path(repo.path(), "beta");
        assert!(beta_state_path.exists());

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: Some("alpha".to_owned()),
                apply: true,
                json: false,
            },
        )
        .unwrap();

        let registry = CollectionRegistry::load(repo.path()).unwrap();
        assert!(registry.show("alpha").unwrap().embedding.is_none());
        assert!(registry.show("beta").unwrap().embedding.is_some());
        assert!(output.contains("Scope: alpha"));
        assert!(output.contains("Cleared registry embedding summaries:"));
        assert!(output.contains("State file removals: 0"));
        assert!(!output.contains("Removed persisted state files:"));
        assert!(beta_state_path.exists());
    }

    #[test]
    fn cleanup_dry_run_prefers_canonical_registry_collection_for_readable_wrong_collection_state() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/alpha")).unwrap();
        fs::create_dir_all(repo.path().join("fixtures/beta")).unwrap();
        fs::write(
            repo.path().join("fixtures/alpha/shared.md"),
            "# Shared\ntrustworthy retrieval\n",
        )
        .unwrap();
        fs::write(
            repo.path().join("fixtures/beta/shared.md"),
            "# Shared\ntrustworthy retrieval\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("alpha", "fixtures/alpha", ".", "*.md")
            .unwrap();
        registry.add("beta", "fixtures/beta", ".", "*.md").unwrap();
        registry.save().unwrap();
        embed_collection(repo.path(), "beta", EmbeddingBuildOptions::default()).unwrap();

        let beta_state_path = embedding_state_path(repo.path(), "beta");
        let alpha_state_path = embedding_state_path(repo.path(), "alpha");
        fs::rename(&beta_state_path, &alpha_state_path).unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry.set_embedding_summary("beta", None).unwrap();
        registry.save().unwrap();

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: None,
                apply: false,
                json: false,
            },
        )
        .unwrap();

        assert!(output.contains("Registry repairs: 0"));
        assert!(output.contains("State file removals: 1"));
        assert!(output.contains(
            "- state/embeddings/alpha.json [alpha] : embedding state is no longer trusted by collection `alpha` (embedding state belongs to collection `beta` instead of `alpha`)"
        ));
        assert!(!output.contains("removed collection `beta`"));
    }

    #[test]
    fn cleanup_json_dry_run_prefers_canonical_registry_collection_for_readable_wrong_collection_state()
     {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/alpha")).unwrap();
        fs::create_dir_all(repo.path().join("fixtures/beta")).unwrap();
        fs::write(
            repo.path().join("fixtures/alpha/shared.md"),
            "# Shared\ntrustworthy retrieval\n",
        )
        .unwrap();
        fs::write(
            repo.path().join("fixtures/beta/shared.md"),
            "# Shared\ntrustworthy retrieval\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("alpha", "fixtures/alpha", ".", "*.md")
            .unwrap();
        registry.add("beta", "fixtures/beta", ".", "*.md").unwrap();
        registry.save().unwrap();
        embed_collection(repo.path(), "beta", EmbeddingBuildOptions::default()).unwrap();

        let beta_state_path = embedding_state_path(repo.path(), "beta");
        let alpha_state_path = embedding_state_path(repo.path(), "alpha");
        fs::rename(&beta_state_path, &alpha_state_path).unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry.set_embedding_summary("beta", None).unwrap();
        registry.save().unwrap();

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: None,
                apply: false,
                json: true,
            },
        )
        .unwrap();

        let output: Value = serde_json::from_str(&output).unwrap();
        assert_eq!(output["summary"]["registry_repairs"], Value::from(0));
        assert_eq!(output["summary"]["state_file_removals"], Value::from(1));
        assert_eq!(
            output["state_file_removals"][0]["collection"],
            Value::String("alpha".to_owned())
        );
        assert_eq!(
            output["state_file_removals"][0]["reason"],
            Value::String(
                "embedding state is no longer trusted by collection `alpha` (embedding state belongs to collection `beta` instead of `alpha`)"
                    .to_owned()
            )
        );
    }

    #[test]
    fn cleanup_scoped_to_collection_skips_other_collection_canonical_state_even_when_payload_matches_scope()
     {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/alpha")).unwrap();
        fs::create_dir_all(repo.path().join("fixtures/beta")).unwrap();
        fs::write(
            repo.path().join("fixtures/alpha/shared.md"),
            "# Shared\ntrustworthy retrieval\n",
        )
        .unwrap();
        fs::write(
            repo.path().join("fixtures/beta/shared.md"),
            "# Shared\ntrustworthy retrieval\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("alpha", "fixtures/alpha", ".", "*.md")
            .unwrap();
        registry.add("beta", "fixtures/beta", ".", "*.md").unwrap();
        registry.save().unwrap();
        embed_collection(repo.path(), "beta", EmbeddingBuildOptions::default()).unwrap();

        let beta_state_path = embedding_state_path(repo.path(), "beta");
        let alpha_state_path = embedding_state_path(repo.path(), "alpha");
        fs::rename(&beta_state_path, &alpha_state_path).unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry.set_embedding_summary("beta", None).unwrap();
        registry.save().unwrap();

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: Some("beta".to_owned()),
                apply: false,
                json: false,
            },
        )
        .unwrap();

        assert!(output.contains("Scope: beta"));
        assert!(output.contains("Nothing to clean."));
        assert!(alpha_state_path.exists());
    }

    #[test]
    fn cleanup_apply_scoped_to_collection_preserves_other_collection_canonical_state() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/alpha")).unwrap();
        fs::create_dir_all(repo.path().join("fixtures/beta")).unwrap();
        fs::write(
            repo.path().join("fixtures/alpha/shared.md"),
            "# Shared\ntrustworthy retrieval\n",
        )
        .unwrap();
        fs::write(
            repo.path().join("fixtures/beta/shared.md"),
            "# Shared\ntrustworthy retrieval\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("alpha", "fixtures/alpha", ".", "*.md")
            .unwrap();
        registry.add("beta", "fixtures/beta", ".", "*.md").unwrap();
        registry.save().unwrap();
        embed_collection(repo.path(), "beta", EmbeddingBuildOptions::default()).unwrap();

        let beta_state_path = embedding_state_path(repo.path(), "beta");
        let alpha_state_path = embedding_state_path(repo.path(), "alpha");
        fs::rename(&beta_state_path, &alpha_state_path).unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry.set_embedding_summary("beta", None).unwrap();
        registry.save().unwrap();

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: Some("beta".to_owned()),
                apply: true,
                json: false,
            },
        )
        .unwrap();

        assert!(output.contains("Scope: beta"));
        assert!(output.contains("Nothing to clean."));
        assert!(alpha_state_path.exists());
    }

    #[test]
    fn cleanup_apply_clears_broken_embedding_summary() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
        fs::write(
            repo.path().join("fixtures/corpus/memory-notes.md"),
            "# Memory\ntrustworthy retrieval\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
            .unwrap();
        let record = registry.show("sq-fixtures").unwrap();
        let scan = record.scan.clone().unwrap();
        registry
            .set_embedding_summary(
                "sq-fixtures",
                Some(CollectionEmbeddingSummary {
                    provider: "local-hash".to_owned(),
                    model: "hash-terms-v1".to_owned(),
                    dimensions: 256,
                    document_count: scan.document_count,
                    chunk_count: scan.document_count,
                    built_at_unix_seconds: 1_775_796_605,
                    state_path: Path::new("state/embeddings/sq-fixtures.json").to_path_buf(),
                    source_snapshot: Some(EmbeddingSourceSnapshot {
                        document_count: scan.document_count,
                        total_lines: scan.total_lines,
                        total_size_bytes: scan.total_size_bytes,
                        latest_modified_unix_seconds: scan.latest_modified_unix_seconds,
                    }),
                }),
            )
            .unwrap();
        registry.save().unwrap();

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: None,
                apply: true,
                json: false,
            },
        )
        .unwrap();

        let registry = CollectionRegistry::load(repo.path()).unwrap();
        assert!(registry.show("sq-fixtures").unwrap().embedding.is_none());
        assert!(output.contains("Cleared registry embedding summaries:"));
        assert!(output.contains("missing state file"));
    }

    #[test]
    fn cleanup_apply_removes_orphaned_state_file() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
        fs::write(
            repo.path().join("fixtures/corpus/memory-notes.md"),
            "# Memory\ntrustworthy retrieval\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
            .unwrap();
        registry.save().unwrap();
        embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

        let state_path = embedding_state_path(repo.path(), "sq-fixtures");
        assert!(state_path.exists());

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry.remove("sq-fixtures").unwrap();
        registry.save().unwrap();

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: None,
                apply: true,
                json: false,
            },
        )
        .unwrap();

        assert!(!state_path.exists());
        assert!(output.contains("Removed persisted state files:"));
        assert!(output.contains("removed collection `sq-fixtures`"));
    }

    #[test]
    fn cleanup_apply_scoped_to_collection_preserves_other_broken_summary() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/alpha")).unwrap();
        fs::create_dir_all(repo.path().join("fixtures/beta")).unwrap();
        fs::write(
            repo.path().join("fixtures/alpha/alpha.md"),
            "# Alpha\ntrustworthy retrieval\n",
        )
        .unwrap();
        fs::write(
            repo.path().join("fixtures/beta/beta.md"),
            "# Beta\nregistry health\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("alpha", "fixtures/alpha", ".", "*.md")
            .unwrap();
        registry.add("beta", "fixtures/beta", ".", "*.md").unwrap();
        registry.save().unwrap();

        embed_collection(repo.path(), "alpha", EmbeddingBuildOptions::default()).unwrap();
        embed_collection(repo.path(), "beta", EmbeddingBuildOptions::default()).unwrap();

        let alpha_state_path = embedding_state_path(repo.path(), "alpha");
        let beta_state_path = embedding_state_path(repo.path(), "beta");
        fs::remove_file(&alpha_state_path).unwrap();
        fs::remove_file(&beta_state_path).unwrap();

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: Some("alpha".to_owned()),
                apply: true,
                json: false,
            },
        )
        .unwrap();

        let registry = CollectionRegistry::load(repo.path()).unwrap();
        assert!(registry.show("alpha").unwrap().embedding.is_none());
        assert!(registry.show("beta").unwrap().embedding.is_some());
        assert!(output.contains("Scope: alpha"));
        assert!(output.contains("missing state file"));
        assert!(output.contains("alpha"));
        assert!(!output.contains("beta"));
    }

    #[test]
    fn cleanup_scoped_to_collection_removes_canonical_state_even_when_other_collection_has_broken_reference()
     {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/alpha")).unwrap();
        fs::create_dir_all(repo.path().join("fixtures/beta")).unwrap();
        fs::write(
            repo.path().join("fixtures/alpha/alpha.md"),
            "# Alpha\ntrustworthy retrieval\n",
        )
        .unwrap();
        fs::write(
            repo.path().join("fixtures/beta/beta.md"),
            "# Beta\nregistry health\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("alpha", "fixtures/alpha", ".", "*.md")
            .unwrap();
        registry.add("beta", "fixtures/beta", ".", "*.md").unwrap();
        registry.save().unwrap();

        embed_collection(repo.path(), "alpha", EmbeddingBuildOptions::default()).unwrap();
        embed_collection(repo.path(), "beta", EmbeddingBuildOptions::default()).unwrap();

        let alpha_state_path = embedding_state_path(repo.path(), "alpha");

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        let beta_summary = registry.show("beta").unwrap().embedding.unwrap();
        registry
            .set_embedding_summary(
                "beta",
                Some(CollectionEmbeddingSummary {
                    state_path: Path::new("state/embeddings/alpha.json").to_path_buf(),
                    ..beta_summary
                }),
            )
            .unwrap();
        registry.set_embedding_summary("alpha", None).unwrap();
        registry.save().unwrap();

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: Some("alpha".to_owned()),
                apply: false,
                json: false,
            },
        )
        .unwrap();

        assert!(output.contains("Scope: alpha"));
        assert!(output.contains("Registry repairs: 0"));
        assert!(output.contains("State file removals: 1"));
        assert!(output.contains(
            "embedding state is unreferenced because collection `alpha` has no current embedding summary"
        ));
        assert!(alpha_state_path.exists());
    }

    #[test]
    fn cleanup_apply_scoped_to_collection_removes_canonical_state_even_when_other_collection_has_broken_reference()
     {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/alpha")).unwrap();
        fs::create_dir_all(repo.path().join("fixtures/beta")).unwrap();
        fs::write(
            repo.path().join("fixtures/alpha/alpha.md"),
            "# Alpha\ntrustworthy retrieval\n",
        )
        .unwrap();
        fs::write(
            repo.path().join("fixtures/beta/beta.md"),
            "# Beta\nregistry health\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("alpha", "fixtures/alpha", ".", "*.md")
            .unwrap();
        registry.add("beta", "fixtures/beta", ".", "*.md").unwrap();
        registry.save().unwrap();

        embed_collection(repo.path(), "alpha", EmbeddingBuildOptions::default()).unwrap();
        embed_collection(repo.path(), "beta", EmbeddingBuildOptions::default()).unwrap();

        let alpha_state_path = embedding_state_path(repo.path(), "alpha");

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        let beta_summary = registry.show("beta").unwrap().embedding.unwrap();
        registry
            .set_embedding_summary(
                "beta",
                Some(CollectionEmbeddingSummary {
                    state_path: Path::new("state/embeddings/alpha.json").to_path_buf(),
                    ..beta_summary
                }),
            )
            .unwrap();
        registry.set_embedding_summary("alpha", None).unwrap();
        registry.save().unwrap();

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: Some("alpha".to_owned()),
                apply: true,
                json: false,
            },
        )
        .unwrap();

        let registry = CollectionRegistry::load(repo.path()).unwrap();
        assert!(registry.show("alpha").unwrap().embedding.is_none());
        assert!(registry.show("beta").unwrap().embedding.is_some());
        assert!(output.contains("Scope: alpha"));
        assert!(output.contains("Removed persisted state files:"));
        assert!(output.contains(
            "embedding state is unreferenced because collection `alpha` has no current embedding summary"
        ));
        assert!(!alpha_state_path.exists());
    }

    #[test]
    fn cleanup_scoped_to_collection_removes_noncanonical_owned_state_even_when_other_collection_has_broken_reference()
     {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/alpha")).unwrap();
        fs::create_dir_all(repo.path().join("fixtures/beta")).unwrap();
        fs::write(
            repo.path().join("fixtures/alpha/alpha.md"),
            "# Alpha\ntrustworthy retrieval\n",
        )
        .unwrap();
        fs::write(
            repo.path().join("fixtures/beta/beta.md"),
            "# Beta\nregistry health\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("alpha", "fixtures/alpha", ".", "*.md")
            .unwrap();
        registry.add("beta", "fixtures/beta", ".", "*.md").unwrap();
        registry.save().unwrap();

        embed_collection(repo.path(), "alpha", EmbeddingBuildOptions::default()).unwrap();
        embed_collection(repo.path(), "beta", EmbeddingBuildOptions::default()).unwrap();

        let alpha_state_path = embedding_state_path(repo.path(), "alpha");
        let moved_alpha_state_path = repo.path().join("state/embeddings/alpha-owned-alt.json");
        fs::rename(&alpha_state_path, &moved_alpha_state_path).unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        let beta_summary = registry.show("beta").unwrap().embedding.unwrap();
        registry
            .set_embedding_summary(
                "beta",
                Some(CollectionEmbeddingSummary {
                    state_path: Path::new("state/embeddings/alpha-owned-alt.json").to_path_buf(),
                    ..beta_summary
                }),
            )
            .unwrap();
        registry.set_embedding_summary("alpha", None).unwrap();
        registry.save().unwrap();

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: Some("alpha".to_owned()),
                apply: false,
                json: false,
            },
        )
        .unwrap();

        assert!(output.contains("Scope: alpha"));
        assert!(output.contains("Registry repairs: 0"));
        assert!(output.contains("State file removals: 1"));
        assert!(output.contains(
            "embedding state is unreferenced because collection `alpha` has no current embedding summary"
        ));
        assert!(output.contains("alpha-owned-alt.json [alpha]"));
        assert!(moved_alpha_state_path.exists());
    }

    #[test]
    fn cleanup_apply_scoped_to_collection_removes_noncanonical_owned_state_even_when_other_collection_has_broken_reference()
     {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/alpha")).unwrap();
        fs::create_dir_all(repo.path().join("fixtures/beta")).unwrap();
        fs::write(
            repo.path().join("fixtures/alpha/alpha.md"),
            "# Alpha\ntrustworthy retrieval\n",
        )
        .unwrap();
        fs::write(
            repo.path().join("fixtures/beta/beta.md"),
            "# Beta\nregistry health\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("alpha", "fixtures/alpha", ".", "*.md")
            .unwrap();
        registry.add("beta", "fixtures/beta", ".", "*.md").unwrap();
        registry.save().unwrap();

        embed_collection(repo.path(), "alpha", EmbeddingBuildOptions::default()).unwrap();
        embed_collection(repo.path(), "beta", EmbeddingBuildOptions::default()).unwrap();

        let alpha_state_path = embedding_state_path(repo.path(), "alpha");
        let moved_alpha_state_path = repo.path().join("state/embeddings/alpha-owned-alt.json");
        fs::rename(&alpha_state_path, &moved_alpha_state_path).unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        let beta_summary = registry.show("beta").unwrap().embedding.unwrap();
        registry
            .set_embedding_summary(
                "beta",
                Some(CollectionEmbeddingSummary {
                    state_path: Path::new("state/embeddings/alpha-owned-alt.json").to_path_buf(),
                    ..beta_summary
                }),
            )
            .unwrap();
        registry.set_embedding_summary("alpha", None).unwrap();
        registry.save().unwrap();

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: Some("alpha".to_owned()),
                apply: true,
                json: false,
            },
        )
        .unwrap();

        let registry = CollectionRegistry::load(repo.path()).unwrap();
        assert!(registry.show("alpha").unwrap().embedding.is_none());
        assert!(registry.show("beta").unwrap().embedding.is_some());
        assert!(output.contains("Scope: alpha"));
        assert!(output.contains("Removed persisted state files:"));
        assert!(output.contains(
            "embedding state is unreferenced because collection `alpha` has no current embedding summary"
        ));
        assert!(!moved_alpha_state_path.exists());
    }

    #[test]
    fn cleanup_apply_removes_unreferenced_state_when_collection_has_no_summary() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
        fs::write(
            repo.path().join("fixtures/corpus/memory-notes.md"),
            "# Memory\ntrustworthy retrieval\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
            .unwrap();
        registry.save().unwrap();
        embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

        let state_path = embedding_state_path(repo.path(), "sq-fixtures");
        assert!(state_path.exists());

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry.set_embedding_summary("sq-fixtures", None).unwrap();
        registry.save().unwrap();

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: None,
                apply: true,
                json: false,
            },
        )
        .unwrap();

        assert!(!state_path.exists());
        assert!(output.contains("has no current embedding summary"));
    }

    #[test]
    fn cleanup_apply_removes_invalid_unreferenced_state_file() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("state/embeddings")).unwrap();

        let state_path = repo.path().join("state/embeddings/bad.json");
        fs::write(&state_path, "{ definitely-not-valid-json").unwrap();

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: None,
                apply: true,
                json: false,
            },
        )
        .unwrap();

        assert!(!state_path.exists());
        assert!(output.contains("invalid persisted embedding state"));
    }

    #[test]
    fn cleanup_apply_clears_registry_even_when_state_file_removal_fails() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
        fs::write(
            repo.path().join("fixtures/corpus/memory-notes.md"),
            "# Memory\ntrustworthy retrieval\n",
        )
        .unwrap();
        fs::create_dir_all(repo.path().join("state/embeddings")).unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
            .unwrap();
        let record = registry.show("sq-fixtures").unwrap();
        let scan = record.scan.clone().unwrap();
        registry
            .set_embedding_summary(
                "sq-fixtures",
                Some(CollectionEmbeddingSummary {
                    provider: "local-hash".to_owned(),
                    model: "hash-terms-v1".to_owned(),
                    dimensions: 256,
                    document_count: scan.document_count,
                    chunk_count: scan.document_count,
                    built_at_unix_seconds: 1_775_796_605,
                    state_path: Path::new("state/embeddings/sq-fixtures.json").to_path_buf(),
                    source_snapshot: Some(EmbeddingSourceSnapshot {
                        document_count: scan.document_count,
                        total_lines: scan.total_lines,
                        total_size_bytes: scan.total_size_bytes,
                        latest_modified_unix_seconds: scan.latest_modified_unix_seconds,
                    }),
                }),
            )
            .unwrap();
        registry.save().unwrap();

        let bad_state_path = repo.path().join("state/embeddings/bad.json");
        fs::create_dir_all(&bad_state_path).unwrap();

        let error = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: None,
                apply: true,
                json: false,
            },
        )
        .unwrap_err();

        let registry = CollectionRegistry::load(repo.path()).unwrap();
        assert!(registry.show("sq-fixtures").unwrap().embedding.is_none());
        assert!(bad_state_path.exists());
        assert!(error.contains("bad.json"));
    }

    #[test]
    fn cleanup_apply_recovers_after_partial_failure_leaves_unreferenced_state() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
        fs::write(
            repo.path().join("fixtures/corpus/memory-notes.md"),
            "# Memory\ntrustworthy retrieval\n",
        )
        .unwrap();
        fs::create_dir_all(repo.path().join("state/embeddings")).unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
            .unwrap();
        let record = registry.show("sq-fixtures").unwrap();
        let scan = record.scan.clone().unwrap();
        registry
            .set_embedding_summary(
                "sq-fixtures",
                Some(CollectionEmbeddingSummary {
                    provider: "local-hash".to_owned(),
                    model: "hash-terms-v1".to_owned(),
                    dimensions: 256,
                    document_count: scan.document_count,
                    chunk_count: scan.document_count,
                    built_at_unix_seconds: 1_775_796_605,
                    state_path: Path::new("state/embeddings/sq-fixtures.json").to_path_buf(),
                    source_snapshot: Some(EmbeddingSourceSnapshot {
                        document_count: scan.document_count,
                        total_lines: scan.total_lines,
                        total_size_bytes: scan.total_size_bytes,
                        latest_modified_unix_seconds: scan.latest_modified_unix_seconds,
                    }),
                }),
            )
            .unwrap();
        registry.save().unwrap();

        let bad_state_path = repo.path().join("state/embeddings/bad.json");
        fs::create_dir_all(&bad_state_path).unwrap();

        let _ = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: None,
                apply: true,
                json: false,
            },
        )
        .unwrap_err();

        fs::remove_dir(&bad_state_path).unwrap();
        fs::write(&bad_state_path, "{ definitely-not-valid-json").unwrap();

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: None,
                apply: true,
                json: false,
            },
        )
        .unwrap();

        let registry = CollectionRegistry::load(repo.path()).unwrap();
        assert!(registry.show("sq-fixtures").unwrap().embedding.is_none());
        assert!(!bad_state_path.exists());
        assert!(output.contains("Removed persisted state files:"));
        assert!(output.contains("invalid persisted embedding state"));
        assert!(!output.contains("Cleared registry embedding summaries:"));
    }

    #[test]
    fn cleanup_json_dry_run_reports_pending_repairs_and_removals() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
        fs::create_dir_all(repo.path().join("state/embeddings")).unwrap();
        fs::write(
            repo.path().join("fixtures/corpus/memory-notes.md"),
            "# Memory\ntrustworthy retrieval\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
            .unwrap();
        let record = registry.show("sq-fixtures").unwrap();
        let scan = record.scan.clone().unwrap();
        registry
            .set_embedding_summary(
                "sq-fixtures",
                Some(CollectionEmbeddingSummary {
                    provider: "local-hash".to_owned(),
                    model: "hash-terms-v1".to_owned(),
                    dimensions: 256,
                    document_count: scan.document_count,
                    chunk_count: scan.document_count,
                    built_at_unix_seconds: 1_775_796_605,
                    state_path: Path::new("state/embeddings/sq-fixtures.json").to_path_buf(),
                    source_snapshot: Some(EmbeddingSourceSnapshot {
                        document_count: scan.document_count,
                        total_lines: scan.total_lines,
                        total_size_bytes: scan.total_size_bytes,
                        latest_modified_unix_seconds: scan.latest_modified_unix_seconds,
                    }),
                }),
            )
            .unwrap();
        registry.save().unwrap();

        let invalid_state_path = repo.path().join("state/embeddings/bad.json");
        fs::write(&invalid_state_path, "{ definitely-not-valid-json").unwrap();

        let output = run_cleanup_from(
            repo.path(),
            CleanupArgs {
                collection: None,
                apply: false,
                json: true,
            },
        )
        .unwrap();

        let output: Value = serde_json::from_str(&output).unwrap();
        assert_eq!(output["dry_run"], Value::Bool(true));
        assert_eq!(output["scope"], Value::String("all collections".to_owned()));
        assert_eq!(output["summary"]["registry_repairs"], Value::from(1));
        assert_eq!(output["summary"]["state_file_removals"], Value::from(1));
        assert_eq!(output["summary"]["total_actions"], Value::from(2));
        assert_eq!(output["registry_repairs"].as_array().unwrap().len(), 1);
        assert_eq!(output["state_file_removals"].as_array().unwrap().len(), 1);
    }
}
