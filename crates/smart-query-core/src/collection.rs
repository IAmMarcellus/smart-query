use std::{
    collections::BTreeMap,
    fs, io,
    path::{Path, PathBuf},
    time::{SystemTime, UNIX_EPOCH},
};

use glob::{MatchOptions, Pattern};
use serde::{Deserialize, Serialize};

use crate::embedding::{
    CollectionEmbeddingFreshness, CollectionEmbeddingSummary, compare_embedding_summary_to_scan,
};
use crate::{Result, SmartQueryError, corpus_stats, load_text_documents_matching};

const COLLECTIONS_STATE_PATH: &str = "state/collections.json";

const QMD_GLOB_MATCH_OPTIONS: MatchOptions = MatchOptions {
    case_sensitive: true,
    require_literal_separator: true,
    require_literal_leading_dot: false,
};

fn default_collection_glob() -> String {
    "**/*".to_owned()
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct CollectionRecord {
    pub name: String,
    pub root: PathBuf,
    pub display_root: PathBuf,
    #[serde(default = "default_collection_glob")]
    pub glob: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub embedding: Option<CollectionEmbeddingSummary>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub scan: Option<CollectionScanSummary>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct CollectionScanSummary {
    pub document_count: usize,
    pub total_lines: usize,
    #[serde(default)]
    pub total_size_bytes: u64,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub latest_modified_unix_seconds: Option<u64>,
    pub last_scanned_unix_seconds: u64,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub files: Vec<CollectionFileSummary>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct CollectionFileSummary {
    pub path: PathBuf,
    pub size_bytes: u64,
    pub line_count: usize,
    pub modified_unix_seconds: u64,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub title: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CollectionFreshnessReport {
    pub files: Vec<CollectionFileFreshness>,
    pub unchanged_files: usize,
    pub modified_files: usize,
    pub added_files: usize,
    pub deleted_files: usize,
}

impl CollectionFreshnessReport {
    pub fn drifted_files(&self) -> usize {
        self.modified_files + self.added_files + self.deleted_files
    }

    pub fn is_in_sync(&self) -> bool {
        self.drifted_files() == 0
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CollectionFileFreshness {
    pub path: PathBuf,
    pub state: CollectionFileFreshnessState,
    pub snapshot: Option<CollectionFileSummary>,
    pub live: Option<CollectionFileSummary>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CollectionFileFreshnessState {
    InSync,
    Modified,
    Added,
    Deleted,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ResolvedCollection {
    pub name: String,
    pub root: PathBuf,
    pub display_root: PathBuf,
    pub glob: String,
}

#[derive(Debug, Default, Serialize, Deserialize)]
struct CollectionRegistryFile {
    collections: Vec<CollectionRecord>,
}

#[derive(Debug, Clone)]
pub struct CollectionRegistry {
    repo_root: PathBuf,
    state_path: PathBuf,
    collections: BTreeMap<String, CollectionRecord>,
}

impl CollectionRegistry {
    pub fn load(repo_root: impl AsRef<Path>) -> Result<Self> {
        let repo_root = repo_root.as_ref().to_path_buf();
        let state_path = repo_root.join(COLLECTIONS_STATE_PATH);
        let collections = if state_path.exists() {
            let raw = fs::read_to_string(&state_path).map_err(|source| SmartQueryError::Io {
                path: state_path.clone(),
                source,
            })?;
            let file = serde_json::from_str::<CollectionRegistryFile>(&raw).map_err(|source| {
                SmartQueryError::InvalidRegistryState {
                    path: state_path.clone(),
                    source,
                }
            })?;

            file.collections
                .into_iter()
                .map(|record| (record.name.clone(), record))
                .collect()
        } else {
            BTreeMap::new()
        };

        Ok(Self {
            repo_root,
            state_path,
            collections,
        })
    }

    pub fn list(&self) -> Vec<CollectionRecord> {
        self.collections.values().cloned().collect()
    }

    pub fn show(&self, name: &str) -> Result<CollectionRecord> {
        self.collections
            .get(name)
            .cloned()
            .ok_or_else(|| SmartQueryError::CollectionNotFound {
                name: name.to_owned(),
            })
    }

    pub fn add(
        &mut self,
        name: impl Into<String>,
        root: impl AsRef<Path>,
        display_root: impl AsRef<Path>,
        glob: impl Into<String>,
    ) -> Result<CollectionRecord> {
        let name = name.into();
        if self.collections.contains_key(&name) {
            return Err(SmartQueryError::CollectionAlreadyExists { name });
        }

        let root = self.ensure_directory(root.as_ref())?;
        let display_root = self.ensure_directory(display_root.as_ref())?;
        let glob = glob.into();
        compile_collection_glob(&name, &glob)?;

        let record = CollectionRecord {
            name: name.clone(),
            root: self.store_path(&root),
            display_root: self.store_path(&display_root),
            glob,
            embedding: None,
            scan: None,
        };
        let mut record = record;
        record.scan = Some(self.scan_record(&record)?);

        self.collections.insert(name, record.clone());
        Ok(record)
    }

    pub fn rename(&mut self, from: &str, to: impl Into<String>) -> Result<CollectionRecord> {
        let to = to.into();
        if self.collections.contains_key(&to) {
            return Err(SmartQueryError::CollectionAlreadyExists { name: to });
        }

        let mut record =
            self.collections
                .remove(from)
                .ok_or_else(|| SmartQueryError::CollectionNotFound {
                    name: from.to_owned(),
                })?;
        record.name = to.clone();
        self.collections.insert(to, record.clone());

        Ok(record)
    }

    pub fn refresh(&mut self, name: &str) -> Result<CollectionRecord> {
        let mut record = self.collections.get(name).cloned().ok_or_else(|| {
            SmartQueryError::CollectionNotFound {
                name: name.to_owned(),
            }
        })?;
        let scan = self.scan_record(&record)?;
        if record
            .embedding
            .as_ref()
            .is_some_and(|embedding| !embedding_summary_matches_scan(embedding, &scan))
        {
            record.embedding = None;
        }
        record.scan = Some(scan);
        self.collections.insert(name.to_owned(), record.clone());
        Ok(record)
    }

    pub fn refresh_all(&mut self) -> Result<Vec<CollectionRecord>> {
        let names = self.collections.keys().cloned().collect::<Vec<_>>();
        names
            .iter()
            .map(|name| self.refresh(name))
            .collect::<Result<Vec<_>>>()
    }

    pub fn set_embedding_summary(
        &mut self,
        name: &str,
        embedding: Option<CollectionEmbeddingSummary>,
    ) -> Result<CollectionRecord> {
        let mut record = self.collections.get(name).cloned().ok_or_else(|| {
            SmartQueryError::CollectionNotFound {
                name: name.to_owned(),
            }
        })?;
        record.embedding = embedding;
        self.collections.insert(name.to_owned(), record.clone());
        Ok(record)
    }

    pub fn remove(&mut self, name: &str) -> Result<CollectionRecord> {
        self.collections
            .remove(name)
            .ok_or_else(|| SmartQueryError::CollectionNotFound {
                name: name.to_owned(),
            })
    }

    pub fn resolve(&self, name: &str) -> Result<ResolvedCollection> {
        let record = self.show(name)?;

        Ok(ResolvedCollection {
            name: record.name,
            root: self.resolve_path(&record.root),
            display_root: self.resolve_path(&record.display_root),
            glob: record.glob,
        })
    }

    pub fn save(&self) -> Result<()> {
        if let Some(parent) = self.state_path.parent() {
            fs::create_dir_all(parent).map_err(|source| SmartQueryError::Io {
                path: parent.to_path_buf(),
                source,
            })?;
        }

        let file = CollectionRegistryFile {
            collections: self.list(),
        };
        let json = serde_json::to_string_pretty(&file).map_err(|source| {
            SmartQueryError::InvalidRegistryState {
                path: self.state_path.clone(),
                source,
            }
        })?;

        fs::write(&self.state_path, format!("{json}\n")).map_err(|source| SmartQueryError::Io {
            path: self.state_path.clone(),
            source,
        })
    }

    fn ensure_directory(&self, path: &Path) -> Result<PathBuf> {
        let resolved = self.resolve_path(path);
        let canonical = resolved
            .canonicalize()
            .map_err(|source| SmartQueryError::Io {
                path: resolved.clone(),
                source,
            })?;

        if !canonical.is_dir() {
            return Err(SmartQueryError::Io {
                path: canonical,
                source: io::Error::new(io::ErrorKind::InvalidInput, "expected directory path"),
            });
        }

        Ok(canonical)
    }

    fn resolve_path(&self, path: &Path) -> PathBuf {
        if path.is_absolute() {
            path.to_path_buf()
        } else {
            self.repo_root.join(path)
        }
    }

    fn store_path(&self, path: &Path) -> PathBuf {
        match path.strip_prefix(&self.repo_root) {
            Ok(relative) if relative.as_os_str().is_empty() => PathBuf::from("."),
            Ok(relative) => relative.to_path_buf(),
            Err(_) => path.to_path_buf(),
        }
    }

    fn scan_record(&self, record: &CollectionRecord) -> Result<CollectionScanSummary> {
        scan_collection_record(&self.repo_root, record)
    }
}

pub fn scan_collection_record(
    repo_root: impl AsRef<Path>,
    record: &CollectionRecord,
) -> Result<CollectionScanSummary> {
    let repo_root = repo_root.as_ref();
    let root = resolve_record_path(repo_root, &record.root);
    let display_root = resolve_record_path(repo_root, &record.display_root);
    let glob = compile_collection_glob(&record.name, &record.glob)?;
    let documents = load_text_documents_matching(&root, &display_root, |collection_path| {
        qmd_glob_matches(&glob, collection_path)
    })?;
    let stats = corpus_stats(&documents);
    let files = documents
        .iter()
        .map(|document| summarize_document_file(&root, document.collection_path(), document))
        .collect::<Result<Vec<_>>>()?;
    let latest_modified_unix_seconds = files.iter().map(|file| file.modified_unix_seconds).max();
    let total_size_bytes = files.iter().map(|file| file.size_bytes).sum();

    Ok(CollectionScanSummary {
        document_count: stats.document_count,
        total_lines: stats.total_lines,
        total_size_bytes,
        latest_modified_unix_seconds,
        last_scanned_unix_seconds: system_time_to_unix_seconds(SystemTime::now())?,
        files,
    })
}

pub fn compare_collection_snapshot_to_live(
    repo_root: impl AsRef<Path>,
    record: &CollectionRecord,
) -> Result<Option<CollectionFreshnessReport>> {
    let Some(snapshot) = record.scan.as_ref() else {
        return Ok(None);
    };

    let live_scan = scan_collection_record(repo_root, record)?;
    let snapshot_files = snapshot
        .files
        .iter()
        .cloned()
        .map(|file| (file.path.clone(), file))
        .collect::<BTreeMap<_, _>>();
    let live_files = live_scan
        .files
        .into_iter()
        .map(|file| (file.path.clone(), file))
        .collect::<BTreeMap<_, _>>();
    let all_paths = snapshot_files
        .keys()
        .chain(live_files.keys())
        .cloned()
        .collect::<std::collections::BTreeSet<_>>();

    let mut files = Vec::with_capacity(all_paths.len());
    let mut unchanged_files = 0;
    let mut modified_files = 0;
    let mut added_files = 0;
    let mut deleted_files = 0;

    for path in all_paths {
        let snapshot = snapshot_files.get(&path).cloned();
        let live = live_files.get(&path).cloned();
        let state = match (&snapshot, &live) {
            (Some(snapshot), Some(live)) if snapshot == live => {
                unchanged_files += 1;
                CollectionFileFreshnessState::InSync
            }
            (Some(_), Some(_)) => {
                modified_files += 1;
                CollectionFileFreshnessState::Modified
            }
            (None, Some(_)) => {
                added_files += 1;
                CollectionFileFreshnessState::Added
            }
            (Some(_), None) => {
                deleted_files += 1;
                CollectionFileFreshnessState::Deleted
            }
            (None, None) => continue,
        };

        files.push(CollectionFileFreshness {
            path,
            state,
            snapshot,
            live,
        });
    }

    Ok(Some(CollectionFreshnessReport {
        files,
        unchanged_files,
        modified_files,
        added_files,
        deleted_files,
    }))
}

fn embedding_summary_matches_scan(
    embedding: &CollectionEmbeddingSummary,
    scan: &CollectionScanSummary,
) -> bool {
    matches!(
        compare_embedding_summary_to_scan(embedding, scan),
        Some(CollectionEmbeddingFreshness::Current)
    )
}

fn summarize_document_file(
    root: &Path,
    collection_path: &Path,
    document: &crate::TextDocument,
) -> Result<CollectionFileSummary> {
    let path = root.join(collection_path);
    let metadata = fs::metadata(&path).map_err(|source| SmartQueryError::Io {
        path: path.clone(),
        source,
    })?;
    let modified = metadata.modified().map_err(|source| SmartQueryError::Io {
        path: path.clone(),
        source,
    })?;

    Ok(CollectionFileSummary {
        path: collection_path.to_path_buf(),
        size_bytes: metadata.len(),
        line_count: document.line_count(),
        modified_unix_seconds: system_time_to_unix_seconds(modified)?,
        title: extract_document_title(document.text()),
    })
}

fn resolve_record_path(repo_root: &Path, path: &Path) -> PathBuf {
    if path.is_absolute() {
        path.to_path_buf()
    } else {
        repo_root.join(path)
    }
}

fn compile_collection_glob(name: &str, glob: &str) -> Result<Pattern> {
    Pattern::new(glob).map_err(|error| SmartQueryError::InvalidCollectionGlob {
        name: name.to_owned(),
        glob: glob.to_owned(),
        message: error.to_string(),
    })
}

pub fn qmd_glob_matches(pattern: &Pattern, path: &Path) -> bool {
    pattern.matches_path_with(path, QMD_GLOB_MATCH_OPTIONS)
}

fn extract_document_title(text: &str) -> Option<String> {
    text.lines()
        .map(str::trim)
        .find_map(|line| line.strip_prefix('#').map(str::trim))
        .filter(|title| !title.is_empty())
        .map(str::to_owned)
}

fn system_time_to_unix_seconds(timestamp: SystemTime) -> Result<u64> {
    timestamp
        .duration_since(UNIX_EPOCH)
        .map(|duration| duration.as_secs())
        .map_err(|error| SmartQueryError::Io {
            path: PathBuf::from("system-time"),
            source: io::Error::new(io::ErrorKind::InvalidData, error),
        })
}

#[cfg(test)]
mod tests {
    use std::{fs, path::PathBuf, thread, time::Duration};

    use tempfile::tempdir;

    use crate::embedding::{CollectionEmbeddingSummary, EmbeddingSourceSnapshot};

    use super::{
        CollectionFileFreshnessState, CollectionRegistry, compare_collection_snapshot_to_live,
        scan_collection_record,
    };

    #[test]
    fn collection_registry_round_trips_relative_paths() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
        fs::write(
            repo.path().join("fixtures/corpus/example.md"),
            "hello\nworld\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        let record = registry
            .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
            .unwrap();
        assert_eq!(record.root, PathBuf::from("fixtures/corpus"));
        assert_eq!(record.display_root, PathBuf::from("."));
        assert_eq!(record.glob, "*.md");
        assert_eq!(
            record.scan.as_ref().map(|scan| scan.document_count),
            Some(1)
        );
        registry.save().unwrap();

        let registry = CollectionRegistry::load(repo.path()).unwrap();
        let resolved = registry.resolve("sq-fixtures").unwrap();
        assert_eq!(resolved.root, repo.path().join("fixtures/corpus"));
        assert_eq!(resolved.display_root, repo.path().to_path_buf());
    }

    #[test]
    fn collection_scan_globs_do_not_cross_directory_boundaries() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus/nested/deeper")).unwrap();
        fs::write(
            repo.path().join("fixtures/corpus/nested/child.md"),
            "# Child\n",
        )
        .unwrap();
        fs::write(
            repo.path().join("fixtures/corpus/nested/sibling.md"),
            "# Sibling\n",
        )
        .unwrap();
        fs::write(
            repo.path()
                .join("fixtures/corpus/nested/deeper/grandchild.md"),
            "# Grandchild\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        let record = registry
            .add("sq-fixtures", "fixtures/corpus", ".", "nested/*.md")
            .unwrap();

        let scan = scan_collection_record(repo.path(), &record).unwrap();
        let paths = scan
            .files
            .iter()
            .map(|file| file.path.display().to_string())
            .collect::<Vec<_>>();

        assert_eq!(paths, vec!["nested/child.md", "nested/sibling.md"]);
    }

    #[test]
    fn collection_registry_supports_rename_and_remove() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("before", "fixtures/corpus", ".", "**/*")
            .unwrap();
        registry.rename("before", "after").unwrap();
        assert!(registry.resolve("after").is_ok());

        let removed = registry.remove("after").unwrap();
        assert_eq!(removed.name, "after");
        assert!(registry.resolve("after").is_err());
    }

    #[test]
    fn collection_registry_refresh_updates_scan_summary() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
        let file_path = repo.path().join("fixtures/corpus/example.md");
        fs::write(&file_path, "# Example\nhello\nworld\n").unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
            .unwrap();

        fs::write(&file_path, "# Example\nhello\nworld\nagain\n").unwrap();
        let refreshed = registry.refresh("sq-fixtures").unwrap();
        let scan = refreshed.scan.as_ref().unwrap();

        assert_eq!(scan.document_count, 1);
        assert_eq!(scan.total_lines, 5);
        assert!(scan.total_size_bytes > 0);
        assert_eq!(scan.files.len(), 1);
        assert_eq!(scan.files[0].path, PathBuf::from("example.md"));
        assert_eq!(scan.files[0].line_count, 5);
        assert_eq!(scan.files[0].title.as_deref(), Some("Example"));
    }

    #[test]
    fn collection_registry_refresh_honors_glob_filter() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
        fs::write(
            repo.path().join("fixtures/corpus/example.md"),
            "# Example\nmd\n",
        )
        .unwrap();
        fs::write(repo.path().join("fixtures/corpus/notes.txt"), "ignore me\n").unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        let record = registry
            .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
            .unwrap();

        let scan = record.scan.unwrap();
        assert_eq!(scan.document_count, 1);
        assert_eq!(scan.files.len(), 1);
        assert_eq!(scan.files[0].path, PathBuf::from("example.md"));
    }

    #[test]
    fn collection_registry_refresh_invalidates_stale_embedding_summary() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
        let file_path = repo.path().join("fixtures/corpus/example.md");
        fs::write(&file_path, "# Example\nhello\nworld\n").unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        let record = registry
            .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
            .unwrap();
        let scan = record.scan.clone().unwrap();
        registry
            .set_embedding_summary(
                "sq-fixtures",
                Some(CollectionEmbeddingSummary {
                    provider: "local-hash".to_owned(),
                    model: "hash-terms-v1".to_owned(),
                    dimensions: 256,
                    document_count: 1,
                    chunk_count: 1,
                    built_at_unix_seconds: 1_775_796_605,
                    state_path: PathBuf::from("state/embeddings/sq-fixtures.json"),
                    source_snapshot: Some(EmbeddingSourceSnapshot {
                        document_count: scan.document_count,
                        total_lines: scan.total_lines,
                        total_size_bytes: scan.total_size_bytes,
                        latest_modified_unix_seconds: scan.latest_modified_unix_seconds,
                    }),
                }),
            )
            .unwrap();

        fs::write(&file_path, "# Example\nhello\nworld\nagain\n").unwrap();
        let refreshed = registry.refresh("sq-fixtures").unwrap();

        assert!(refreshed.embedding.is_none());
        assert_eq!(refreshed.scan.as_ref().unwrap().total_lines, 5);
    }

    #[test]
    fn collection_registry_refresh_invalidates_unknown_embedding_summary() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
        fs::write(
            repo.path().join("fixtures/corpus/example.md"),
            "# Example\nhello\nworld\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
            .unwrap();
        registry
            .set_embedding_summary(
                "sq-fixtures",
                Some(CollectionEmbeddingSummary {
                    provider: "local-hash".to_owned(),
                    model: "hash-terms-v1".to_owned(),
                    dimensions: 256,
                    document_count: 1,
                    chunk_count: 1,
                    built_at_unix_seconds: 1_775_796_605,
                    state_path: PathBuf::from("state/embeddings/sq-fixtures.json"),
                    source_snapshot: None,
                }),
            )
            .unwrap();

        let refreshed = registry.refresh("sq-fixtures").unwrap();

        assert!(refreshed.embedding.is_none());
    }

    #[test]
    fn collection_snapshot_freshness_detects_added_modified_and_deleted_files() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
        let keep_path = repo.path().join("fixtures/corpus/keep.md");
        let remove_path = repo.path().join("fixtures/corpus/remove.md");
        fs::write(&keep_path, "# Keep\nhello\n").unwrap();
        fs::write(&remove_path, "# Remove\nbye\n").unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        let record = registry
            .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
            .unwrap();

        thread::sleep(Duration::from_secs(1));
        fs::write(&keep_path, "# Keep\nhello again\n").unwrap();
        fs::remove_file(&remove_path).unwrap();
        fs::write(repo.path().join("fixtures/corpus/add.md"), "# Add\nnew\n").unwrap();

        let report = compare_collection_snapshot_to_live(repo.path(), &record)
            .unwrap()
            .unwrap();

        assert_eq!(report.unchanged_files, 0);
        assert_eq!(report.modified_files, 1);
        assert_eq!(report.added_files, 1);
        assert_eq!(report.deleted_files, 1);
        assert_eq!(report.drifted_files(), 3);
        assert!(!report.is_in_sync());

        assert_eq!(report.files.len(), 3);
        assert_eq!(report.files[0].path, PathBuf::from("add.md"));
        assert_eq!(report.files[0].state, CollectionFileFreshnessState::Added);
        assert_eq!(report.files[1].path, PathBuf::from("keep.md"));
        assert_eq!(
            report.files[1].state,
            CollectionFileFreshnessState::Modified
        );
        assert_eq!(report.files[2].path, PathBuf::from("remove.md"));
        assert_eq!(report.files[2].state, CollectionFileFreshnessState::Deleted);
    }
}
