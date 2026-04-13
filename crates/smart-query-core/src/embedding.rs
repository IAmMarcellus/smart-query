use std::{
    collections::BTreeMap,
    fs,
    path::{Path, PathBuf},
    time::{SystemTime, UNIX_EPOCH},
};

use glob::Pattern;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};

use crate::{
    CollectionRegistry, CollectionScanSummary, Result, SmartQueryError, TextDocument,
    canonicalize_search_term, load_text_documents_matching, qmd_glob_matches,
};

pub const EMBEDDING_STATE_VERSION: u32 = 1;
pub const EMBEDDING_STATE_DIR: &str = "state/embeddings";
pub const EMBEDDING_CHUNKING_STRATEGY: &str = "full-document-v1";
pub const DEFAULT_EMBEDDING_PROVIDER: &str = "local-hash";
pub const DEFAULT_EMBEDDING_MODEL: &str = "hash-terms-v1";
pub const DEFAULT_EMBEDDING_DIMENSIONS: usize = 256;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct EmbeddingBuildOptions {
    pub provider: String,
    pub model: String,
    pub dimensions: usize,
    pub force: bool,
}

impl Default for EmbeddingBuildOptions {
    fn default() -> Self {
        Self {
            provider: DEFAULT_EMBEDDING_PROVIDER.to_owned(),
            model: DEFAULT_EMBEDDING_MODEL.to_owned(),
            dimensions: DEFAULT_EMBEDDING_DIMENSIONS,
            force: false,
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct EmbeddingRunReport {
    pub collection: String,
    pub provider: String,
    pub model: String,
    pub dimensions: usize,
    pub state_path: PathBuf,
    pub document_count: usize,
    pub chunk_count: usize,
    pub reused_documents: usize,
    pub rebuilt_documents: usize,
    pub removed_documents: usize,
    pub invalidated_documents: usize,
    pub built_at_unix_seconds: u64,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct CollectionEmbeddingSummary {
    pub provider: String,
    pub model: String,
    pub dimensions: usize,
    pub document_count: usize,
    pub chunk_count: usize,
    pub built_at_unix_seconds: u64,
    pub state_path: PathBuf,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub source_snapshot: Option<EmbeddingSourceSnapshot>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct EmbeddingSourceSnapshot {
    pub document_count: usize,
    pub total_lines: usize,
    #[serde(default)]
    pub total_size_bytes: u64,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub latest_modified_unix_seconds: Option<u64>,
}

impl EmbeddingSourceSnapshot {
    fn matches_scan(&self, scan: &CollectionScanSummary) -> bool {
        self.document_count == scan.document_count
            && self.total_lines == scan.total_lines
            && self.total_size_bytes == scan.total_size_bytes
            && self.latest_modified_unix_seconds == scan.latest_modified_unix_seconds
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CollectionEmbeddingFreshness {
    Current,
    Stale,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct CollectionEmbeddingState {
    pub version: u32,
    pub collection: String,
    pub provider: String,
    pub model: String,
    pub dimensions: usize,
    pub chunking_strategy: String,
    pub source_root: PathBuf,
    pub display_root: PathBuf,
    pub glob: String,
    pub built_at_unix_seconds: u64,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub source_snapshot: Option<EmbeddingSourceSnapshot>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub documents: Vec<EmbeddedDocument>,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct EmbeddedDocument {
    pub path: PathBuf,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub title: Option<String>,
    pub line_count: usize,
    pub content_hash: String,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub chunks: Vec<EmbeddedChunk>,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct EmbeddedChunk {
    pub chunk_id: String,
    pub start_line: usize,
    pub end_line: usize,
    pub token_count: usize,
    pub vector: Vec<f32>,
}

pub fn embed_collection(
    repo_root: impl AsRef<Path>,
    collection_name: &str,
    options: EmbeddingBuildOptions,
) -> Result<EmbeddingRunReport> {
    validate_embedding_options(&options)?;

    let repo_root = repo_root.as_ref();
    let mut registry = CollectionRegistry::load(repo_root)?;
    let record = registry.show(collection_name)?;
    let resolved = registry.resolve(collection_name)?;
    let glob =
        Pattern::new(&resolved.glob).map_err(|error| SmartQueryError::InvalidCollectionGlob {
            name: resolved.name.clone(),
            glob: resolved.glob.clone(),
            message: error.to_string(),
        })?;
    let documents =
        load_text_documents_matching(&resolved.root, &resolved.display_root, |collection_path| {
            qmd_glob_matches(&glob, collection_path)
        })?;
    let source_snapshot = build_embedding_source_snapshot(&resolved.root, &documents)?;

    let absolute_state_path = embedding_state_path(repo_root, collection_name);
    let relative_state_path = store_repo_relative_path(repo_root, &absolute_state_path);
    let previous_state = load_collection_embedding_state(&absolute_state_path)?;
    let previous_documents = previous_state
        .as_ref()
        .filter(|state| state_is_compatible(state, collection_name, &options))
        .map(index_previous_documents)
        .unwrap_or_default();
    let mut reusable_documents = previous_documents;
    let mut embedded_documents = Vec::with_capacity(documents.len());
    let mut reused_documents = 0usize;
    let mut rebuilt_documents = 0usize;
    let mut invalidated_documents = 0usize;

    for document in &documents {
        let content_hash = hash_text(document.text());
        let collection_path = document.collection_path().to_path_buf();

        if !options.force {
            if let Some(previous_document) = reusable_documents.remove(&collection_path) {
                if document_embedding_is_reusable(
                    &previous_document,
                    document,
                    &content_hash,
                    options.dimensions,
                ) {
                    reused_documents += 1;
                    embedded_documents.push(previous_document.clone());
                    continue;
                }

                if previous_document.content_hash == content_hash {
                    invalidated_documents += 1;
                }
            }
        }

        rebuilt_documents += 1;
        embedded_documents.push(build_embedded_document(
            document,
            &content_hash,
            options.dimensions,
        ));
    }

    let removed_documents = if options.force {
        0
    } else {
        reusable_documents.len()
    };
    let chunk_count = embedded_documents
        .iter()
        .map(|document| document.chunks.len())
        .sum();
    let built_at_unix_seconds = system_time_to_unix_seconds(SystemTime::now())?;
    let state = CollectionEmbeddingState {
        version: EMBEDDING_STATE_VERSION,
        collection: collection_name.to_owned(),
        provider: options.provider.clone(),
        model: options.model.clone(),
        dimensions: options.dimensions,
        chunking_strategy: EMBEDDING_CHUNKING_STRATEGY.to_owned(),
        source_root: record.root.clone(),
        display_root: record.display_root.clone(),
        glob: record.glob.clone(),
        built_at_unix_seconds,
        source_snapshot: Some(source_snapshot.clone()),
        documents: embedded_documents,
    };

    save_collection_embedding_state(&absolute_state_path, &state)?;
    registry.set_embedding_summary(
        collection_name,
        Some(CollectionEmbeddingSummary {
            provider: options.provider.clone(),
            model: options.model.clone(),
            dimensions: options.dimensions,
            document_count: state.documents.len(),
            chunk_count,
            built_at_unix_seconds,
            state_path: relative_state_path.clone(),
            source_snapshot: Some(source_snapshot),
        }),
    )?;
    registry.save()?;

    Ok(EmbeddingRunReport {
        collection: collection_name.to_owned(),
        provider: options.provider,
        model: options.model,
        dimensions: options.dimensions,
        state_path: relative_state_path,
        document_count: state.documents.len(),
        chunk_count,
        reused_documents,
        rebuilt_documents,
        removed_documents,
        invalidated_documents,
        built_at_unix_seconds,
    })
}

pub fn embedding_state_path(repo_root: impl AsRef<Path>, collection_name: &str) -> PathBuf {
    let file_name = format!("{}.json", sanitize_collection_name(collection_name));
    repo_root.as_ref().join(EMBEDDING_STATE_DIR).join(file_name)
}

pub fn load_collection_embedding_state(
    path: impl AsRef<Path>,
) -> Result<Option<CollectionEmbeddingState>> {
    let path = path.as_ref();
    if !path.exists() {
        return Ok(None);
    }

    let raw = fs::read_to_string(path).map_err(|source| SmartQueryError::Io {
        path: path.to_path_buf(),
        source,
    })?;
    let state =
        serde_json::from_str(&raw).map_err(|source| SmartQueryError::InvalidEmbeddingState {
            path: path.to_path_buf(),
            source,
        })?;

    Ok(Some(state))
}

pub fn compare_embedding_summary_to_scan(
    summary: &CollectionEmbeddingSummary,
    scan: &CollectionScanSummary,
) -> Option<CollectionEmbeddingFreshness> {
    summary
        .source_snapshot
        .as_ref()
        .map(|snapshot| match snapshot.matches_scan(scan) {
            true => CollectionEmbeddingFreshness::Current,
            false => CollectionEmbeddingFreshness::Stale,
        })
}

fn save_collection_embedding_state(
    path: impl AsRef<Path>,
    state: &CollectionEmbeddingState,
) -> Result<()> {
    let path = path.as_ref();
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent).map_err(|source| SmartQueryError::Io {
            path: parent.to_path_buf(),
            source,
        })?;
    }

    let json = serde_json::to_string_pretty(state).map_err(|source| {
        SmartQueryError::InvalidEmbeddingState {
            path: path.to_path_buf(),
            source,
        }
    })?;
    fs::write(path, format!("{json}\n")).map_err(|source| SmartQueryError::Io {
        path: path.to_path_buf(),
        source,
    })
}

fn build_embedding_source_snapshot(
    root: &Path,
    documents: &[TextDocument],
) -> Result<EmbeddingSourceSnapshot> {
    let stats = crate::corpus_stats(documents);
    let files = documents
        .iter()
        .map(|document| {
            let path = root.join(document.collection_path());
            let metadata = fs::metadata(&path).map_err(|source| SmartQueryError::Io {
                path: path.clone(),
                source,
            })?;
            let modified = metadata.modified().map_err(|source| SmartQueryError::Io {
                path: path.clone(),
                source,
            })?;

            Ok((metadata.len(), system_time_to_unix_seconds(modified)?))
        })
        .collect::<Result<Vec<_>>>()?;

    Ok(EmbeddingSourceSnapshot {
        document_count: stats.document_count,
        total_lines: stats.total_lines,
        total_size_bytes: files.iter().map(|(size, _)| *size).sum(),
        latest_modified_unix_seconds: files.iter().map(|(_, modified)| *modified).max(),
    })
}

fn validate_embedding_options(options: &EmbeddingBuildOptions) -> Result<()> {
    if options.dimensions == 0 {
        return Err(SmartQueryError::InvalidEmbeddingDimensions {
            dimensions: options.dimensions,
        });
    }

    if options.provider != DEFAULT_EMBEDDING_PROVIDER || options.model != DEFAULT_EMBEDDING_MODEL {
        return Err(SmartQueryError::UnsupportedEmbeddingProvider {
            provider: options.provider.clone(),
            model: options.model.clone(),
        });
    }

    Ok(())
}

fn state_is_compatible(
    state: &CollectionEmbeddingState,
    collection_name: &str,
    options: &EmbeddingBuildOptions,
) -> bool {
    state.version == EMBEDDING_STATE_VERSION
        && state.collection == collection_name
        && state.provider == options.provider
        && state.model == options.model
        && state.dimensions == options.dimensions
        && state.chunking_strategy == EMBEDDING_CHUNKING_STRATEGY
}

fn index_previous_documents(
    state: &CollectionEmbeddingState,
) -> BTreeMap<PathBuf, EmbeddedDocument> {
    state
        .documents
        .iter()
        .cloned()
        .map(|document| (document.path.clone(), document))
        .collect()
}

fn document_embedding_is_reusable(
    previous_document: &EmbeddedDocument,
    document: &TextDocument,
    content_hash: &str,
    dimensions: usize,
) -> bool {
    previous_document.content_hash == content_hash
        && previous_document.line_count == document.line_count()
        && matches!(
            previous_document.chunks.as_slice(),
            [EmbeddedChunk {
                start_line,
                end_line,
                vector,
                ..
            }] if *start_line == 1
                && *end_line == document.line_count()
                && vector.len() == dimensions
        )
}

fn build_embedded_document(
    document: &TextDocument,
    content_hash: &str,
    dimensions: usize,
) -> EmbeddedDocument {
    let terms = tokenize_embedding_terms(document.text());
    let token_count = terms.len();
    let vector = embed_terms(&terms, dimensions);
    let chunk_id = hash_text(&format!(
        "{}:{}:{}:{}",
        document.collection_path().display(),
        content_hash,
        1,
        document.line_count()
    ));

    EmbeddedDocument {
        path: document.collection_path().to_path_buf(),
        title: extract_embedding_title(document.text()),
        line_count: document.line_count(),
        content_hash: content_hash.to_owned(),
        chunks: vec![EmbeddedChunk {
            chunk_id,
            start_line: 1,
            end_line: document.line_count(),
            token_count,
            vector,
        }],
    }
}

fn tokenize_embedding_terms(text: &str) -> Vec<String> {
    let mut terms = Vec::new();
    let mut current = String::new();

    for character in text.chars() {
        if character.is_alphanumeric() {
            current.extend(character.to_lowercase());
        } else if !current.is_empty() {
            terms.push(canonicalize_search_term(&current));
            current.clear();
        }
    }

    if !current.is_empty() {
        terms.push(canonicalize_search_term(&current));
    }

    terms.into_iter().filter(|term| !term.is_empty()).collect()
}

fn embed_terms(terms: &[String], dimensions: usize) -> Vec<f32> {
    let mut vector = vec![0.0; dimensions];

    for term in terms {
        let bucket = hash_bucket(term, dimensions);
        vector[bucket] += 1.0;
    }

    let magnitude = vector.iter().map(|value| value * value).sum::<f32>().sqrt();
    if magnitude > 0.0 {
        for value in &mut vector {
            *value /= magnitude;
        }
    }

    vector
}

fn hash_bucket(term: &str, dimensions: usize) -> usize {
    let digest = Sha256::digest(term.as_bytes());
    let mut bytes = [0u8; 8];
    bytes.copy_from_slice(&digest[..8]);
    (u64::from_be_bytes(bytes) as usize) % dimensions
}

fn hash_text(text: &str) -> String {
    format!("{:x}", Sha256::digest(text.as_bytes()))
}

fn sanitize_collection_name(name: &str) -> String {
    let sanitized = name
        .chars()
        .map(|character| match character {
            'a'..='z' | 'A'..='Z' | '0'..='9' | '-' | '_' => character,
            _ => '_',
        })
        .collect::<String>();

    if sanitized.is_empty() {
        "collection".to_owned()
    } else {
        sanitized
    }
}

fn store_repo_relative_path(repo_root: &Path, path: &Path) -> PathBuf {
    match path.strip_prefix(repo_root) {
        Ok(relative) if relative.as_os_str().is_empty() => PathBuf::from("."),
        Ok(relative) => relative.to_path_buf(),
        Err(_) => path.to_path_buf(),
    }
}

fn extract_embedding_title(text: &str) -> Option<String> {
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
            source: std::io::Error::new(std::io::ErrorKind::InvalidData, error),
        })
}

#[cfg(test)]
mod tests {
    use std::fs;

    use tempfile::tempdir;

    use super::{
        CollectionEmbeddingFreshness, CollectionEmbeddingState, DEFAULT_EMBEDDING_DIMENSIONS,
        EmbeddingBuildOptions, compare_embedding_summary_to_scan, embed_collection,
        embedding_state_path, load_collection_embedding_state,
    };
    use crate::{CollectionRegistry, SmartQueryError};

    fn create_fixture_repo() -> tempfile::TempDir {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
        fs::write(
            repo.path().join("fixtures/corpus/alpha.md"),
            "# Alpha\nregistry health snapshot\ntrust line mapping\n",
        )
        .unwrap();
        fs::write(
            repo.path().join("fixtures/corpus/beta.md"),
            "# Beta\nrelease checklist\nvector retrieval remains future work\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry
            .add("sq-fixtures", "fixtures/corpus", ".", "*.md")
            .unwrap();
        registry.save().unwrap();

        repo
    }

    #[test]
    fn embed_collection_persists_state_and_registry_summary() {
        let repo = create_fixture_repo();

        let report =
            embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

        assert_eq!(report.document_count, 2);
        assert_eq!(report.chunk_count, 2);
        assert_eq!(report.reused_documents, 0);
        assert_eq!(report.rebuilt_documents, 2);
        assert_eq!(report.removed_documents, 0);
        assert_eq!(report.invalidated_documents, 0);
        assert_eq!(
            report.state_path,
            embedding_state_path(repo.path(), "sq-fixtures")
                .strip_prefix(repo.path())
                .unwrap()
        );

        let state =
            load_collection_embedding_state(embedding_state_path(repo.path(), "sq-fixtures"))
                .unwrap()
                .unwrap();
        assert_eq!(state.collection, "sq-fixtures");
        assert_eq!(state.dimensions, DEFAULT_EMBEDDING_DIMENSIONS);
        assert_eq!(state.documents.len(), 2);
        assert!(
            state
                .documents
                .iter()
                .all(|document| document.chunks.len() == 1)
        );

        let registry = CollectionRegistry::load(repo.path()).unwrap();
        let record = registry.show("sq-fixtures").unwrap();
        let summary = record
            .embedding
            .expect("embedding summary should be recorded");
        assert_eq!(summary.provider, "local-hash");
        assert_eq!(summary.model, "hash-terms-v1");
        assert_eq!(summary.dimensions, DEFAULT_EMBEDDING_DIMENSIONS);
        assert_eq!(summary.document_count, 2);
        assert_eq!(summary.chunk_count, 2);
        assert_eq!(summary.state_path, report.state_path);
        let source_snapshot = summary
            .source_snapshot
            .as_ref()
            .expect("embedding source snapshot should be recorded");
        assert_eq!(source_snapshot.document_count, 2);
        assert_eq!(source_snapshot.total_lines, 8);
        assert!(source_snapshot.total_size_bytes > 0);

        assert_eq!(state.source_snapshot, summary.source_snapshot);
    }

    #[test]
    fn embedding_summary_reports_stale_after_collection_refresh_changes_snapshot() {
        let repo = create_fixture_repo();
        embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

        fs::write(
            repo.path().join("fixtures/corpus/beta.md"),
            "# Beta\nrelease checklist\nvector retrieval now has fresh notes\nextra lifecycle delta\n",
        )
        .unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        let refreshed = registry.refresh("sq-fixtures").unwrap();
        let summary = refreshed
            .embedding
            .as_ref()
            .expect("embedding summary should remain recorded after refresh");
        let scan = refreshed
            .scan
            .as_ref()
            .expect("refresh should persist a scan summary");

        assert_eq!(
            compare_embedding_summary_to_scan(summary, scan),
            Some(CollectionEmbeddingFreshness::Stale)
        );
    }

    #[test]
    fn embed_collection_reuses_unchanged_documents_and_rebuilds_stale_ones() {
        let repo = create_fixture_repo();
        embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

        fs::write(
            repo.path().join("fixtures/corpus/beta.md"),
            "# Beta\nrelease checklist\nvector retrieval now has fresh notes\n",
        )
        .unwrap();

        let report =
            embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

        assert_eq!(report.reused_documents, 1);
        assert_eq!(report.rebuilt_documents, 1);
        assert_eq!(report.removed_documents, 0);
        assert_eq!(report.invalidated_documents, 0);
    }

    #[test]
    fn embed_collection_force_rebuilds_every_document() {
        let repo = create_fixture_repo();
        embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

        let report = embed_collection(
            repo.path(),
            "sq-fixtures",
            EmbeddingBuildOptions {
                force: true,
                ..EmbeddingBuildOptions::default()
            },
        )
        .unwrap();

        assert_eq!(report.reused_documents, 0);
        assert_eq!(report.rebuilt_documents, 2);
        assert_eq!(report.invalidated_documents, 0);
    }

    #[test]
    fn embed_collection_rebuilds_only_invalid_previous_documents() {
        let repo = create_fixture_repo();
        let state_path = embedding_state_path(repo.path(), "sq-fixtures");
        embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

        let mut state: CollectionEmbeddingState = load_collection_embedding_state(&state_path)
            .unwrap()
            .unwrap();
        state.documents[1].chunks[0].vector.clear();
        fs::write(
            &state_path,
            format!("{}\n", serde_json::to_string_pretty(&state).unwrap()),
        )
        .unwrap();

        let report =
            embed_collection(repo.path(), "sq-fixtures", EmbeddingBuildOptions::default()).unwrap();

        assert_eq!(report.reused_documents, 1);
        assert_eq!(report.rebuilt_documents, 1);
        assert_eq!(report.invalidated_documents, 1);
        assert_eq!(report.removed_documents, 0);
    }

    #[test]
    fn embed_collection_rejects_unknown_provider_configurations() {
        let repo = create_fixture_repo();
        let error = embed_collection(
            repo.path(),
            "sq-fixtures",
            EmbeddingBuildOptions {
                provider: "missing".to_owned(),
                ..EmbeddingBuildOptions::default()
            },
        )
        .unwrap_err();

        assert!(matches!(
            error,
            SmartQueryError::UnsupportedEmbeddingProvider { provider, .. } if provider == "missing"
        ));
    }
}
