use std::{
    collections::{BTreeMap, BTreeSet},
    env,
    ffi::{OsStr, OsString},
    fs,
    fs::OpenOptions,
    io,
    path::{Path, PathBuf},
    process::Command,
    sync::{Mutex, MutexGuard, OnceLock},
    time::{SystemTime, UNIX_EPOCH},
};

use fs2::FileExt;
use rusqlite::{Connection, OpenFlags, types::ValueRef};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use tempfile::TempDir;

#[derive(Debug, Clone, PartialEq, Eq)]
struct MarkdownSection {
    heading: String,
    title: Option<String>,
    body: String,
    quoted_body: Option<String>,
    truncation_lines: Option<usize>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
struct StatusContract {
    has_collection: bool,
    collection_file_count: Option<usize>,
    has_index: bool,
    has_models: bool,
    has_device: bool,
}

#[derive(Debug, Clone, PartialEq, Eq)]
struct SearchContract {
    docid: Option<String>,
    path: String,
    title: Option<String>,
    snippet: String,
}

#[derive(Debug, Clone, PartialEq, Eq)]
struct SearchHitKeyContract {
    docid: Option<String>,
    path: String,
    title: Option<String>,
    snippet: String,
}

#[derive(Debug, Clone, PartialEq, Eq)]
struct SearchFullBodyContract {
    docid: Option<String>,
    path: String,
    title: Option<String>,
    body: String,
}

#[derive(Debug, Clone, PartialEq)]
struct SearchScoreContract {
    score: f32,
}

#[derive(Debug, Clone, PartialEq, Eq)]
struct SearchFilesContract {
    docid: String,
    path: String,
}

#[derive(Debug, Clone, PartialEq, Eq)]
struct SearchCsvContract {
    docid: String,
    path: String,
    title: String,
    line: usize,
    snippet: String,
}

#[derive(Debug, Clone, PartialEq, Eq)]
struct SearchDefaultOutputContract {
    location: String,
    docid: String,
    title: Option<String>,
    snippet: String,
}

#[derive(Debug, Clone, PartialEq, Eq)]
struct CommandCapture {
    success: bool,
    exit_code: i32,
    stdout: String,
    stderr: String,
    raw_stdout: String,
    raw_stderr: String,
    command_argv_raw: Vec<String>,
    command_argv_effective: Vec<String>,
    command_argv: Vec<String>,
    command_binary: Option<Value>,
    invocation_cwd: String,
    runtime_env: Option<Value>,
    qmd_env: Option<Value>,
}

#[derive(Debug, Clone)]
struct QmdHarnessStateSnapshot {
    summary: Value,
    raw_config_text: Option<String>,
    normalized_config_text: Option<String>,
    parsed_config: Option<Value>,
    normalized_parsed_config: Option<Value>,
    sqlite_bytes: Option<Vec<u8>>,
}

struct HarnessWorkspace {
    dir: TempDir,
    collection_name: String,
    qmd_env_root: PathBuf,
}

struct SplitHarnessWorkspace {
    smart_query: HarnessWorkspace,
    qmd: HarnessWorkspace,
}

struct QmdTestGuard {
    _process_guard: MutexGuard<'static, ()>,
}

struct QmdProcessLock {
    _file_lock: fs::File,
}

impl HarnessWorkspace {
    fn setup() -> Result<Self, String> {
        Self::setup_with_fixture_dir("fixtures/corpus")
    }

    fn setup_with_fixture_dir(fixture_dir: &str) -> Result<Self, String> {
        let collection_name = format!(
            "sq-fixtures-side-by-side-{}",
            SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .map_err(|error| error.to_string())?
                .as_nanos()
        );
        Self::setup_with_fixture_dir_and_collection_name(fixture_dir, collection_name)
    }

    fn setup_with_fixture_dir_and_collection_name(
        fixture_dir: &str,
        collection_name: String,
    ) -> Result<Self, String> {
        let dir = tempfile::tempdir().map_err(|error| error.to_string())?;
        let qmd_env_root = dir.path().join("qmd-home");
        copy_fixture_corpus(dir.path(), fixture_dir)?;
        fs::create_dir_all(qmd_env_root.join(".config")).map_err(|error| error.to_string())?;
        fs::create_dir_all(qmd_env_root.join(".local/share")).map_err(|error| error.to_string())?;
        fs::create_dir_all(qmd_env_root.join(".local/state")).map_err(|error| error.to_string())?;
        prepare_isolated_qmd_cache(&qmd_env_root).map_err(|error| error.to_string())?;
        fs::create_dir_all(dir.path().join("state")).map_err(|error| error.to_string())?;
        fs::write(
            dir.path().join("state/collections.json"),
            format!(
                "{{\n  \"collections\": [\n    {{\n      \"name\": \"{collection_name}\",\n      \"root\": \"fixtures/corpus\",\n      \"display_root\": \".\",\n      \"glob\": \"**/*.md\"\n    }}\n  ]\n}}\n"
            ),
        )
        .map_err(|error| error.to_string())?;

        Ok(Self {
            dir,
            collection_name,
            qmd_env_root,
        })
    }

    fn path(&self) -> &Path {
        self.dir.path()
    }

    fn qmd_cache_home(&self) -> PathBuf {
        self.qmd_env_root.join(".cache")
    }

    fn configure_qmd_command<'a>(&self, command: &'a mut Command) -> &'a mut Command {
        let command = configure_qmd_invocation_context(command, self.path())
            .env("HOME", &self.qmd_env_root)
            .env("XDG_CONFIG_HOME", self.qmd_env_root.join(".config"))
            .env("XDG_DATA_HOME", self.qmd_env_root.join(".local/share"))
            .env("XDG_STATE_HOME", self.qmd_env_root.join(".local/state"))
            .env("XDG_CACHE_HOME", self.qmd_cache_home());

        if let Some(shared_models_dir) = shared_qmd_models_dir() {
            command.env("SHARED_QMD_MODELS_DIR", shared_models_dir);
        }

        command
    }
}

fn configure_qmd_invocation_context<'a>(command: &'a mut Command, cwd: &Path) -> &'a mut Command {
    command.current_dir(cwd).env("PWD", cwd)
}

fn prepare_isolated_qmd_cache(qmd_env_root: &Path) -> io::Result<()> {
    let cache_root = qmd_env_root.join(".cache");
    let qmd_cache_root = cache_root.join("qmd");
    fs::create_dir_all(&qmd_cache_root)?;

    if let Some(shared_models_dir) = shared_qmd_models_dir() {
        link_or_copy_directory(&shared_models_dir, &qmd_cache_root.join("models"))?;
    }

    Ok(())
}

fn shared_qmd_models_dir() -> Option<PathBuf> {
    env::var_os("XDG_CACHE_HOME")
        .map(PathBuf::from)
        .or_else(|| env::var_os("HOME").map(|home| PathBuf::from(home).join(".cache")))
        .map(|cache_root| cache_root.join("qmd/models"))
        .filter(|path| path.exists())
}

fn link_or_copy_directory(source: &Path, destination: &Path) -> io::Result<()> {
    if destination.exists() {
        return Ok(());
    }

    match create_directory_symlink(source, destination) {
        Ok(()) => Ok(()),
        Err(_) => copy_directory_recursively(source, destination),
    }
}

#[cfg(unix)]
fn create_directory_symlink(source: &Path, destination: &Path) -> io::Result<()> {
    std::os::unix::fs::symlink(source, destination)
}

#[cfg(windows)]
fn create_directory_symlink(source: &Path, destination: &Path) -> io::Result<()> {
    std::os::windows::fs::symlink_dir(source, destination)
}

#[cfg(not(any(unix, windows)))]
fn create_directory_symlink(_source: &Path, _destination: &Path) -> io::Result<()> {
    Err(io::Error::new(
        io::ErrorKind::Unsupported,
        "directory symlinks are unsupported on this platform",
    ))
}

fn copy_directory_recursively(source: &Path, destination: &Path) -> io::Result<()> {
    fs::create_dir_all(destination)?;

    for entry in fs::read_dir(source)? {
        let entry = entry?;
        let source_path = entry.path();
        let destination_path = destination.join(entry.file_name());
        let file_type = entry.file_type()?;

        if file_type.is_dir() {
            copy_directory_recursively(&source_path, &destination_path)?;
        } else if file_type.is_file() {
            fs::copy(&source_path, &destination_path)?;
        } else if file_type.is_symlink() {
            let resolved_source = fs::canonicalize(&source_path)?;
            if resolved_source.is_dir() {
                copy_directory_recursively(&resolved_source, &destination_path)?;
            } else {
                fs::copy(&resolved_source, &destination_path)?;
            }
        }
    }

    Ok(())
}

impl SplitHarnessWorkspace {
    fn setup_with_fixture_dir(fixture_dir: &str) -> Result<Self, String> {
        let collection_name = format!(
            "sq-fixtures-side-by-side-{}",
            SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .map_err(|error| error.to_string())?
                .as_nanos()
        );

        Ok(Self {
            smart_query: HarnessWorkspace::setup_with_fixture_dir_and_collection_name(
                fixture_dir,
                collection_name.clone(),
            )?,
            qmd: HarnessWorkspace::setup_with_fixture_dir_and_collection_name(
                fixture_dir,
                collection_name,
            )?,
        })
    }
}

impl Drop for HarnessWorkspace {
    fn drop(&mut self) {
        let mut remove = Command::new("qmd");
        let _ = self
            .configure_qmd_command(remove.current_dir(self.path()))
            .args(["collection", "remove", &self.collection_name])
            .output();
        let mut cleanup = Command::new("qmd");
        let _ = self
            .configure_qmd_command(cleanup.current_dir(self.path()))
            .arg("cleanup")
            .output();
    }
}

#[test]
fn qmd_harness_cache_home_stays_workspace_local() -> Result<(), String> {
    let harness = HarnessWorkspace::setup()?;
    assert_eq!(
        harness.qmd_cache_home(),
        harness.path().join("qmd-home/.cache")
    );
    assert!(harness.qmd_cache_home().starts_with(harness.path()));
    assert!(harness.qmd_cache_home().join("qmd").exists());
    Ok(())
}

#[test]
fn qmd_harness_state_snapshot_reports_parsed_config_hash_relation() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let snapshot = capture_qmd_harness_state_snapshot(&harness, "after-update")?;
    let config = snapshot
        .summary
        .get("config")
        .and_then(Value::as_object)
        .ok_or_else(|| "missing config summary".to_owned())?;
    let sqlite = snapshot
        .summary
        .get("sqlite")
        .and_then(Value::as_object)
        .ok_or_else(|| "missing sqlite summary".to_owned())?;

    assert!(
        config
            .get("parsed_digest")
            .and_then(Value::as_str)
            .is_some()
    );
    assert!(
        config
            .get("normalized_parsed_digest")
            .and_then(Value::as_str)
            .is_some()
    );
    assert!(matches!(
        sqlite
            .get("store_config_hash_match")
            .and_then(Value::as_str),
        Some("parsed-config-digest") | Some("normalized-parsed-config-digest")
    ));

    Ok(())
}

#[test]
fn qmd_harness_state_snapshot_reports_manifest_file_digests() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let snapshot = capture_qmd_harness_state_snapshot(&harness, "after-update")?;
    let manifest = snapshot
        .summary
        .get("qmd_home_manifest")
        .and_then(Value::as_array)
        .ok_or_else(|| "missing qmd_home_manifest".to_owned())?;

    let config_entry = manifest
        .iter()
        .filter_map(Value::as_object)
        .find(|entry| entry.get("path").and_then(Value::as_str) == Some(".config/qmd/index.yml"))
        .ok_or_else(|| "missing .config/qmd/index.yml manifest entry".to_owned())?;
    assert!(
        config_entry
            .get("raw_sha256")
            .and_then(Value::as_str)
            .is_some()
    );
    assert!(
        config_entry
            .get("normalized_sha256")
            .and_then(Value::as_str)
            .is_some()
    );

    let sqlite_entry = manifest
        .iter()
        .filter_map(Value::as_object)
        .find(|entry| entry.get("path").and_then(Value::as_str) == Some(".cache/qmd/index.sqlite"))
        .ok_or_else(|| "missing .cache/qmd/index.sqlite manifest entry".to_owned())?;
    assert!(
        sqlite_entry
            .get("raw_sha256")
            .and_then(Value::as_str)
            .is_some()
    );

    Ok(())
}

#[test]
fn qmd_harness_state_snapshot_reports_workspace_manifest_without_qmd_home() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let snapshot = capture_qmd_harness_state_snapshot(&harness, "after-update")?;
    let manifest = snapshot
        .summary
        .get("workspace_manifest")
        .and_then(Value::as_array)
        .ok_or_else(|| "missing workspace_manifest".to_owned())?;

    assert!(manifest.iter().filter_map(Value::as_object).any(|entry| {
        entry.get("path").and_then(Value::as_str) == Some("state")
            && entry.get("kind").and_then(Value::as_str) == Some("dir")
    }));
    let collections_entry = manifest
        .iter()
        .filter_map(Value::as_object)
        .find(|entry| entry.get("path").and_then(Value::as_str) == Some("state/collections.json"))
        .ok_or_else(|| "missing state/collections.json workspace manifest entry".to_owned())?;
    assert!(
        collections_entry
            .get("raw_sha256")
            .and_then(Value::as_str)
            .is_some()
    );
    assert!(
        collections_entry
            .get("normalized_sha256")
            .and_then(Value::as_str)
            .is_some()
    );
    assert!(!manifest.iter().filter_map(Value::as_object).any(|entry| {
        entry
            .get("path")
            .and_then(Value::as_str)
            .map(|path| path == "qmd-home" || path.starts_with("qmd-home/"))
            .unwrap_or(false)
    }));

    Ok(())
}

#[test]
fn qmd_harness_state_snapshot_reports_vector_index_table_rows() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let snapshot = capture_qmd_harness_state_snapshot(&harness, "after-update")?;
    let sqlite_summary = snapshot
        .summary
        .get("sqlite")
        .and_then(Value::as_object)
        .and_then(|sqlite| sqlite.get("summary"))
        .and_then(Value::as_object)
        .ok_or_else(|| "missing sqlite summary".to_owned())?;
    let row_counts = sqlite_summary
        .get("row_counts")
        .and_then(Value::as_object)
        .ok_or_else(|| "missing sqlite row_counts".to_owned())?;

    let vectors_vec_info = sqlite_summary
        .get("vectors_vec_info")
        .and_then(Value::as_array)
        .ok_or_else(|| "missing vectors_vec_info rows".to_owned())?;
    assert_eq!(
        vectors_vec_info.len(),
        row_counts
            .get("vectors_vec_info")
            .and_then(Value::as_u64)
            .unwrap_or_default() as usize
    );

    let vectors_vec_rowids = sqlite_summary
        .get("vectors_vec_rowids")
        .and_then(Value::as_array)
        .ok_or_else(|| "missing vectors_vec_rowids rows".to_owned())?;
    assert_eq!(
        vectors_vec_rowids.len(),
        row_counts
            .get("vectors_vec_rowids")
            .and_then(Value::as_u64)
            .unwrap_or_default() as usize
    );

    let vectors_vec_chunks = sqlite_summary
        .get("vectors_vec_chunks")
        .and_then(Value::as_array)
        .ok_or_else(|| "missing vectors_vec_chunks rows".to_owned())?;
    assert_eq!(
        vectors_vec_chunks.len(),
        row_counts
            .get("vectors_vec_chunks")
            .and_then(Value::as_u64)
            .unwrap_or_default() as usize
    );
    if let Some(first_chunk) = vectors_vec_chunks.first().and_then(Value::as_object) {
        assert!(first_chunk.values().any(|value| {
            value
                .as_object()
                .map(|object| {
                    object.get("size").and_then(Value::as_u64).is_some()
                        && object.get("bytes_sha256").and_then(Value::as_str).is_some()
                })
                .unwrap_or(false)
        }));
    }

    let vectors_vec_vector_chunks = sqlite_summary
        .get("vectors_vec_vector_chunks00")
        .and_then(Value::as_array)
        .ok_or_else(|| "missing vectors_vec_vector_chunks00 rows".to_owned())?;
    assert_eq!(
        vectors_vec_vector_chunks.len(),
        row_counts
            .get("vectors_vec_vector_chunks00")
            .and_then(Value::as_u64)
            .unwrap_or_default() as usize
    );

    let vector_index_semantics = sqlite_summary
        .get("vector_index_semantics")
        .and_then(Value::as_object)
        .ok_or_else(|| "missing vector_index_semantics summary".to_owned())?;
    assert!(
        vector_index_semantics
            .get("exists")
            .and_then(Value::as_bool)
            .is_some()
    );
    if let Some(first_chunk) = vectors_vec_chunks.first().and_then(Value::as_object) {
        let validity = first_chunk
            .get("validity")
            .and_then(Value::as_object)
            .ok_or_else(|| "missing vectors_vec_chunks.validity summary".to_owned())?;
        assert_eq!(
            validity.get("encoding").and_then(Value::as_str),
            Some("bitset-lsb")
        );
        assert!(
            validity
                .get("set_bit_count")
                .and_then(Value::as_u64)
                .is_some()
        );

        let rowids = first_chunk
            .get("rowids")
            .and_then(Value::as_object)
            .ok_or_else(|| "missing vectors_vec_chunks.rowids summary".to_owned())?;
        assert_eq!(
            rowids.get("encoding").and_then(Value::as_str),
            Some("u64le-array")
        );
        assert!(
            rowids
                .get("nonzero_count")
                .and_then(Value::as_u64)
                .is_some()
        );
    }

    Ok(())
}

#[test]
fn select_replay_query_lines_filters_requested_routed_prefixes() {
    let query = "intent: compare\nlex: trustworthy retrieval\nvec: retrieval methods\nHYDE: cargo\nexpand: retrieval\nplain tail";

    assert_eq!(
        select_replay_query_lines(query, &["intent:", "lex:"]),
        "intent: compare\nlex: trustworthy retrieval"
    );
    assert_eq!(
        select_replay_query_lines(query, &["intent:", "vec:", "hyde:"]),
        "intent: compare\nvec: retrieval methods\nHYDE: cargo"
    );
}

#[test]
fn multi_get_markdown_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_markdown_matches_live_qmd(
        &harness,
        &format!("qmd://{}/*.md", harness.collection_name),
        "4",
    )
}

#[test]
fn multi_get_files_matches_live_qmd_output() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "multi-get",
            "--files",
            &format!("qmd://{}/*.md", harness.collection_name),
            "-l",
            "4",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "multi-get",
            &format!("qmd://{}/*.md", harness.collection_name),
            "--files",
            "-l",
            "4",
        ],
    )?;

    assert_eq!(
        normalize_output_lines(&smart_query_output),
        normalize_output_lines(&qmd_output)
    );

    Ok(())
}

#[test]
fn multi_get_csv_matches_live_qmd_output() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "multi-get",
            "--csv",
            &format!("qmd://{}/*.md", harness.collection_name),
            "-l",
            "4",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "multi-get",
            &format!("qmd://{}/*.md", harness.collection_name),
            "--csv",
            "-l",
            "4",
        ],
    )?;

    assert_eq!(smart_query_output, qmd_output);

    Ok(())
}

#[test]
fn multi_get_xml_matches_live_qmd_output() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "multi-get",
            "--xml",
            &format!("qmd://{}/*.md", harness.collection_name),
            "-l",
            "4",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "multi-get",
            &format!("qmd://{}/*.md", harness.collection_name),
            "--xml",
            "-l",
            "4",
        ],
    )?;

    assert_eq!(smart_query_output, qmd_output);

    Ok(())
}

#[test]
fn multi_get_blocky_corpus_outputs_match_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    assert_multi_get_outputs_match_live_qmd_on_fixture("fixtures/corpus-search-blocks")
}

#[test]
fn multi_get_blocky_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-blocks")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/block-notes.md,qmd://{}/code-walkthrough.md,qmd://{}/quote-journal.md",
        harness.collection_name, harness.collection_name, harness.collection_name
    );
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, &target, "20")
}

#[test]
fn multi_get_listy_corpus_outputs_match_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    assert_multi_get_outputs_match_live_qmd_on_fixture("fixtures/corpus-search-lists")
}

#[test]
fn multi_get_listy_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-lists")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/rollout-plan.md,qmd://{}/checklist-log.md,qmd://{}/mapping-rundown.md",
        harness.collection_name, harness.collection_name, harness.collection_name
    );
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, &target, "20")
}

#[test]
fn multi_get_tabley_corpus_outputs_match_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    assert_multi_get_outputs_match_live_qmd_on_fixture("fixtures/corpus-search-tables")
}

#[test]
fn multi_get_tabley_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-tables")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/mapping-matrix.md,qmd://{}/owner-matrix.md,qmd://{}/release-table.md",
        harness.collection_name, harness.collection_name, harness.collection_name
    );
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, &target, "20")
}

#[test]
fn multi_get_linky_corpus_outputs_match_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    assert_multi_get_outputs_match_live_qmd_on_fixture("fixtures/corpus-search-links")
}

#[test]
fn multi_get_linky_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-links")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/inline-links.md,qmd://{}/reference-links.md,qmd://{}/autolink-log.md",
        harness.collection_name, harness.collection_name, harness.collection_name
    );
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, &target, "20")
}

#[test]
fn multi_get_sectiony_corpus_outputs_match_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    assert_multi_get_outputs_match_live_qmd_on_fixture("fixtures/corpus-search-sections")
}

#[test]
fn multi_get_sectiony_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-sections")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/registry-chapters.md,qmd://{}/milestone-guide.md,qmd://{}/handoff-sections.md",
        harness.collection_name, harness.collection_name, harness.collection_name
    );
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, &target, "20")
}

#[test]
fn multi_get_inliney_corpus_outputs_match_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    assert_multi_get_outputs_match_live_qmd_on_fixture("fixtures/corpus-search-inline")
}

#[test]
fn multi_get_inliney_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-inline")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/emphasis-notes.md,qmd://{}/code-spans.md,qmd://{}/escape-hatches.md",
        harness.collection_name, harness.collection_name, harness.collection_name
    );
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, &target, "20")
}

#[test]
fn multi_get_footnotey_corpus_outputs_match_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    assert_multi_get_outputs_match_live_qmd_on_fixture("fixtures/corpus-search-footnotes")
}

#[test]
fn multi_get_footnotey_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-footnotes")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/supporting-notes.md,qmd://{}/citation-journal.md,qmd://{}/backreference-notes.md",
        harness.collection_name, harness.collection_name, harness.collection_name
    );
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, &target, "20")
}

#[test]
fn multi_get_pathy_recursive_glob_outputs_match_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    assert_multi_get_outputs_match_live_qmd_on_fixture_target(
        "fixtures/corpus-search-paths",
        "20",
        |harness| format!("qmd://{}/**/*.md", harness.collection_name),
    )
}

#[test]
fn multi_get_pathy_recursive_glob_raw_markdown_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/**/*.md", harness.collection_name);
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, &target, "20")
}

#[test]
fn multi_get_pathy_explicit_qmd_list_outputs_match_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    assert_multi_get_outputs_match_live_qmd_on_fixture_target(
        "fixtures/corpus-search-paths",
        "20",
        |harness| {
            format!(
                "qmd://{}/nested/deeper/ordering.md,qmd://{}/root-overview.md,qmd://{}/nested/guide.md",
                harness.collection_name, harness.collection_name, harness.collection_name
            )
        },
    )
}

#[test]
fn multi_get_pathy_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/nested/deeper/ordering.md,qmd://{}/root-overview.md,qmd://{}/nested/guide.md",
        harness.collection_name, harness.collection_name, harness.collection_name
    );
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, &target, "20")
}

#[test]
fn multi_get_pathy_bare_collection_relative_explicit_list_outputs_match_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    assert_multi_get_outputs_match_live_qmd_on_fixture_target(
        "fixtures/corpus-search-paths",
        "20",
        |_| "nested/deeper/ordering.md,root-overview.md,nested/guide.md".to_owned(),
    )
}

#[test]
fn multi_get_pathy_bare_collection_relative_explicit_list_raw_markdown_matches_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    let target = "nested/deeper/ordering.md,root-overview.md,nested/guide.md";
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, target, "20")
}

#[test]
fn multi_get_pathy_segment_glob_outputs_match_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    assert_multi_get_outputs_match_live_qmd_on_fixture_target(
        "fixtures/corpus-search-paths",
        "20",
        |harness| format!("qmd://{}/nested/*.md", harness.collection_name),
    )
}

#[test]
fn multi_get_pathy_single_wildcard_directory_glob_outputs_match_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    assert_multi_get_outputs_match_live_qmd_on_fixture_target(
        "fixtures/corpus-search-paths",
        "20",
        |harness| format!("qmd://{}/*/*.md", harness.collection_name),
    )
}

#[test]
fn multi_get_pathy_segment_glob_raw_markdown_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/nested/*.md", harness.collection_name);
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, &target, "20")
}

#[test]
fn multi_get_pathy_single_wildcard_directory_glob_raw_markdown_matches_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/*/*.md", harness.collection_name);
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, &target, "20")
}

#[test]
fn multi_get_pathy_single_explicit_qmd_target_raw_markdown_matches_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/nested/guide.md", harness.collection_name);
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, &target, "20")
}

#[test]
fn multi_get_pathy_root_and_nested_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/nested/guide.md,qmd://{}/root-overview.md",
        harness.collection_name, harness.collection_name
    );
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, &target, "20")
}

#[test]
fn multi_get_path_blocky_recursive_glob_outputs_match_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    assert_multi_get_outputs_match_live_qmd_on_fixture_target(
        "fixtures/corpus-multi-get-path-blocks",
        "20",
        |harness| format!("qmd://{}/**/*.md", harness.collection_name),
    )
}

#[test]
fn multi_get_path_blocky_recursive_glob_raw_markdown_matches_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness =
        HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-path-blocks")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/**/*.md", harness.collection_name);
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, &target, "20")
}

#[test]
fn multi_get_path_blocky_recursive_glob_raw_markdown_truncation_matches_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness =
        HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-path-blocks")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/**/*.md", harness.collection_name);
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, &target, "4")
}

#[test]
fn multi_get_path_blocky_recursive_glob_markdown_max_bytes_matches_live_qmd_skip_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness =
        HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-path-blocks")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/**/*.md", harness.collection_name);
    let smart_query_output = run_smart_query(
        harness.path(),
        &["multi-get", "--md", &target, "--max-bytes", "175"],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &["multi-get", &target, "--md", "--max-bytes", "175"],
    )?;

    let smart_sections = parse_markdown_sections(&smart_query_output);
    let qmd_sections = parse_markdown_sections(&qmd_output);

    assert_eq!(smart_sections, qmd_sections);
    assert_eq!(smart_sections.len(), 3);
    assert_eq!(smart_sections[0].heading, "root-overview.md");
    assert_eq!(smart_sections[0].title, None);
    assert_eq!(
        smart_sections[0].quoted_body.as_deref(),
        Some("File too large (0KB > 0KB). Use 'qmd get root-overview.md' to retrieve.")
    );
    assert_eq!(smart_sections[1].heading, "nested/guide.md");
    assert_eq!(smart_sections[1].title.as_deref(), Some("Nested Guide"));
    assert_eq!(smart_sections[2].heading, "nested/deeper/ordering.md");
    assert_eq!(smart_sections[2].title.as_deref(), Some("ordering.md"));
    assert_eq!(
        smart_sections[2].quoted_body.as_deref(),
        Some("File too large (0KB > 0KB). Use 'qmd get nested/deeper/ordering.md' to retrieve.")
    );

    Ok(())
}

#[test]
fn multi_get_path_blocky_explicit_qmd_list_outputs_match_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    assert_multi_get_outputs_match_live_qmd_on_fixture_target(
        "fixtures/corpus-multi-get-path-blocks",
        "20",
        |harness| {
            format!(
                "qmd://{}/nested/deeper/ordering.md,qmd://{}/root-overview.md,qmd://{}/nested/guide.md",
                harness.collection_name, harness.collection_name, harness.collection_name
            )
        },
    )
}

#[test]
fn multi_get_path_blocky_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness =
        HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-path-blocks")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/nested/deeper/ordering.md,qmd://{}/root-overview.md,qmd://{}/nested/guide.md",
        harness.collection_name, harness.collection_name, harness.collection_name
    );
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, &target, "20")
}

#[test]
fn multi_get_path_blocky_bare_collection_relative_explicit_list_outputs_match_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    assert_multi_get_outputs_match_live_qmd_on_fixture_target(
        "fixtures/corpus-multi-get-path-blocks",
        "20",
        |_| "nested/deeper/ordering.md,root-overview.md,nested/guide.md".to_owned(),
    )
}

#[test]
fn multi_get_path_blocky_bare_collection_relative_explicit_list_raw_markdown_matches_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness =
        HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-path-blocks")?;
    prepare_qmd_collection(&harness)?;

    let target = "nested/deeper/ordering.md,root-overview.md,nested/guide.md";
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, target, "20")
}

#[test]
fn multi_get_path_blocky_explicit_qmd_list_raw_markdown_truncation_matches_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness =
        HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-path-blocks")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/nested/deeper/ordering.md,qmd://{}/root-overview.md,qmd://{}/nested/guide.md",
        harness.collection_name, harness.collection_name, harness.collection_name
    );
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, &target, "4")
}

#[test]
fn multi_get_path_blocky_explicit_qmd_list_markdown_max_bytes_matches_live_qmd_skip_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness =
        HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-path-blocks")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/nested/deeper/ordering.md,qmd://{}/root-overview.md,qmd://{}/nested/guide.md",
        harness.collection_name, harness.collection_name, harness.collection_name
    );
    let smart_query_output = run_smart_query(
        harness.path(),
        &["multi-get", "--md", &target, "--max-bytes", "175"],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &["multi-get", &target, "--md", "--max-bytes", "175"],
    )?;

    let smart_sections = parse_markdown_sections(&smart_query_output);
    let qmd_sections = parse_markdown_sections(&qmd_output);

    assert_eq!(smart_sections, qmd_sections);
    assert_eq!(smart_sections.len(), 3);
    assert_eq!(
        smart_sections[0].heading,
        format!(
            "qmd://{}/nested/deeper/ordering.md",
            harness.collection_name
        )
    );
    assert_eq!(smart_sections[0].title.as_deref(), Some("ordering.md"));
    assert_eq!(
        smart_sections[0].quoted_body.as_deref(),
        Some(
            format!(
                "File too large (0KB > 0KB). Use 'qmd get qmd://{}/nested/deeper/ordering.md' to retrieve.",
                harness.collection_name
            )
            .as_str()
        )
    );
    assert_eq!(
        smart_sections[1].heading,
        format!("qmd://{}/root-overview.md", harness.collection_name)
    );
    assert_eq!(smart_sections[1].title.as_deref(), Some("root-overview.md"));
    assert_eq!(
        smart_sections[1].quoted_body.as_deref(),
        Some(
            format!(
                "File too large (0KB > 0KB). Use 'qmd get qmd://{}/root-overview.md' to retrieve.",
                harness.collection_name
            )
            .as_str()
        )
    );
    assert_eq!(
        smart_sections[2].heading,
        format!("qmd://{}/nested/guide.md", harness.collection_name)
    );
    assert_eq!(smart_sections[2].title.as_deref(), Some("Nested Guide"));

    Ok(())
}

#[test]
fn multi_get_path_blocky_segment_glob_outputs_match_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    assert_multi_get_outputs_match_live_qmd_on_fixture_target(
        "fixtures/corpus-multi-get-path-blocks",
        "20",
        |harness| format!("qmd://{}/nested/*.md", harness.collection_name),
    )
}

#[test]
fn multi_get_path_blocky_single_wildcard_directory_glob_outputs_match_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    assert_multi_get_outputs_match_live_qmd_on_fixture_target(
        "fixtures/corpus-multi-get-path-blocks",
        "20",
        |harness| format!("qmd://{}/*/*.md", harness.collection_name),
    )
}

#[test]
fn multi_get_path_blocky_segment_glob_raw_markdown_matches_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness =
        HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-path-blocks")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/nested/*.md", harness.collection_name);
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, &target, "20")
}

#[test]
fn multi_get_path_blocky_single_wildcard_directory_glob_raw_markdown_matches_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness =
        HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-path-blocks")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/*/*.md", harness.collection_name);
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, &target, "20")
}

#[test]
fn multi_get_path_blocky_single_explicit_qmd_target_raw_markdown_matches_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness =
        HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-path-blocks")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/nested/guide.md", harness.collection_name);
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, &target, "20")
}

#[test]
fn multi_get_path_blocky_root_and_nested_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness =
        HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-path-blocks")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/nested/guide.md,qmd://{}/root-overview.md",
        harness.collection_name, harness.collection_name
    );
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, &target, "20")
}

#[test]
fn multi_get_path_blocky_single_missing_explicit_qmd_target_matches_live_qmd_no_match_behavior()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness =
        HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-path-blocks")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/nested/missing.md", harness.collection_name);
    let smart_query =
        run_smart_query_capture(harness.path(), &["multi-get", "--md", &target, "-l", "20"])?;
    let qmd = run_qmd_capture_harness(&harness, &["multi-get", &target, "--md", "-l", "20"])?;

    assert_eq!(smart_query.success, qmd.success);
    assert_eq!(smart_query.stdout, qmd.stdout);
    assert_eq!(smart_query.stderr, qmd.stderr);

    Ok(())
}

#[test]
fn multi_get_path_blocky_single_explicit_line_suffixed_qmd_target_matches_live_qmd_no_match_behavior()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness =
        HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-path-blocks")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/nested/guide.md:2", harness.collection_name);
    let smart_query_error = run_smart_query_expect_failure(
        harness.path(),
        &["multi-get", "--md", &target, "-l", "20"],
    )?;
    let qmd_error =
        run_qmd_expect_failure_harness(&harness, &["multi-get", &target, "--md", "-l", "20"])?;

    assert_eq!(smart_query_error, qmd_error);
    assert_eq!(
        smart_query_error,
        format!("No files matched pattern: {target}")
    );

    Ok(())
}

#[test]
fn multi_get_path_blocky_mixed_existing_and_missing_explicit_qmd_targets_match_live_qmd_missing_file_behavior()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness =
        HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-path-blocks")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/root-overview.md,qmd://{}/nested/missing.md",
        harness.collection_name, harness.collection_name
    );
    let smart_query =
        run_smart_query_capture(harness.path(), &["multi-get", "--md", &target, "-l", "20"])?;
    let qmd = run_qmd_capture_harness(&harness, &["multi-get", &target, "--md", "-l", "20"])?;

    assert_eq!(smart_query.success, qmd.success);
    assert_eq!(smart_query.stdout, qmd.stdout);
    assert_eq!(smart_query.stderr, qmd.stderr);

    Ok(())
}

#[test]
fn multi_get_pathy_single_missing_explicit_qmd_target_matches_live_qmd_no_match_behavior()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/nested/missing.md", harness.collection_name);
    let smart_query =
        run_smart_query_capture(harness.path(), &["multi-get", "--md", &target, "-l", "20"])?;
    let qmd = run_qmd_capture_harness(&harness, &["multi-get", &target, "--md", "-l", "20"])?;

    assert_eq!(smart_query.success, qmd.success);
    assert_eq!(smart_query.stdout, qmd.stdout);
    assert_eq!(smart_query.stderr, qmd.stderr);

    Ok(())
}

#[test]
fn multi_get_pathy_single_explicit_line_suffixed_qmd_target_matches_live_qmd_no_match_behavior()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/nested/guide.md:2", harness.collection_name);
    let smart_query_error = run_smart_query_expect_failure(
        harness.path(),
        &["multi-get", "--md", &target, "-l", "20"],
    )?;
    let qmd_error =
        run_qmd_expect_failure_harness(&harness, &["multi-get", &target, "--md", "-l", "20"])?;

    assert_eq!(smart_query_error, qmd_error);
    assert_eq!(
        smart_query_error,
        format!("No files matched pattern: {target}")
    );

    Ok(())
}

#[test]
fn multi_get_pathy_mixed_existing_and_missing_explicit_qmd_targets_match_live_qmd_missing_file_behavior()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/root-overview.md,qmd://{}/nested/missing.md",
        harness.collection_name, harness.collection_name
    );
    let smart_query =
        run_smart_query_capture(harness.path(), &["multi-get", "--md", &target, "-l", "20"])?;
    let qmd = run_qmd_capture_harness(&harness, &["multi-get", &target, "--md", "-l", "20"])?;

    assert_eq!(smart_query.success, qmd.success);
    assert_eq!(smart_query.stdout, qmd.stdout);
    assert_eq!(smart_query.stderr, qmd.stderr);

    Ok(())
}

#[test]
fn multi_get_recursive_glob_outputs_match_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-nested")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/**/*.md", harness.collection_name);
    assert_multi_get_outputs_match_live_qmd(&harness, &target, "3")
}

#[test]
fn multi_get_recursive_glob_raw_markdown_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-nested")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/**/*.md", harness.collection_name);
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, &target, "3")
}

#[test]
fn multi_get_nested_explicit_qmd_list_outputs_match_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-nested")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/nested/child.md,qmd://{}/root.md",
        harness.collection_name, harness.collection_name
    );
    assert_multi_get_outputs_match_live_qmd(&harness, &target, "3")
}

#[test]
fn multi_get_nested_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-nested")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/nested/child.md,qmd://{}/root.md",
        harness.collection_name, harness.collection_name
    );
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, &target, "3")
}

#[test]
fn multi_get_markdown_max_bytes_matches_live_qmd_skip_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;
    let target = format!("qmd://{}/*.md", harness.collection_name);

    let smart_query_output = run_smart_query(
        harness.path(),
        &["multi-get", "--md", &target, "--max-bytes", "124"],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &["multi-get", &target, "--md", "--max-bytes", "124"],
    )?;

    let smart_sections = parse_markdown_sections(&smart_query_output);
    let qmd_sections = parse_markdown_sections(&qmd_output);

    assert_eq!(smart_sections, qmd_sections);
    assert_eq!(smart_sections.len(), 2);
    assert_eq!(smart_sections[1].heading, "release-checklist.md");
    assert_eq!(smart_sections[1].title, None);
    assert_eq!(
        smart_sections[1].quoted_body.as_deref(),
        Some("File too large (0KB > 0KB). Use 'qmd get release-checklist.md' to retrieve.")
    );

    Ok(())
}

#[test]
fn multi_get_files_max_bytes_matches_live_qmd_skip_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;
    let target = format!("qmd://{}/*.md", harness.collection_name);

    let smart_query_output = run_smart_query(
        harness.path(),
        &["multi-get", "--files", &target, "--max-bytes", "124"],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &["multi-get", &target, "--files", "--max-bytes", "124"],
    )?;

    assert_eq!(
        normalize_output_lines(&smart_query_output),
        normalize_output_lines(&qmd_output)
    );
    assert_eq!(
        normalize_output_lines(&smart_query_output),
        vec!["memory-notes.md", "release-checklist.md,[SKIPPED]"]
    );

    Ok(())
}

#[test]
fn multi_get_json_max_bytes_matches_live_qmd_skip_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;
    let target = format!("qmd://{}/*.md", harness.collection_name);

    let smart_query_output = run_smart_query(
        harness.path(),
        &["multi-get", "--json", &target, "--max-bytes", "124"],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &["multi-get", &target, "--json", "--max-bytes", "124"],
    )?;

    let smart_value: Value =
        serde_json::from_str(&smart_query_output).map_err(|error| error.to_string())?;
    let qmd_value: Value = serde_json::from_str(&qmd_output).map_err(|error| error.to_string())?;

    assert_eq!(smart_value, qmd_value);
    assert_eq!(smart_value[1]["title"], "release-checklist.md");
    assert_eq!(smart_value[1]["skipped"], true);
    assert_eq!(
        smart_value[1]["reason"],
        "File too large (0KB > 0KB). Use 'qmd get release-checklist.md' to retrieve."
    );

    Ok(())
}

#[test]
fn multi_get_csv_max_bytes_matches_live_qmd_skip_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;
    let target = format!("qmd://{}/*.md", harness.collection_name);

    let smart_query_output = run_smart_query(
        harness.path(),
        &["multi-get", "--csv", &target, "--max-bytes", "124"],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &["multi-get", &target, "--csv", "--max-bytes", "124"],
    )?;

    assert_eq!(smart_query_output, qmd_output);
    assert!(smart_query_output.contains(",release-checklist.md,,true,File too large (0KB > 0KB). Use 'qmd get release-checklist.md' to retrieve."));

    Ok(())
}

#[test]
fn multi_get_xml_max_bytes_matches_live_qmd_skip_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;
    let target = format!("qmd://{}/*.md", harness.collection_name);

    let smart_query_output = run_smart_query(
        harness.path(),
        &["multi-get", "--xml", &target, "--max-bytes", "124"],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &["multi-get", &target, "--xml", "--max-bytes", "124"],
    )?;

    assert_eq!(smart_query_output, qmd_output);
    assert!(smart_query_output.contains(
        "<reason>File too large (0KB &gt; 0KB). Use &apos;qmd get release-checklist.md&apos; to retrieve.</reason>"
    ));

    Ok(())
}

#[test]
fn multi_get_line_suffixed_glob_matches_live_qmd_no_match_behavior() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/*.md:2", harness.collection_name);
    let smart_query_error =
        run_smart_query_expect_failure(harness.path(), &["multi-get", "--md", &target, "-l", "4"])?;
    let qmd_error =
        run_qmd_expect_failure_harness(&harness, &["multi-get", &target, "--md", "-l", "4"])?;

    assert_eq!(smart_query_error, qmd_error);
    assert_eq!(
        smart_query_error,
        format!("No files matched pattern: {target}")
    );

    Ok(())
}

#[test]
fn multi_get_line_suffixed_glob_and_existing_explicit_qmd_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        &format!(
            "qmd://{}/*.md:2,qmd://{}/search-playbook.md",
            harness.collection_name, harness.collection_name
        ),
        "20",
    )
}

#[test]
fn multi_get_line_suffixed_glob_and_existing_explicit_bare_collection_relative_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(&harness, "*.md:2,search-playbook.md", "20")
}

#[test]
fn multi_get_line_suffixed_glob_existing_and_missing_explicit_qmd_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        &format!(
            "qmd://{}/*.md:2,qmd://{}/search-playbook.md,qmd://{}/missing.md",
            harness.collection_name, harness.collection_name, harness.collection_name
        ),
        "20",
    )
}

#[test]
fn multi_get_line_suffixed_glob_existing_and_missing_bare_collection_relative_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        "*.md:2,search-playbook.md,missing.md",
        "20",
    )
}

#[test]
fn multi_get_line_suffixed_glob_and_missing_explicit_qmd_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        &format!(
            "qmd://{}/*.md:2,qmd://{}/missing.md",
            harness.collection_name, harness.collection_name
        ),
        "20",
    )
}

#[test]
fn multi_get_line_suffixed_glob_and_missing_bare_collection_relative_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(&harness, "*.md:2,missing.md", "20")
}

#[test]
fn multi_get_line_suffixed_glob_and_line_suffixed_explicit_qmd_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        &format!(
            "qmd://{}/*.md:2,qmd://{}/registry-health.md:2",
            harness.collection_name, harness.collection_name
        ),
        "20",
    )
}

#[test]
fn multi_get_line_suffixed_glob_and_line_suffixed_bare_collection_relative_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        "*.md:2,registry-health.md:2",
        "20",
    )
}

#[test]
fn multi_get_expanded_corpus_markdown_glob_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_markdown_matches_live_qmd(
        &harness,
        &format!("qmd://{}/*.md", harness.collection_name),
        "4",
    )
}

#[test]
fn multi_get_single_explicit_qmd_target_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-nested")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_markdown_matches_live_qmd(
        &harness,
        &format!("qmd://{}/nested/child.md", harness.collection_name),
        "3",
    )
}

#[test]
fn multi_get_single_explicit_qmd_target_outputs_match_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-nested")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/nested/child.md", harness.collection_name);
    assert_multi_get_outputs_match_live_qmd(&harness, &target, "3")
}

#[test]
fn multi_get_single_explicit_qmd_target_raw_markdown_matches_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-nested")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/nested/child.md", harness.collection_name);
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, &target, "3")
}

#[test]
fn multi_get_repeated_positional_targets_follow_live_qmd_first_target_behavior()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let first = format!("qmd://{}/memory-notes.md", harness.collection_name);
    let second = format!("qmd://{}/release-checklist.md", harness.collection_name);

    let smart_query = run_smart_query_raw(
        harness.path(),
        &["multi-get", "--md", &first, &second, "-l", "3"],
    )?;
    let qmd = run_qmd_raw_harness(&harness, &["multi-get", &first, &second, "--md", "-l", "3"])?;

    assert_eq!(smart_query, qmd);

    Ok(())
}

#[test]
fn multi_get_single_explicit_line_suffixed_qmd_target_matches_live_qmd_no_match_behavior()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-nested")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/nested/child.md:2", harness.collection_name);
    let smart_query_error =
        run_smart_query_expect_failure(harness.path(), &["multi-get", "--md", &target, "-l", "3"])?;
    let qmd_error =
        run_qmd_expect_failure_harness(&harness, &["multi-get", &target, "--md", "-l", "3"])?;

    assert_eq!(smart_query_error, qmd_error);
    assert_eq!(
        smart_query_error,
        format!("No files matched pattern: {target}")
    );

    Ok(())
}

#[test]
fn multi_get_single_bare_collection_relative_line_target_matches_live_qmd_no_match_behavior()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-nested")?;
    prepare_qmd_collection(&harness)?;

    let target = "nested/child.md:2";
    let smart_query =
        run_smart_query_capture(harness.path(), &["multi-get", "--md", target, "-l", "3"])?;
    let qmd = run_qmd_capture_harness(&harness, &["multi-get", target, "--md", "-l", "3"])?;

    assert_eq!(smart_query.success, qmd.success);
    assert_eq!(smart_query.stdout, qmd.stdout);
    assert_eq!(smart_query.stderr, qmd.stderr);

    Ok(())
}

#[test]
fn multi_get_single_explicit_line_suffixed_qmd_target_matches_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-nested")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/nested/child.md:2", harness.collection_name);
    assert_multi_get_failure_exit_code_matches_live_qmd(&harness, &target, "3")
}

#[test]
fn multi_get_single_bare_collection_relative_line_target_matches_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-nested")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(&harness, "nested/child.md:2", "3")
}

#[test]
fn multi_get_nested_explicit_qmd_list_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-nested")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_markdown_matches_live_qmd(
        &harness,
        &format!(
            "qmd://{}/nested/child.md,qmd://{}/root.md",
            harness.collection_name, harness.collection_name
        ),
        "3",
    )
}

#[test]
fn multi_get_single_missing_explicit_qmd_target_matches_live_qmd_no_match_behavior()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-nested")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/nested/missing.md", harness.collection_name);
    let smart_query =
        run_smart_query_capture(harness.path(), &["multi-get", "--md", &target, "-l", "3"])?;
    let qmd = run_qmd_capture_harness(&harness, &["multi-get", &target, "--md", "-l", "3"])?;

    assert_eq!(smart_query.success, qmd.success);
    assert_eq!(smart_query.stdout, qmd.stdout);
    assert_eq!(smart_query.stderr, qmd.stderr);

    Ok(())
}

#[test]
fn multi_get_single_missing_bare_collection_relative_target_matches_live_qmd_no_match_behavior()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-nested")?;
    prepare_qmd_collection(&harness)?;

    let target = "nested/missing.md";
    let smart_query =
        run_smart_query_capture(harness.path(), &["multi-get", "--md", target, "-l", "3"])?;
    let qmd = run_qmd_capture_harness(&harness, &["multi-get", target, "--md", "-l", "3"])?;

    assert_eq!(smart_query.success, qmd.success);
    assert_eq!(smart_query.stdout, qmd.stdout);
    assert_eq!(smart_query.stderr, qmd.stderr);

    Ok(())
}

#[test]
fn multi_get_single_missing_bare_collection_relative_target_matches_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-nested")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(&harness, "nested/missing.md", "3")
}

#[test]
fn multi_get_mixed_existing_and_line_suffixed_explicit_qmd_targets_match_live_qmd_missing_file_behavior()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-nested")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/root.md,qmd://{}/nested/child.md:2",
        harness.collection_name, harness.collection_name
    );
    let smart_query =
        run_smart_query_capture(harness.path(), &["multi-get", "--md", &target, "-l", "3"])?;
    let qmd = run_qmd_capture_harness(&harness, &["multi-get", &target, "--md", "-l", "3"])?;

    assert_eq!(smart_query.success, qmd.success);
    assert_eq!(smart_query.stdout, qmd.stdout);
    assert_eq!(smart_query.stderr, qmd.stderr);

    Ok(())
}

#[test]
fn multi_get_mixed_existing_and_missing_explicit_qmd_targets_match_live_qmd_missing_file_behavior()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-nested")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/root.md,qmd://{}/nested/missing.md",
        harness.collection_name, harness.collection_name
    );
    let smart_query =
        run_smart_query_capture(harness.path(), &["multi-get", "--md", &target, "-l", "3"])?;
    let qmd = run_qmd_capture_harness(&harness, &["multi-get", &target, "--md", "-l", "3"])?;

    assert_eq!(smart_query.success, qmd.success);
    assert_eq!(smart_query.stdout, qmd.stdout);
    assert_eq!(smart_query.stderr, qmd.stderr);

    Ok(())
}

#[test]
fn multi_get_multiple_missing_explicit_qmd_targets_match_live_qmd_missing_file_behavior()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/missing-a.md,qmd://{}/missing-b.md",
        harness.collection_name, harness.collection_name
    );
    let smart_query =
        run_smart_query_capture(harness.path(), &["multi-get", "--md", &target, "-l", "3"])?;
    let qmd = run_qmd_capture_harness(&harness, &["multi-get", &target, "--md", "-l", "3"])?;

    assert_eq!(smart_query.success, qmd.success);
    assert_eq!(smart_query.stdout, qmd.stdout);
    assert_eq!(smart_query.stderr, qmd.stderr);

    Ok(())
}

#[test]
fn multi_get_existing_and_multiple_missing_explicit_qmd_targets_match_live_qmd_missing_file_behavior()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/memory-notes.md,qmd://{}/missing-a.md,qmd://{}/missing-b.md",
        harness.collection_name, harness.collection_name, harness.collection_name
    );
    let smart_query =
        run_smart_query_capture(harness.path(), &["multi-get", "--md", &target, "-l", "3"])?;
    let qmd = run_qmd_capture_harness(&harness, &["multi-get", &target, "--md", "-l", "3"])?;

    assert_eq!(smart_query.success, qmd.success);
    assert_eq!(smart_query.stdout, qmd.stdout);
    assert_eq!(smart_query.stderr, qmd.stderr);

    Ok(())
}

#[test]
fn multi_get_mixed_existing_missing_and_line_suffixed_explicit_qmd_targets_match_live_qmd_missing_file_behavior()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/memory-notes.md,qmd://{}/missing.md,qmd://{}/registry-health.md:2",
        harness.collection_name, harness.collection_name, harness.collection_name
    );
    let smart_query =
        run_smart_query_capture(harness.path(), &["multi-get", "--md", &target, "-l", "3"])?;
    let qmd = run_qmd_capture_harness(&harness, &["multi-get", &target, "--md", "-l", "3"])?;

    assert_eq!(smart_query.success, qmd.success);
    assert_eq!(smart_query.stdout, qmd.stdout);
    assert_eq!(smart_query.stderr, qmd.stderr);

    Ok(())
}

#[test]
fn multi_get_mixed_existing_and_line_suffixed_bare_collection_relative_targets_match_live_qmd_missing_file_behavior()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-nested")?;
    prepare_qmd_collection(&harness)?;

    let target = "root.md,nested/child.md:2";
    let smart_query =
        run_smart_query_capture(harness.path(), &["multi-get", "--md", target, "-l", "3"])?;
    let qmd = run_qmd_capture_harness(&harness, &["multi-get", target, "--md", "-l", "3"])?;

    assert_eq!(smart_query.success, qmd.success);
    assert_eq!(smart_query.stdout, qmd.stdout);
    assert_eq!(smart_query.stderr, qmd.stderr);

    Ok(())
}

#[test]
fn multi_get_mixed_existing_and_missing_bare_collection_relative_targets_match_live_qmd_missing_file_behavior()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-nested")?;
    prepare_qmd_collection(&harness)?;

    let target = "root.md,nested/missing.md";
    let smart_query =
        run_smart_query_capture(harness.path(), &["multi-get", "--md", target, "-l", "3"])?;
    let qmd = run_qmd_capture_harness(&harness, &["multi-get", target, "--md", "-l", "3"])?;

    assert_eq!(smart_query.success, qmd.success);
    assert_eq!(smart_query.stdout, qmd.stdout);
    assert_eq!(smart_query.stderr, qmd.stderr);

    Ok(())
}

#[test]
fn multi_get_multiple_missing_bare_collection_relative_targets_match_live_qmd_missing_file_behavior()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_bare_collection_relative_missing_file_behavior_matches_live_qmd(
        &harness,
        "missing-a.md,missing-b.md",
        "3",
    )
}

#[test]
fn multi_get_existing_and_multiple_missing_bare_collection_relative_targets_match_live_qmd_missing_file_behavior()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_bare_collection_relative_missing_file_behavior_matches_live_qmd(
        &harness,
        "memory-notes.md,missing-a.md,missing-b.md",
        "3",
    )
}

#[test]
fn multi_get_mixed_existing_missing_and_line_suffixed_bare_collection_relative_targets_match_live_qmd_missing_file_behavior()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_bare_collection_relative_missing_file_behavior_matches_live_qmd(
        &harness,
        "memory-notes.md,missing.md,registry-health.md:2",
        "3",
    )
}

#[test]
fn multi_get_missing_and_line_suffixed_bare_collection_relative_targets_match_live_qmd_missing_file_behavior()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_bare_collection_relative_missing_file_behavior_matches_live_qmd(
        &harness,
        "memory-notes.md:2,registry-health.md:2,missing.md",
        "3",
    )
}

#[test]
fn multi_get_missing_and_line_suffixed_explicit_qmd_targets_match_live_qmd_missing_file_behavior()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/memory-notes.md:2,qmd://{}/registry-health.md:2,qmd://{}/missing.md",
        harness.collection_name, harness.collection_name, harness.collection_name
    );
    let smart_query =
        run_smart_query_capture(harness.path(), &["multi-get", "--md", &target, "-l", "3"])?;
    let qmd = run_qmd_capture_harness(&harness, &["multi-get", &target, "--md", "-l", "3"])?;

    assert_eq!(smart_query.success, qmd.success);
    assert_eq!(smart_query.stdout, qmd.stdout);
    assert_eq!(smart_query.stderr, qmd.stderr);

    Ok(())
}

#[test]
fn multi_get_expanded_corpus_explicit_qmd_list_matches_live_qmd_key_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_markdown_matches_live_qmd(
        &harness,
        &format!(
            "qmd://{}/memory-notes.md,qmd://{}/search-playbook.md",
            harness.collection_name, harness.collection_name
        ),
        "4",
    )
}

#[test]
fn multi_get_expanded_corpus_explicit_qmd_list_outputs_match_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/memory-notes.md,qmd://{}/search-playbook.md",
        harness.collection_name, harness.collection_name
    );
    assert_multi_get_outputs_match_live_qmd(&harness, &target, "4")
}

#[test]
fn multi_get_expanded_corpus_explicit_qmd_list_raw_markdown_matches_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/memory-notes.md,qmd://{}/search-playbook.md",
        harness.collection_name, harness.collection_name
    );
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, &target, "4")
}

#[test]
fn multi_get_mixed_glob_and_explicit_qmd_list_matches_live_qmd_no_match_behavior()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/*.md,qmd://{}/search-playbook.md",
        harness.collection_name, harness.collection_name
    );
    let smart_query_error =
        run_smart_query_expect_failure(harness.path(), &["multi-get", "--md", &target, "-l", "4"])?;
    let qmd_error =
        run_qmd_expect_failure_harness(&harness, &["multi-get", &target, "--md", "-l", "4"])?;

    assert_eq!(smart_query_error, qmd_error);
    assert_eq!(
        smart_query_error,
        format!("No files matched pattern: {target}")
    );

    Ok(())
}

#[test]
fn multi_get_mixed_glob_and_bare_collection_relative_list_matches_live_qmd_no_match_behavior()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    let target = "*.md,search-playbook.md";
    let smart_query_error =
        run_smart_query_expect_failure(harness.path(), &["multi-get", "--md", target, "-l", "4"])?;
    let qmd_error =
        run_qmd_expect_failure_harness(&harness, &["multi-get", target, "--md", "-l", "4"])?;

    assert_eq!(smart_query_error, qmd_error);
    assert_eq!(
        smart_query_error,
        format!("No files matched pattern: {target}")
    );

    Ok(())
}

#[test]
fn multi_get_mixed_glob_missing_and_existing_explicit_qmd_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/*.md,qmd://{}/missing.md,qmd://{}/search-playbook.md",
        harness.collection_name, harness.collection_name, harness.collection_name
    );

    assert_multi_get_failure_exit_code_matches_live_qmd(&harness, &target, "20")
}

#[test]
fn multi_get_mixed_glob_missing_and_existing_bare_collection_relative_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        "*.md,missing.md,search-playbook.md",
        "20",
    )
}

#[test]
fn multi_get_mixed_glob_existing_and_line_suffixed_explicit_qmd_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/*.md,qmd://{}/search-playbook.md,qmd://{}/registry-health.md:2",
        harness.collection_name, harness.collection_name, harness.collection_name
    );

    assert_multi_get_failure_exit_code_matches_live_qmd(&harness, &target, "20")
}

#[test]
fn multi_get_mixed_glob_existing_and_line_suffixed_bare_collection_relative_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        "*.md,search-playbook.md,registry-health.md:2",
        "20",
    )
}

#[test]
fn multi_get_mixed_glob_existing_missing_and_line_suffixed_explicit_qmd_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/*.md,qmd://{}/search-playbook.md,qmd://{}/missing.md,qmd://{}/registry-health.md:2",
        harness.collection_name,
        harness.collection_name,
        harness.collection_name,
        harness.collection_name
    );

    assert_multi_get_failure_exit_code_matches_live_qmd(&harness, &target, "20")
}

#[test]
fn multi_get_mixed_glob_existing_missing_and_line_suffixed_bare_collection_relative_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        "*.md,search-playbook.md,missing.md,registry-health.md:2",
        "20",
    )
}

#[test]
fn multi_get_mixed_glob_and_missing_explicit_qmd_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/missing*.md,qmd://{}/missing.md",
        harness.collection_name, harness.collection_name
    );

    assert_multi_get_failure_exit_code_matches_live_qmd(&harness, &target, "20")
}

#[test]
fn multi_get_mixed_glob_and_missing_bare_collection_relative_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(&harness, "missing*.md,missing.md", "20")
}

#[test]
fn multi_get_single_missing_explicit_qmd_target_matches_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        &format!("qmd://{}/missing.md", harness.collection_name),
        "20",
    )
}

#[test]
fn multi_get_single_missing_glob_explicit_qmd_target_matches_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        &format!("qmd://{}/missing*.md", harness.collection_name),
        "20",
    )
}

#[test]
fn multi_get_single_missing_glob_bare_collection_relative_target_matches_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(&harness, "missing*.md", "20")
}

#[test]
fn multi_get_missing_glob_and_existing_explicit_qmd_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        &format!(
            "qmd://{}/missing*.md,qmd://{}/root.md",
            harness.collection_name, harness.collection_name
        ),
        "20",
    )
}

#[test]
fn multi_get_missing_glob_and_existing_bare_collection_relative_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(&harness, "missing*.md,root.md", "20")
}

#[test]
fn multi_get_missing_glob_existing_and_missing_explicit_qmd_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        &format!(
            "qmd://{}/missing*.md,qmd://{}/root.md,qmd://{}/missing.md",
            harness.collection_name, harness.collection_name, harness.collection_name
        ),
        "20",
    )
}

#[test]
fn multi_get_missing_glob_existing_and_missing_bare_collection_relative_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        "missing*.md,root.md,missing.md",
        "20",
    )
}

#[test]
fn multi_get_missing_glob_and_line_suffixed_explicit_qmd_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        &format!(
            "qmd://{}/missing*.md,qmd://{}/nested/child.md:2",
            harness.collection_name, harness.collection_name
        ),
        "20",
    )
}

#[test]
fn multi_get_missing_glob_and_line_suffixed_bare_collection_relative_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        "missing*.md,nested/child.md:2",
        "20",
    )
}

#[test]
fn multi_get_segment_glob_and_missing_explicit_qmd_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        &format!(
            "qmd://{}/nested/*.md,qmd://{}/missing.md",
            harness.collection_name, harness.collection_name
        ),
        "20",
    )
}

#[test]
fn multi_get_segment_glob_and_missing_bare_collection_relative_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(&harness, "nested/*.md,missing.md", "20")
}

#[test]
fn multi_get_segment_glob_and_existing_explicit_qmd_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        &format!(
            "qmd://{}/nested/*.md,qmd://{}/root.md",
            harness.collection_name, harness.collection_name
        ),
        "20",
    )
}

#[test]
fn multi_get_segment_glob_and_existing_bare_collection_relative_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(&harness, "nested/*.md,root.md", "20")
}

#[test]
fn multi_get_segment_glob_existing_and_missing_explicit_qmd_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        &format!(
            "qmd://{}/nested/*.md,qmd://{}/root.md,qmd://{}/missing.md",
            harness.collection_name, harness.collection_name, harness.collection_name
        ),
        "20",
    )
}

#[test]
fn multi_get_segment_glob_existing_and_missing_bare_collection_relative_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        "nested/*.md,root.md,missing.md",
        "20",
    )
}

#[test]
fn multi_get_segment_glob_and_line_suffixed_explicit_qmd_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        &format!(
            "qmd://{}/nested/*.md,qmd://{}/nested/child.md:2",
            harness.collection_name, harness.collection_name
        ),
        "20",
    )
}

#[test]
fn multi_get_segment_glob_and_line_suffixed_bare_collection_relative_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        "nested/*.md,nested/child.md:2",
        "20",
    )
}

#[test]
fn multi_get_recursive_glob_and_missing_explicit_qmd_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        &format!(
            "qmd://{}/**/*.md,qmd://{}/missing.md",
            harness.collection_name, harness.collection_name
        ),
        "20",
    )
}

#[test]
fn multi_get_recursive_glob_and_missing_bare_collection_relative_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(&harness, "**/*.md,missing.md", "20")
}

#[test]
fn multi_get_recursive_glob_and_existing_explicit_qmd_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        &format!(
            "qmd://{}/**/*.md,qmd://{}/root.md",
            harness.collection_name, harness.collection_name
        ),
        "20",
    )
}

#[test]
fn multi_get_recursive_glob_and_existing_bare_collection_relative_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(&harness, "**/*.md,root.md", "20")
}

#[test]
fn multi_get_recursive_glob_existing_and_missing_explicit_qmd_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        &format!(
            "qmd://{}/**/*.md,qmd://{}/root.md,qmd://{}/missing.md",
            harness.collection_name, harness.collection_name, harness.collection_name
        ),
        "20",
    )
}

#[test]
fn multi_get_recursive_glob_existing_and_missing_bare_collection_relative_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        "**/*.md,root.md,missing.md",
        "20",
    )
}

#[test]
fn multi_get_recursive_glob_and_line_suffixed_explicit_qmd_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        &format!(
            "qmd://{}/**/*.md,qmd://{}/nested/child.md:2",
            harness.collection_name, harness.collection_name
        ),
        "20",
    )
}

#[test]
fn multi_get_recursive_glob_and_line_suffixed_bare_collection_relative_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(&harness, "**/*.md,nested/child.md:2", "20")
}

#[test]
fn multi_get_single_wildcard_directory_glob_and_missing_explicit_qmd_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        &format!(
            "qmd://{}/*/*.md,qmd://{}/missing.md",
            harness.collection_name, harness.collection_name
        ),
        "20",
    )
}

#[test]
fn multi_get_single_wildcard_directory_glob_and_missing_bare_collection_relative_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(&harness, "*/*.md,missing.md", "20")
}

#[test]
fn multi_get_single_wildcard_directory_glob_and_existing_explicit_qmd_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        &format!(
            "qmd://{}/*/*.md,qmd://{}/root.md",
            harness.collection_name, harness.collection_name
        ),
        "20",
    )
}

#[test]
fn multi_get_single_wildcard_directory_glob_and_existing_bare_collection_relative_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(&harness, "*/*.md,root.md", "20")
}

#[test]
fn multi_get_single_wildcard_directory_glob_existing_and_missing_explicit_qmd_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        &format!(
            "qmd://{}/*/*.md,qmd://{}/root.md,qmd://{}/missing.md",
            harness.collection_name, harness.collection_name, harness.collection_name
        ),
        "20",
    )
}

#[test]
fn multi_get_single_wildcard_directory_glob_existing_and_missing_bare_collection_relative_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(&harness, "*/*.md,root.md,missing.md", "20")
}

#[test]
fn multi_get_single_wildcard_directory_glob_and_line_suffixed_explicit_qmd_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        &format!(
            "qmd://{}/*/*.md,qmd://{}/nested/child.md:2",
            harness.collection_name, harness.collection_name
        ),
        "20",
    )
}

#[test]
fn multi_get_single_wildcard_directory_glob_and_line_suffixed_bare_collection_relative_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(&harness, "*/*.md,nested/child.md:2", "20")
}

#[test]
fn multi_get_mixed_glob_and_line_suffixed_explicit_qmd_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/*.md,qmd://{}/nested/child.md:2",
        harness.collection_name, harness.collection_name
    );

    assert_multi_get_failure_exit_code_matches_live_qmd(&harness, &target, "20")
}

#[test]
fn multi_get_mixed_glob_and_line_suffixed_bare_collection_relative_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(&harness, "*.md,nested/child.md:2", "20")
}

#[test]
fn multi_get_mixed_glob_missing_and_line_suffixed_explicit_qmd_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/missing*.md,qmd://{}/missing.md,qmd://{}/nested/child.md:2",
        harness.collection_name, harness.collection_name, harness.collection_name
    );

    assert_multi_get_failure_exit_code_matches_live_qmd(&harness, &target, "20")
}

#[test]
fn multi_get_mixed_glob_missing_and_line_suffixed_bare_collection_relative_targets_match_live_qmd_failure_exit_code()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_multi_get_failure_exit_code_matches_live_qmd(
        &harness,
        "missing*.md,missing.md,nested/child.md:2",
        "20",
    )
}

#[test]
fn multi_get_explicit_line_targets_match_live_qmd_missing_file_behavior() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    let target = format!(
        "qmd://{}/memory-notes.md:2,qmd://{}/registry-health.md:2",
        harness.collection_name, harness.collection_name
    );
    let smart_query =
        run_smart_query_capture(harness.path(), &["multi-get", "--md", &target, "-l", "3"])?;
    let qmd = run_qmd_capture_harness(&harness, &["multi-get", &target, "--md", "-l", "3"])?;

    assert_eq!(smart_query.success, qmd.success);
    assert_eq!(smart_query.stdout, qmd.stdout);
    assert_eq!(smart_query.stderr, qmd.stderr);

    Ok(())
}

#[test]
fn multi_get_bare_collection_relative_line_targets_match_live_qmd_missing_file_behavior()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    let target = "memory-notes.md:2,registry-health.md:2";
    let smart_query =
        run_smart_query_capture(harness.path(), &["multi-get", "--md", target, "-l", "3"])?;
    let qmd = run_qmd_capture_harness(&harness, &["multi-get", target, "--md", "-l", "3"])?;

    assert_eq!(smart_query.success, qmd.success);
    assert_eq!(smart_query.stdout, qmd.stdout);
    assert_eq!(smart_query.stderr, qmd.stderr);

    Ok(())
}

#[test]
fn multi_get_recursive_glob_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-nested")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/**/*.md", harness.collection_name);
    let smart_query_output =
        run_smart_query(harness.path(), &["multi-get", "--md", &target, "-l", "3"])?;
    let qmd_output = run_qmd_harness(&harness, &["multi-get", &target, "--md", "-l", "3"])?;

    assert_eq!(
        parse_markdown_sections(&smart_query_output),
        parse_markdown_sections(&qmd_output)
    );

    Ok(())
}

#[test]
fn multi_get_segment_glob_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/nested/*.md", harness.collection_name);
    let smart_query_output =
        run_smart_query(harness.path(), &["multi-get", "--md", &target, "-l", "3"])?;
    let qmd_output = run_qmd_harness(&harness, &["multi-get", &target, "--md", "-l", "3"])?;

    assert_eq!(
        parse_markdown_sections(&smart_query_output),
        parse_markdown_sections(&qmd_output)
    );

    Ok(())
}

#[test]
fn multi_get_segment_glob_outputs_match_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/nested/*.md", harness.collection_name);
    assert_multi_get_outputs_match_live_qmd(&harness, &target, "3")
}

#[test]
fn multi_get_segment_glob_raw_markdown_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/nested/*.md", harness.collection_name);
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, &target, "3")
}

#[test]
fn multi_get_bare_collection_relative_explicit_list_outputs_match_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    let target = "nested/deeper/grandchild.md,root.md,nested/child.md";
    assert_multi_get_outputs_match_live_qmd(&harness, target, "3")
}

#[test]
fn multi_get_bare_collection_relative_explicit_list_raw_markdown_matches_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    let target = "nested/deeper/grandchild.md,root.md,nested/child.md";
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, target, "3")
}

#[test]
fn multi_get_single_wildcard_directory_glob_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/*/*.md", harness.collection_name);
    let smart_query_output =
        run_smart_query(harness.path(), &["multi-get", "--md", &target, "-l", "3"])?;
    let qmd_output = run_qmd_harness(&harness, &["multi-get", &target, "--md", "-l", "3"])?;

    assert_eq!(
        parse_markdown_sections(&smart_query_output),
        parse_markdown_sections(&qmd_output)
    );

    Ok(())
}

#[test]
fn multi_get_single_wildcard_directory_glob_outputs_match_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/*/*.md", harness.collection_name);
    assert_multi_get_outputs_match_live_qmd(&harness, &target, "3")
}

#[test]
fn multi_get_single_wildcard_directory_glob_raw_markdown_matches_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-multi-get-paths")?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/*/*.md", harness.collection_name);
    assert_multi_get_raw_markdown_matches_live_qmd(&harness, &target, "3")
}

#[test]
fn embed_help_surface_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let repo_root = Path::new(env!("CARGO_MANIFEST_DIR")).join("../..");
    let smart_query_output = run_smart_query(repo_root.as_path(), &["embed", "--help"])?;
    let qmd_output = run_qmd(repo_root.as_path(), &["embed", "--help"])?;

    assert!(smart_query_output.contains("Build embeddings for one registered collection"));
    assert!(smart_query_output.contains("--collection <COLLECTION>"));
    assert!(smart_query_output.contains("--force"));
    assert!(smart_query_output.contains("--chunk-strategy <CHUNK_STRATEGY>"));
    assert!(smart_query_output.contains("possible values: auto, regex"));
    assert!(smart_query_output.contains("--max-docs-per-batch <MAX_DOCS_PER_BATCH>"));
    assert!(smart_query_output.contains("--max-batch-mb <MAX_BATCH_MB>"));
    assert!(!smart_query_output.contains("--corpus-root"));

    assert!(qmd_output.contains("qmd embed [-f]"));
    assert!(qmd_output.contains("--chunk-strategy <auto|regex>"));
    assert!(qmd_output.contains("--max-docs-per-batch"));
    assert!(qmd_output.contains("--max-batch-mb"));

    Ok(())
}

#[test]
fn search_help_surface_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let repo_root = Path::new(env!("CARGO_MANIFEST_DIR")).join("../..");
    let smart_query_output = run_smart_query(repo_root.as_path(), &["search", "--help"])?;
    let qmd_output = run_qmd(repo_root.as_path(), &["search", "--help"])?;

    assert!(smart_query_output.contains("Full-text lexical search"));
    assert!(smart_query_output.contains("--collection <COLLECTION>"));
    assert!(smart_query_output.contains("--max-docs-per-batch <MAX_DOCS_PER_BATCH>"));
    assert!(smart_query_output.contains("--max-batch-mb <MAX_BATCH_MB>"));

    assert!(qmd_output.contains("qmd search <query>"));
    assert!(qmd_output.contains("--max-docs-per-batch <n>"));
    assert!(qmd_output.contains("--max-batch-mb <n>"));

    Ok(())
}

#[test]
fn query_help_surface_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let repo_root = Path::new(env!("CARGO_MANIFEST_DIR")).join("../..");
    let smart_query_output = run_smart_query(repo_root.as_path(), &["query", "--help"])?;
    let qmd_output = run_qmd(repo_root.as_path(), &["query", "--help"])?;

    assert!(smart_query_output.contains("Front-door query surface"));
    assert!(smart_query_output.contains("--collection <COLLECTION>"));
    assert!(smart_query_output.contains("--chunk-strategy <CHUNK_STRATEGY>"));
    assert!(smart_query_output.contains("--max-docs-per-batch <MAX_DOCS_PER_BATCH>"));
    assert!(smart_query_output.contains("--max-batch-mb <MAX_BATCH_MB>"));
    assert!(smart_query_output.contains("possible values: auto, regex"));
    assert!(smart_query_output.contains("Primary commands:"));
    assert!(smart_query_output.contains("Collections & context:"));
    assert!(smart_query_output.contains("Maintenance:"));
    assert!(smart_query_output.contains("AI agents & integrations:"));
    assert!(smart_query_output.contains("Global options:"));
    assert!(smart_query_output.contains("Search options:"));
    assert!(smart_query_output.contains("Embed/query options:"));
    assert!(smart_query_output.contains("Multi-get options:"));
    assert!(smart_query_output.contains("Query syntax (smart-query query):"));
    assert!(smart_query_output.contains("Examples:"));
    assert!(smart_query_output.contains("Constraints:"));
    assert!(smart_query_output.contains("Standalone expand queries cannot mix with typed lines."));

    assert!(qmd_output.contains("qmd query <query>"));
    assert!(qmd_output.contains("Structured query document"));
    assert!(qmd_output.contains("Primary commands:"));
    assert!(qmd_output.contains("Collections & context:"));
    assert!(qmd_output.contains("Maintenance:"));
    assert!(qmd_output.contains("AI agents & integrations:"));
    assert!(qmd_output.contains("Global options:"));
    assert!(qmd_output.contains("Search options:"));
    assert!(qmd_output.contains("Embed/query options:"));
    assert!(qmd_output.contains("Multi-get options:"));
    assert!(qmd_output.contains("--chunk-strategy <auto|regex>"));
    assert!(qmd_output.contains("--max-docs-per-batch <n>"));
    assert!(qmd_output.contains("--max-batch-mb <n>"));
    assert!(qmd_output.contains("Query syntax (qmd query):"));
    assert!(qmd_output.contains("Examples:"));
    assert!(qmd_output.contains("Constraints:"));

    Ok(())
}

#[test]
fn query_expand_document_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "expand: retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_expand_document_candidate_limit_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "expand: retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--candidate-limit",
            "1",
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--candidate-limit",
            "1",
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_expand_document_no_rerank_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "expand: retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_expand_document_small_corpus_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-query-expand")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "expand: retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_expand_document_small_corpus_candidate_limit_matches_live_qmd_key_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-query-expand")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "expand: retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--candidate-limit",
            "1",
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--candidate-limit",
            "1",
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_expand_document_small_corpus_no_rerank_matches_live_qmd_key_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-query-expand")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "expand: retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_typed_lex_document_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "lex: trustworthy retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_typed_vec_document_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "vec: trustworthy retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_multi_term_typed_vec_document_all_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "vec: path line mapping";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--all",
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--all",
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_typed_multi_term_vec_all_prunes_weaker_secondary_only_tail_hits_against_live_qmd()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-query-vec-tail")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "vec: trustworthy retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--all",
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--all",
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_typed_multi_term_broader_query_shaped_replay_prunes_zero_overlap_tail_and_matches_live_qmd_hybrid_scores()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let vec_query = "vec: definition of retrieval in data processing";
    let smart_vec_output = run_smart_query(
        harness.path(),
        &[
            "query",
            vec_query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_vec_output = run_qmd_harness(
        &harness,
        &[
            "query",
            vec_query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_vec_output)?,
        parse_qmd_search_hits_in_order(&qmd_vec_output)?
    );

    let hybrid_query =
        "lex: definition of retrieval\nvec: definition of retrieval in data processing";
    let smart_hybrid_output = run_smart_query(
        harness.path(),
        &[
            "query",
            hybrid_query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_hybrid_output = run_qmd_harness(
        &harness,
        &[
            "query",
            hybrid_query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_hybrid_output)?,
        parse_qmd_search_hits_in_order(&qmd_hybrid_output)?
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_hybrid_output)?,
        parse_qmd_search_scores(&qmd_hybrid_output)?
    );

    let smart_hybrid_no_rerank_output = run_smart_query(
        harness.path(),
        &[
            "query",
            hybrid_query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;
    let qmd_hybrid_no_rerank_output = run_qmd_harness(
        &harness,
        &[
            "query",
            hybrid_query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_hybrid_no_rerank_output)?,
        parse_qmd_search_hits_in_order(&qmd_hybrid_no_rerank_output)?
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_hybrid_no_rerank_output)?,
        parse_qmd_search_scores(&qmd_hybrid_no_rerank_output)?
    );

    Ok(())
}

#[test]
fn query_typed_multi_term_broader_query_shaped_revealed_importance_replay_matches_live_qmd_order()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let hybrid_query =
        "lex: definition of retrieval\nvec: definition of retrieval and its importance";
    let smart_hybrid_output = run_smart_query(
        harness.path(),
        &[
            "query",
            hybrid_query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_hybrid_output = run_qmd_harness(
        &harness,
        &[
            "query",
            hybrid_query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_hybrid_output)?,
        parse_qmd_search_hits_in_order(&qmd_hybrid_output)?
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_hybrid_output)?,
        parse_qmd_search_scores(&qmd_hybrid_output)?
    );

    Ok(())
}

#[test]
fn query_typed_multi_term_broader_query_shaped_active_replay_hyde_matches_live_qmd_order()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let hybrid_query = "lex: definition of retrieval\nvec: definition of retrieval and its importance\nhyde: The topic of expand: retrieval covers debates surrounding the ethics of data retrieval practices. Proper implementation follows established patterns and best practices.</think>";
    let smart_hybrid_output = run_smart_query(
        harness.path(),
        &[
            "query",
            hybrid_query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_hybrid_output = run_qmd_harness(
        &harness,
        &[
            "query",
            hybrid_query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_hybrid_output)?,
        parse_qmd_search_hits_in_order(&qmd_hybrid_output)?
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_hybrid_output)?,
        parse_qmd_search_scores(&qmd_hybrid_output)?
    );

    Ok(())
}

#[test]
fn query_typed_multi_term_broader_query_shaped_frozen_replay_hyde_matches_live_qmd_order()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let hybrid_query = "lex: definition of retrieval\nvec: definition of retrieval and its importance\nhyde: The topic of expand: retrieval covers definition of retrieval and its importance. Proper implementation follows established patterns and best practices.";
    let smart_hybrid_output = run_smart_query(
        harness.path(),
        &[
            "query",
            hybrid_query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_hybrid_output = run_qmd_harness(
        &harness,
        &[
            "query",
            hybrid_query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_hybrid_output)?,
        parse_qmd_search_hits_in_order(&qmd_hybrid_output)?
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_hybrid_output)?,
        parse_qmd_search_scores(&qmd_hybrid_output)?
    );

    Ok(())
}

#[test]
fn query_typed_multi_term_broader_query_shaped_revealed_query_family_matches_live_qmd_order()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let hybrid_query = "lex: definition of retrieval\nlex: importance of retrieval\nvec: definition of retrieval in research contexts\nvec: importance of retrieval for scientific understanding";
    let smart_hybrid_output = run_smart_query(
        harness.path(),
        &[
            "query",
            hybrid_query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_hybrid_output = run_qmd_harness(
        &harness,
        &[
            "query",
            hybrid_query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_hybrid_output)?,
        parse_qmd_search_hits_in_order(&qmd_hybrid_output)?
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_hybrid_output)?,
        parse_qmd_search_scores(&qmd_hybrid_output)?
    );

    Ok(())
}

#[test]
#[ignore = "live qmd broader expand parity is still open; this isolated harness now avoids cross-tool shared-state contamination while the runtime gap stays unresolved"]
fn query_expand_document_broader_query_shaped_corpus_matches_live_qmd_order_and_hit_set()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness =
        SplitHarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_split_query_expand_harnesses(&harness)?;
    let qmd_pre_query_state =
        capture_qmd_harness_state_snapshot(&harness.qmd, "after-embed-before-query")?;

    let query = "expand: retrieval";
    let smart_query_output = run_smart_query_capture(
        harness.smart_query.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.smart_query.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_capture_harness(
        &harness.qmd,
        &[
            "query",
            query,
            "--collection",
            &harness.qmd.collection_name,
            "--json",
        ],
    )?;
    let replay_debug_context = render_broader_expand_replay_debug_context(
        "broader standalone expand default",
        &harness,
        &qmd_pre_query_state,
        query,
        &["--json"],
        &smart_query_output,
        &qmd_output,
    )?;

    assert_search_hits_match_with_capture_context_and_extra(
        "broader standalone expand default",
        &smart_query_output,
        &qmd_output,
        Some(replay_debug_context.as_str()),
    )?;

    Ok(())
}

#[test]
#[ignore = "live qmd broader expand parity is still open; this isolated harness now avoids cross-tool shared-state contamination while the runtime gap stays unresolved"]
fn query_expand_document_broader_query_shaped_corpus_candidate_limit_matches_live_qmd_order()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness =
        SplitHarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_split_query_expand_harnesses(&harness)?;
    let qmd_pre_query_state =
        capture_qmd_harness_state_snapshot(&harness.qmd, "after-embed-before-query")?;

    let query = "expand: retrieval";
    let smart_query_output = run_smart_query_capture(
        harness.smart_query.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.smart_query.collection_name,
            "--candidate-limit",
            "2",
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_capture_harness(
        &harness.qmd,
        &[
            "query",
            query,
            "--collection",
            &harness.qmd.collection_name,
            "--candidate-limit",
            "2",
            "--json",
        ],
    )?;
    let replay_debug_context = render_broader_expand_replay_debug_context(
        "broader standalone expand candidate-limit",
        &harness,
        &qmd_pre_query_state,
        query,
        &["--candidate-limit", "2", "--json"],
        &smart_query_output,
        &qmd_output,
    )?;

    assert_search_hits_match_with_capture_context_and_extra(
        "broader standalone expand candidate-limit",
        &smart_query_output,
        &qmd_output,
        Some(replay_debug_context.as_str()),
    )?;

    Ok(())
}

#[test]
#[ignore = "live qmd broader expand parity is still open; this isolated harness now avoids cross-tool shared-state contamination while the runtime gap stays unresolved"]
fn query_expand_document_broader_query_shaped_corpus_no_rerank_matches_live_qmd_order_and_scores()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness =
        SplitHarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_split_query_expand_harnesses(&harness)?;
    let qmd_pre_query_state =
        capture_qmd_harness_state_snapshot(&harness.qmd, "after-embed-before-query")?;

    let query = "expand: retrieval";
    let smart_query_output = run_smart_query_capture(
        harness.smart_query.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.smart_query.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_capture_harness(
        &harness.qmd,
        &[
            "query",
            query,
            "--collection",
            &harness.qmd.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;
    let replay_debug_context = render_broader_expand_replay_debug_context(
        "broader standalone expand no-rerank",
        &harness,
        &qmd_pre_query_state,
        query,
        &["--no-rerank", "--json"],
        &smart_query_output,
        &qmd_output,
    )?;

    assert_search_hits_match_with_capture_context_and_extra(
        "broader standalone expand no-rerank",
        &smart_query_output,
        &qmd_output,
        Some(replay_debug_context.as_str()),
    )?;
    assert_search_scores_match_with_capture_context_and_extra(
        "broader standalone expand no-rerank",
        &smart_query_output,
        &qmd_output,
        Some(replay_debug_context.as_str()),
    )?;

    Ok(())
}

#[test]
fn query_typed_vec_on_broader_query_shaped_corpus_matches_live_qmd_collection_scoped_hit_set()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "vec: trustworthy retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    if let Some(qmd_query_count) = parse_qmd_structured_query_count(&qmd_output) {
        assert_eq!(
            qmd_query_count, 1,
            "live qmd broader routed query vec probe should stay on one structured vector query when it emits a runtime prelude"
        );
    }

    let smart_query = parse_smart_query_search_hits(&smart_query_output)?;
    let qmd = parse_qmd_search_hits(&qmd_output)?;

    assert_eq!(smart_query.len(), 6);
    assert_eq!(
        smart_query, qmd,
        "broader-corpus routed query vec json should stay collection-scoped and match the live-qmd hit set on the maintained six-doc corpus"
    );

    Ok(())
}

#[test]
fn query_typed_vec_on_broader_query_shaped_corpus_matches_live_qmd_collection_scoped_order_and_close_scores()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "vec: trustworthy retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?,
        "broader-corpus routed query vec json should now match live qmd order on the maintained six-doc query-shaped corpus"
    );

    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?,
        "broader-corpus routed query vec json should now match live qmd scores on the maintained six-doc query-shaped corpus"
    );

    Ok(())
}

#[test]
fn query_typed_vec_on_broader_query_shaped_corpus_no_rerank_matches_live_qmd_order_and_scores()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "vec: trustworthy retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?,
        "broader-corpus pure vec routed query --no-rerank json should match live qmd order on the maintained six-doc query-shaped corpus"
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?,
        "broader-corpus pure vec routed query --no-rerank json should match live qmd reciprocal final-rank score shape on the maintained six-doc query-shaped corpus"
    );

    Ok(())
}

#[test]
fn query_typed_single_term_vec_on_broader_query_shaped_corpus_matches_live_qmd_order_and_scores()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "vec: retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?,
        "broader-corpus routed query vec(single-term) json should now match live qmd order on the maintained six-doc query-shaped corpus"
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?,
        "broader-corpus routed query vec(single-term) json should now match live qmd scores on the maintained six-doc query-shaped corpus"
    );

    Ok(())
}

#[test]
fn query_typed_single_term_vec_on_broader_query_shaped_corpus_no_rerank_matches_live_qmd_order_and_scores()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "vec: retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?,
        "broader-corpus routed query vec(single-term) --no-rerank json should now match live qmd order on the maintained six-doc query-shaped corpus"
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?,
        "broader-corpus routed query vec(single-term) --no-rerank json should now match live qmd reciprocal final-rank score shape on the maintained six-doc query-shaped corpus"
    );

    Ok(())
}

#[test]
fn query_typed_intent_and_vec_on_broader_query_shaped_corpus_matches_live_qmd_order_and_scores()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "intent: compare\nvec: trustworthy retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?,
        "broader-corpus routed intent+vec json should now match live qmd order on the maintained six-doc query-shaped corpus"
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?,
        "broader-corpus routed intent+vec json should now match live qmd scores on the maintained six-doc query-shaped corpus"
    );

    Ok(())
}

#[test]
fn query_typed_hyde_on_broader_query_shaped_corpus_matches_live_qmd_order_and_scores()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "hyde: retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?,
        "broader-corpus routed query hyde json should now match live qmd order on the maintained six-doc query-shaped corpus"
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?,
        "broader-corpus routed query hyde json should now match live qmd scores on the maintained six-doc query-shaped corpus"
    );

    Ok(())
}

#[test]
fn query_typed_intent_and_hyde_on_broader_query_shaped_corpus_matches_live_qmd_order_and_scores()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "intent: compare\nhyde: retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?,
        "broader-corpus routed intent+hyde json should now match live qmd order on the maintained six-doc query-shaped corpus"
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?,
        "broader-corpus routed intent+hyde json should now match live qmd scores on the maintained six-doc query-shaped corpus"
    );

    Ok(())
}

#[test]
fn query_typed_hyde_on_broader_query_shaped_corpus_no_rerank_matches_live_qmd_order_and_scores()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "hyde: retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?,
        "broader-corpus pure hyde routed query --no-rerank json should match live qmd order on the maintained six-doc query-shaped corpus"
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?,
        "broader-corpus pure hyde routed query --no-rerank json should match live qmd reciprocal final-rank score shape on the maintained six-doc query-shaped corpus"
    );

    Ok(())
}

#[test]
fn query_typed_hyde_and_hyde_on_broader_query_shaped_corpus_matches_live_qmd_order_and_scores()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "hyde: retrieval\nhyde: cargo";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?,
        "broader-corpus routed query hyde+hyde json should now match live qmd order on the maintained six-doc query-shaped corpus"
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?,
        "broader-corpus routed query hyde+hyde json should now match live qmd scores on the maintained six-doc query-shaped corpus"
    );

    Ok(())
}

fn assert_broader_query_shaped_query_matches_live_qmd(
    query: &str,
    extra_args: &[&str],
    order_context: &str,
    score_context: &str,
) -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let mut args = vec!["query", query, "--collection", &harness.collection_name];
    args.extend_from_slice(extra_args);
    args.push("--json");

    let smart_query_output = run_smart_query(harness.path(), &args)?;
    let qmd_output = run_qmd_harness(&harness, &args)?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?,
        "{}",
        order_context
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?,
        "{}",
        score_context
    );

    Ok(())
}

#[test]
fn query_typed_single_term_lex_on_broader_query_shaped_corpus_matches_live_qmd_order_and_scores()
-> Result<(), String> {
    assert_broader_query_shaped_query_matches_live_qmd(
        "lex: trustworthy",
        &[],
        "broader-corpus pure structured lex routed query json should match live qmd order on the maintained six-doc query-shaped corpus",
        "broader-corpus pure structured lex routed query json should match live qmd scores on the maintained six-doc query-shaped corpus",
    )
}

#[test]
fn query_typed_single_term_lex_on_broader_query_shaped_corpus_no_rerank_matches_live_qmd_order_and_scores()
-> Result<(), String> {
    assert_broader_query_shaped_query_matches_live_qmd(
        "lex: trustworthy",
        &["--no-rerank"],
        "broader-corpus pure structured lex routed query --no-rerank json should match live qmd order on the maintained six-doc query-shaped corpus",
        "broader-corpus pure structured lex routed query --no-rerank json should match live qmd reciprocal final-rank score shape on the maintained six-doc query-shaped corpus",
    )
}

#[test]
fn query_candidate_limit_on_broader_query_shaped_corpus_matches_live_qmd_for_single_term_and_hybrid_routes()
-> Result<(), String> {
    assert_broader_query_shaped_query_matches_live_qmd(
        "lex: trustworthy",
        &["-C", "2"],
        "broader-corpus pure structured lex routed query candidate-limit json should match live qmd order on the maintained six-doc query-shaped corpus",
        "broader-corpus pure structured lex routed query candidate-limit json should match live qmd scores on the maintained six-doc query-shaped corpus",
    )?;
    assert_broader_query_shaped_query_matches_live_qmd(
        "intent: compare\nlex: trustworthy",
        &["-C", "2"],
        "broader-corpus intent+lex routed query candidate-limit json should match live qmd order on the maintained six-doc query-shaped corpus",
        "broader-corpus intent+lex routed query candidate-limit json should match live qmd scores on the maintained six-doc query-shaped corpus",
    )?;
    assert_broader_query_shaped_query_matches_live_qmd(
        "vec: retrieval",
        &["-C", "2"],
        "broader-corpus pure structured vec routed query candidate-limit json should match live qmd order on the maintained six-doc query-shaped corpus",
        "broader-corpus pure structured vec routed query candidate-limit json should match live qmd scores on the maintained six-doc query-shaped corpus",
    )?;
    assert_broader_query_shaped_query_matches_live_qmd(
        "intent: compare\nvec: retrieval",
        &["-C", "2"],
        "broader-corpus intent+vec routed query candidate-limit json should match live qmd order on the maintained six-doc query-shaped corpus",
        "broader-corpus intent+vec routed query candidate-limit json should match live qmd scores on the maintained six-doc query-shaped corpus",
    )?;
    assert_broader_query_shaped_query_matches_live_qmd(
        "hyde: retrieval",
        &["-C", "2"],
        "broader-corpus pure structured hyde routed query candidate-limit json should match live qmd order on the maintained six-doc query-shaped corpus",
        "broader-corpus pure structured hyde routed query candidate-limit json should match live qmd scores on the maintained six-doc query-shaped corpus",
    )?;
    assert_broader_query_shaped_query_matches_live_qmd(
        "intent: compare\nhyde: retrieval",
        &["-C", "2"],
        "broader-corpus intent+hyde routed query candidate-limit json should match live qmd order on the maintained six-doc query-shaped corpus",
        "broader-corpus intent+hyde routed query candidate-limit json should match live qmd scores on the maintained six-doc query-shaped corpus",
    )?;
    assert_broader_query_shaped_query_matches_live_qmd(
        "lex: trustworthy\nvec: retrieval",
        &["-C", "2"],
        "broader-corpus lex+vec routed query candidate-limit json should match live qmd order on the maintained six-doc query-shaped corpus",
        "broader-corpus lex+vec routed query candidate-limit json should match live qmd scores on the maintained six-doc query-shaped corpus",
    )?;
    assert_broader_query_shaped_query_matches_live_qmd(
        "lex: trustworthy\nhyde: cargo",
        &["-C", "2"],
        "broader-corpus lex+hyde routed query candidate-limit json should match live qmd order on the maintained six-doc query-shaped corpus",
        "broader-corpus lex+hyde routed query candidate-limit json should match live qmd scores on the maintained six-doc query-shaped corpus",
    )?;
    assert_broader_query_shaped_query_matches_live_qmd(
        "intent: compare\nlex: trustworthy\nvec: retrieval",
        &["-C", "2"],
        "broader-corpus intent+lex+vec routed query candidate-limit json should match live qmd order on the maintained six-doc query-shaped corpus",
        "broader-corpus intent+lex+vec routed query candidate-limit json should match live qmd scores on the maintained six-doc query-shaped corpus",
    )?;
    assert_broader_query_shaped_query_matches_live_qmd(
        "intent: compare\nlex: trustworthy\nhyde: cargo",
        &["-C", "2"],
        "broader-corpus intent+lex+hyde routed query candidate-limit json should match live qmd order on the maintained six-doc query-shaped corpus",
        "broader-corpus intent+lex+hyde routed query candidate-limit json should match live qmd scores on the maintained six-doc query-shaped corpus",
    )
}

#[test]
fn query_typed_lex_and_vec_on_broader_query_shaped_corpus_no_rerank_matches_live_qmd_when_lexical_branch_drops_out()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "lex: cargo\nvec: trustworthy retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?,
        "broader-corpus routed query --no-rerank json should match live qmd order on the maintained six-doc query-shaped corpus when the lexical branch drops out and the vector branch carries the route"
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?,
        "broader-corpus routed query --no-rerank json should match live qmd reciprocal final-rank score shape on the maintained six-doc query-shaped corpus when the lexical branch drops out and the vector branch carries the route"
    );

    Ok(())
}

#[test]
fn query_typed_lex_and_vec_on_broader_query_shaped_corpus_no_rerank_matches_live_qmd_order_and_scores()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "lex: trustworthy\nvec: retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?,
        "broader-corpus routed lex+vec --no-rerank json should now match live qmd order on the maintained six-doc query-shaped corpus"
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?,
        "broader-corpus routed lex+vec --no-rerank json should now match live qmd reciprocal final-rank score shape on the maintained six-doc query-shaped corpus"
    );

    Ok(())
}

#[test]
fn query_typed_lex_and_vec_on_broader_query_shaped_corpus_matches_live_qmd_order_and_scores()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "lex: trustworthy\nvec: retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?,
        "broader-corpus routed lex+vec json should now match live qmd order on the maintained six-doc query-shaped corpus"
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?,
        "broader-corpus routed lex+vec json should now match live qmd scores on the maintained six-doc query-shaped corpus"
    );

    Ok(())
}

#[test]
fn query_typed_intent_lex_and_vec_on_broader_query_shaped_corpus_matches_live_qmd_order_and_scores()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "intent: compare\nlex: trustworthy\nvec: retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?,
        "broader-corpus routed intent+lex+vec json should now match live qmd order on the maintained six-doc query-shaped corpus"
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?,
        "broader-corpus routed intent+lex+vec json should now match live qmd scores on the maintained six-doc query-shaped corpus"
    );

    Ok(())
}

#[test]
fn query_typed_lex_and_hyde_on_broader_query_shaped_corpus_matches_live_qmd_order_and_scores()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "lex: trustworthy\nhyde: cargo";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?,
        "broader-corpus routed lex+hyde json should now match live qmd order on the maintained six-doc query-shaped corpus"
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?,
        "broader-corpus routed lex+hyde json should now match live qmd scores on the maintained six-doc query-shaped corpus"
    );

    Ok(())
}

#[test]
fn query_typed_lex_and_hyde_on_broader_query_shaped_corpus_no_rerank_matches_live_qmd_order_and_scores()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "lex: trustworthy\nhyde: cargo";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?,
        "broader-corpus routed lex+hyde --no-rerank json should now match live qmd order on the maintained six-doc query-shaped corpus"
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?,
        "broader-corpus routed lex+hyde --no-rerank json should now match live qmd reciprocal final-rank scores on the maintained six-doc query-shaped corpus"
    );

    Ok(())
}

#[test]
fn query_typed_intent_lex_and_hyde_on_broader_query_shaped_corpus_matches_live_qmd_order_and_scores()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "intent: compare\nlex: trustworthy\nhyde: cargo";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?,
        "broader-corpus routed intent+lex+hyde json should now match live qmd order on the maintained six-doc query-shaped corpus"
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?,
        "broader-corpus routed intent+lex+hyde json should now match live qmd scores on the maintained six-doc query-shaped corpus"
    );

    Ok(())
}

#[test]
fn query_typed_intent_lex_and_hyde_on_broader_query_shaped_corpus_no_rerank_matches_live_qmd_order_and_scores()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "intent: compare\nlex: trustworthy\nhyde: cargo";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?,
        "broader-corpus routed intent+lex+hyde --no-rerank json should now match live qmd order on the maintained six-doc query-shaped corpus"
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?,
        "broader-corpus routed intent+lex+hyde --no-rerank json should now match live qmd reciprocal final-rank scores on the maintained six-doc query-shaped corpus"
    );

    Ok(())
}

#[test]
fn query_typed_intent_lex_vec_and_hyde_on_broader_query_shaped_corpus_matches_live_qmd_order_and_scores()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "intent: compare\nlex: trustworthy\nvec: retrieval\nhyde: cargo";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?,
        "broader-corpus routed intent+lex+vec+hyde json should now match live qmd order on the maintained six-doc query-shaped corpus"
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?,
        "broader-corpus routed intent+lex+vec+hyde json should now match live qmd scores on the maintained six-doc query-shaped corpus"
    );

    Ok(())
}

#[test]
fn query_typed_lex_vec_and_hyde_on_broader_query_shaped_corpus_matches_live_qmd_order_and_scores()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "lex: trustworthy\nvec: retrieval\nhyde: cargo";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?,
        "broader-corpus routed lex+vec+hyde json should now match live qmd order on the maintained six-doc query-shaped corpus"
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?,
        "broader-corpus routed lex+vec+hyde json should now match live qmd scores on the maintained six-doc query-shaped corpus"
    );

    Ok(())
}

#[test]
fn query_typed_lex_vec_and_hyde_on_broader_query_shaped_corpus_no_rerank_matches_live_qmd_order_and_scores()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "lex: trustworthy\nvec: retrieval\nhyde: cargo";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?,
        "broader-corpus routed lex+vec+hyde --no-rerank json should now match live qmd order on the maintained six-doc query-shaped corpus"
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?,
        "broader-corpus routed lex+vec+hyde --no-rerank json should now match live qmd reciprocal final-rank score shape on the maintained six-doc query-shaped corpus"
    );

    Ok(())
}

#[test]
fn query_typed_vec_and_hyde_on_broader_query_shaped_corpus_matches_live_qmd_order_and_close_scores()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "vec: trustworthy retrieval\nhyde: cargo";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?,
        "broader-corpus routed query vec+hyde json should now match live qmd order on the maintained six-doc query-shaped corpus"
    );

    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?,
        "broader-corpus routed query vec+hyde json should now match live qmd scores on the maintained six-doc query-shaped corpus"
    );

    Ok(())
}

#[test]
fn query_typed_vec_and_hyde_document_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "vec: trustworthy retrieval\nhyde: cargo";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_typed_hyde_then_vec_document_preserves_secondary_hit_contract_like_live_qmd()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "hyde: cargo\nvec: trustworthy retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    let smart_hits = parse_smart_query_search_hits_in_order(&smart_query_output)?;
    let qmd_hits = parse_qmd_search_hits_in_order(&qmd_output)?;

    assert_eq!(
        smart_hits
            .iter()
            .map(|hit| hit.path.as_str())
            .collect::<Vec<_>>(),
        qmd_hits
            .iter()
            .map(|hit| hit.path.as_str())
            .collect::<Vec<_>>()
    );
    assert_eq!(smart_hits, qmd_hits);
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_typed_hyde_then_vec_on_broader_query_shaped_corpus_matches_live_qmd_order_and_scores()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "hyde: cargo\nvec: trustworthy retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?,
        "broader-corpus routed query hyde+vec json should match live qmd order when the lead hyde term has no exact corpus witness on the maintained six-doc query-shaped corpus"
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?,
        "broader-corpus routed query hyde+vec json should match live qmd scores when the lead hyde term has no exact corpus witness on the maintained six-doc query-shaped corpus"
    );

    Ok(())
}

#[test]
fn query_typed_hyde_then_vec_on_broader_query_shaped_corpus_no_rerank_matches_live_qmd_order_and_scores()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "hyde: cargo\nvec: trustworthy retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?,
        "broader-corpus routed query hyde+vec --no-rerank json should match live qmd order when the lead hyde term has no exact corpus witness on the maintained six-doc query-shaped corpus"
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?,
        "broader-corpus routed query hyde+vec --no-rerank json should match live qmd reciprocal final-rank score shape when the lead hyde term has no exact corpus witness on the maintained six-doc query-shaped corpus"
    );

    Ok(())
}

#[test]
fn query_multi_term_typed_vec_and_hyde_document_all_matches_live_qmd_key_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "vec: trustworthy retrieval\nhyde: cargo";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--all",
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--all",
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_typed_lex_and_vec_document_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "lex: ship\nvec: trustworthy retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_intent_and_single_term_lex_on_broader_query_shaped_corpus_matches_live_qmd_order_and_scores()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "intent: compare\nlex: trustworthy";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    if let Some(qmd_query_count) = parse_qmd_structured_query_count(&qmd_output) {
        assert_eq!(
            qmd_query_count, 1,
            "live qmd broader intent+lex probe should stay on one structured lexical query when it emits a runtime prelude"
        );
    }

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?,
        "broader-corpus routed intent+lex json should now match live qmd order on the maintained six-doc query-shaped corpus"
    );

    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?,
        "broader-corpus routed intent+lex json should now match live qmd scores on the maintained six-doc query-shaped corpus"
    );

    Ok(())
}

#[test]
fn query_intent_and_single_term_lex_on_broader_query_shaped_corpus_no_rerank_matches_live_qmd_order_and_scores()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "intent: compare\nlex: trustworthy";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;

    if let Some(qmd_query_count) = parse_qmd_structured_query_count(&qmd_output) {
        assert_eq!(
            qmd_query_count, 1,
            "live qmd broader intent+lex --no-rerank probe should stay on one structured lexical query when it emits a runtime prelude"
        );
    }

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?,
        "broader-corpus routed intent+lex --no-rerank json should now match live qmd order on the maintained six-doc query-shaped corpus"
    );

    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?,
        "broader-corpus routed intent+lex --no-rerank json should now match live qmd reciprocal final-rank scores on the maintained six-doc query-shaped corpus"
    );

    Ok(())
}

#[test]
fn query_typed_lex_and_vec_document_candidate_limit_matches_live_qmd_key_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "lex: ship\nvec: trustworthy retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--candidate-limit",
            "1",
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--candidate-limit",
            "1",
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_typed_lex_and_vec_document_no_rerank_matches_live_qmd_key_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "lex: ship\nvec: trustworthy retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_single_term_typed_vec_document_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "vec: retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_multi_line_vector_document_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "vec: retrieval\nvec: cargo";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_multi_line_hyde_document_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "hyde: retrieval\nhyde: cargo";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_multi_line_vector_document_candidate_limit_matches_live_qmd_key_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "vec: retrieval\nvec: cargo";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--candidate-limit",
            "1",
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--candidate-limit",
            "1",
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_multi_line_hyde_document_candidate_limit_matches_live_qmd_key_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "hyde: retrieval\nhyde: cargo";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--candidate-limit",
            "1",
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--candidate-limit",
            "1",
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_multi_line_hyde_document_no_rerank_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "hyde: retrieval\nhyde: cargo";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_typed_lex_vec_and_hyde_document_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "lex: trustworthy\nvec: retrieval\nhyde: cargo";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_typed_lex_vec_and_hyde_document_no_rerank_matches_live_qmd_key_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "lex: trustworthy\nvec: retrieval\nhyde: cargo";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--no-rerank",
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_intent_and_lex_document_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "intent: comparison\nlex: trustworthy retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_intent_and_hyde_document_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "intent: comparison\nhyde: trustworthy retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_intent_and_vec_document_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "intent: comparison\nvec: trustworthy retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_intent_vec_and_hyde_document_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "intent: comparison\nvec: trustworthy retrieval\nhyde: cargo";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_intent_lex_and_vec_document_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "intent: comparison\nlex: ship\nvec: trustworthy retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_non_leading_mixed_case_intent_vec_and_hyde_document_matches_live_qmd_key_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "VeC: trustworthy retrieval\nINTENT: comparison\nHyDe: cargo";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_uppercase_expand_document_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "EXPAND: retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );
    assert_eq!(
        parse_smart_query_search_scores(&smart_query_output)?,
        parse_qmd_search_scores(&qmd_output)?
    );

    Ok(())
}

#[test]
fn query_expand_document_rejects_mixed_typed_lines_like_live_qmd_key_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let query = "expand: retrieval\nvec: trustworthy retrieval";
    let smart_query_output = run_smart_query_capture(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_capture_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert!(!smart_query_output.success);
    assert!(!qmd_output.success);
    assert!(smart_query_output.stderr.contains(
        "Line 1 starts with expand:, but query documents cannot mix expand with typed lines. Submit a single expand query instead."
    ));
    assert!(qmd_output.stderr.contains(
        "Line 1 starts with expand:, but query documents cannot mix expand with typed lines. Submit a single expand query instead."
    ));

    Ok(())
}

#[test]
fn query_empty_expand_document_rejects_like_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let query = "expand:   ";
    let smart_query_output = run_smart_query_capture(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_capture_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert!(!smart_query_output.success);
    assert!(!qmd_output.success);
    assert!(
        smart_query_output
            .stderr
            .contains("expand: query must include text.")
    );
    assert!(
        qmd_output
            .stderr
            .contains("expand: query must include text.")
    );

    Ok(())
}

#[test]
fn query_intent_only_document_rejects_like_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let query = "intent: comparison";
    let smart_query_output = run_smart_query_capture(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_capture_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert!(!smart_query_output.success);
    assert!(!qmd_output.success);
    assert!(
        smart_query_output
            .stderr
            .contains("intent: cannot appear alone. Add at least one lex:, vec:, or hyde: line.")
    );
    assert!(
        qmd_output
            .stderr
            .contains("intent: cannot appear alone. Add at least one lex:, vec:, or hyde: line.")
    );

    Ok(())
}

#[test]
fn query_empty_typed_line_rejects_like_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let query = "vec:   ";
    let smart_query_output = run_smart_query_capture(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_capture_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert!(!smart_query_output.success);
    assert!(!qmd_output.success);
    assert!(
        smart_query_output
            .stderr
            .contains("Line 1 (vec:) must include text.")
    );
    assert!(
        qmd_output
            .stderr
            .contains("Line 1 (vec:) must include text.")
    );

    Ok(())
}

#[test]
fn query_unbalanced_quote_rejects_like_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let query = "lex: \"trustworthy retrieval";
    let smart_query_output = run_smart_query_capture(
        harness.path(),
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_capture_harness(
        &harness,
        &[
            "query",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert!(!smart_query_output.success);
    assert!(!qmd_output.success);
    assert!(
        smart_query_output
            .stderr
            .contains("Line 1 (lex): Query text has an unmatched double quote")
    );
    assert!(qmd_output.stderr.contains("Line 1 (lex):"));
    assert!(qmd_output.stderr.contains("unmatched double quote"));

    Ok(())
}

#[test]
fn cleanup_help_surface_routes_to_root_help_like_live_qmd() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let repo_root = Path::new(env!("CARGO_MANIFEST_DIR")).join("../..");
    let smart_query_output = run_smart_query(repo_root.as_path(), &["cleanup", "--help"])?;
    let qmd_output = run_qmd(repo_root.as_path(), &["cleanup", "--help"])?;

    assert!(smart_query_output.contains("Usage: smart-query <COMMAND>"));
    assert!(
        smart_query_output
            .contains("cleanup     Repair or remove untrusted persisted embedding state")
    );
    assert!(!smart_query_output.contains("Usage: smart-query cleanup [OPTIONS]"));
    assert!(
        !smart_query_output
            .contains("Without this flag, cleanup only reports what it would change")
    );

    assert!(qmd_output.contains("qmd — Quick Markdown Search"));
    assert!(qmd_output.contains("qmd <command> [options]"));
    assert!(qmd_output.contains("qmd cleanup                   - Clear caches, vacuum DB"));
    assert!(!qmd_output.contains("Without this flag, cleanup only reports what it would change"));

    Ok(())
}

#[test]
fn vsearch_help_surface_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let repo_root = Path::new(env!("CARGO_MANIFEST_DIR")).join("../..");
    let smart_query_output = run_smart_query(repo_root.as_path(), &["vsearch", "--help"])?;
    let qmd_output = run_qmd(repo_root.as_path(), &["vsearch", "--help"])?;

    assert!(
        smart_query_output.contains("Persisted-state vector search for one registered collection")
    );
    assert!(smart_query_output.contains("--collection <COLLECTION>"));
    assert!(smart_query_output.contains("--json"));
    assert!(smart_query_output.contains("--max-docs-per-batch <MAX_DOCS_PER_BATCH>"));
    assert!(smart_query_output.contains("--max-batch-mb <MAX_BATCH_MB>"));
    assert!(!smart_query_output.contains("--corpus-root"));

    assert!(qmd_output.contains("qmd vsearch <query>"));
    assert!(qmd_output.contains("--json"));
    assert!(qmd_output.contains("--collection <name>"));
    assert!(qmd_output.contains("--max-docs-per-batch <n>"));
    assert!(qmd_output.contains("--max-batch-mb <n>"));

    Ok(())
}

#[test]
fn embed_runtime_contract_builds_registered_collection_state() -> Result<(), String> {
    let harness = HarnessWorkspace::setup()?;

    let smart_query_output =
        run_smart_query(harness.path(), &["embed", "-c", &harness.collection_name])?;

    assert!(smart_query_output.contains("smart-query embed"));
    assert!(smart_query_output.contains(&format!("Collection:   {}", harness.collection_name)));
    assert!(smart_query_output.contains("Documents:"));
    assert!(smart_query_output.contains("Chunks:"));
    assert!(smart_query_output.contains("State:"));

    let state_path = harness
        .path()
        .join("state/embeddings")
        .join(format!("{}.json", harness.collection_name));
    assert!(
        state_path.exists(),
        "embed should persist collection state at {}",
        state_path.display()
    );

    Ok(())
}

#[test]
fn cleanup_runtime_contract_reports_dry_run_json_summary() -> Result<(), String> {
    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;
    run_smart_query(harness.path(), &["embed", "-c", &harness.collection_name])?;

    let output = run_smart_query(harness.path(), &["cleanup", "--json"])?;
    let parsed: Value = serde_json::from_str(&output).map_err(|error| error.to_string())?;

    assert_eq!(parsed["dry_run"], Value::Bool(true));
    assert!(parsed["summary"]["total_actions"].as_u64().is_some());
    assert!(parsed["registry_repairs"].is_array());
    assert!(parsed["state_file_removals"].is_array());

    Ok(())
}

#[test]
fn vsearch_json_runtime_contract_matches_live_qmd_primary_prefix_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "trustworthy retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "vsearch",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "vsearch",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    let smart_query = parse_smart_query_search_hits_in_order(&smart_query_output)?;
    let qmd = parse_qmd_search_hits_in_order(&qmd_output)?;

    assert!(
        !smart_query.is_empty(),
        "smart-query vsearch should return at least one hit"
    );
    assert!(
        smart_query.iter().all(|hit| hit
            .path
            .contains(&format!("qmd://{}/", harness.collection_name))),
        "smart-query vsearch should stay collection-scoped"
    );
    assert!(
        !qmd.is_empty(),
        "live qmd vsearch should return some hits on this host after embedding"
    );
    assert!(
        qmd.iter().all(|hit| hit
            .path
            .contains(&format!("qmd://{}/", harness.collection_name))),
        "live qmd vsearch should stay collection-scoped when invoked with --collection"
    );
    assert!(
        qmd_output.starts_with('[') && qmd_output.ends_with(']'),
        "live qmd vsearch should emit json output"
    );
    assert!(
        smart_query.len() <= qmd.len(),
        "smart-query should not surface more default json hits than live qmd on this host"
    );
    assert_eq!(
        smart_query.as_slice(),
        &qmd[..smart_query.len()],
        "smart-query default json hits should stay aligned with the live-qmd leading prefix even when qmd surfaces extra semantic tail hits"
    );

    Ok(())
}

#[test]
fn vsearch_json_runtime_contract_matches_live_qmd_key_contracts_for_sparse_single_term_query()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "vsearch",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "vsearch",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );

    Ok(())
}

#[test]
fn vsearch_files_runtime_contract_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "trustworthy retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "vsearch",
            query,
            "--collection",
            &harness.collection_name,
            "--files",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "vsearch",
            query,
            "--collection",
            &harness.collection_name,
            "--files",
        ],
    )?;

    assert_eq!(
        parse_search_files_output(&smart_query_output)?,
        parse_search_files_output(&strip_qmd_vsearch_runtime_prelude(&qmd_output))?
    );

    Ok(())
}

#[test]
fn vsearch_default_output_runtime_contract_matches_live_qmd_leading_prefix_with_explicit_result_window()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "trustworthy retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "vsearch",
            query,
            "--collection",
            &harness.collection_name,
            "-n",
            "20",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "vsearch",
            query,
            "--collection",
            &harness.collection_name,
            "-n",
            "20",
        ],
    )?;

    let smart_query = parse_search_default_output(&smart_query_output)?;
    let qmd = parse_search_default_output(&strip_qmd_vsearch_runtime_prelude(&qmd_output))?;

    assert!(
        !smart_query.is_empty(),
        "smart-query vsearch should render at least one default-output hit with an explicit result window"
    );
    assert!(
        smart_query.len() <= qmd.len(),
        "smart-query should not render more explicit-window default-output hits than live qmd on this sparse fixture"
    );
    assert_eq!(
        smart_query.as_slice(),
        &qmd[..smart_query.len()],
        "smart-query explicit-window default output should stay aligned with the live-qmd leading prefix even when qmd surfaces extra low-score tail hits"
    );

    Ok(())
}

#[test]
fn vsearch_json_runtime_contract_on_broader_query_shaped_corpus_matches_live_qmd_collection_scoped_hit_set()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "trustworthy retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "vsearch",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "vsearch",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    if let Some(qmd_query_count) = parse_qmd_vsearch_runtime_query_count(&qmd_output) {
        assert!(
            qmd_query_count > 1,
            "live qmd broader-corpus default vsearch should announce a helper-family search instead of one literal query when it emits a runtime prelude"
        );
    }

    let smart_query = parse_smart_query_search_hits(&smart_query_output)?;
    let qmd = parse_qmd_search_hits(&qmd_output)?;

    assert_eq!(smart_query.len(), 6);
    assert_eq!(
        smart_query, qmd,
        "broader-corpus default vsearch json should stay collection-scoped and match the live-qmd hit set even while default ordering still differs on this host"
    );

    Ok(())
}

#[test]
fn vsearch_default_output_runtime_contract_on_broader_query_shaped_corpus_matches_live_qmd_hit_set()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-vsearch-query-shaped")?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "trustworthy retrieval";
    let smart_query_output = run_smart_query(
        harness.path(),
        &["vsearch", query, "--collection", &harness.collection_name],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &["vsearch", query, "--collection", &harness.collection_name],
    )?;

    if let Some(qmd_query_count) = parse_qmd_vsearch_runtime_query_count(&qmd_output) {
        assert!(
            qmd_query_count > 1,
            "live qmd broader-corpus default vsearch should announce a helper-family search instead of one literal query when it emits a runtime prelude"
        );
    }

    let mut smart_query = parse_search_default_output(&smart_query_output)?;
    let mut qmd = parse_search_default_output(&strip_qmd_vsearch_runtime_prelude(&qmd_output))?;

    smart_query.sort_by(|left, right| {
        left.location
            .cmp(&right.location)
            .then(left.docid.cmp(&right.docid))
    });
    qmd.sort_by(|left, right| {
        left.location
            .cmp(&right.location)
            .then(left.docid.cmp(&right.docid))
    });

    assert_eq!(smart_query.len(), 5);
    assert_eq!(
        smart_query, qmd,
        "broader-corpus default vsearch human output should match the live-qmd default-window hit set even while default ordering still differs on this host"
    );

    Ok(())
}

#[test]
fn vsearch_default_output_low_score_fixture_remains_unstable_on_live_qmd_without_explicit_result_window()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection_with_embeddings(&harness)?;

    let query = "trustworthy retrieval";
    let smart_query_default = run_smart_query(
        harness.path(),
        &["vsearch", query, "--collection", &harness.collection_name],
    )?;
    let qmd_default = run_qmd_harness(
        &harness,
        &["vsearch", query, "--collection", &harness.collection_name],
    )?;
    let qmd_json = run_qmd_harness(
        &harness,
        &[
            "vsearch",
            query,
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;

    let qmd_default_stripped = strip_qmd_vsearch_runtime_prelude(&qmd_default);
    assert!(
        qmd_default_stripped == "No results found."
            || qmd_default_stripped.contains("/memory-notes.md:"),
        "live qmd default output on this sparse low-score fixture should keep the same coarse unstable shape: either no-result text or a rendered memory-notes hit"
    );
    assert_eq!(parse_search_default_output(&smart_query_default)?.len(), 1);
    assert_eq!(parse_qmd_search_hits_in_order(&qmd_json)?.len(), 1);

    Ok(())
}

#[test]
fn status_help_surface_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let repo_root = Path::new(env!("CARGO_MANIFEST_DIR")).join("../..");
    let smart_query_output = run_smart_query(repo_root.as_path(), &["status", "--help"])?;
    let qmd_output = run_qmd(repo_root.as_path(), &["status", "--help"])?;

    assert!(smart_query_output.contains("Show corpus, registry, and embedding lifecycle status"));
    assert!(smart_query_output.contains("--collection <COLLECTION>"));
    assert!(smart_query_output.contains("--json"));
    assert!(qmd_output.contains("qmd status"));
    assert!(qmd_output.contains("View index + collection health"));

    Ok(())
}

#[test]
fn status_matches_live_qmd_section_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let smart_query_output = run_smart_query(
        harness.path(),
        &["status", "--collection", &harness.collection_name],
    )?;
    let qmd_output = run_qmd_harness(&harness, &["status", &harness.collection_name])?;

    let smart_query = parse_smart_query_status(&smart_query_output, &harness.collection_name);
    let qmd = parse_qmd_status(&qmd_output, &harness.collection_name);

    assert!(smart_query.has_collection);
    assert!(qmd.has_collection);
    assert_eq!(smart_query.collection_file_count, Some(2));
    assert_eq!(qmd.collection_file_count, Some(2));
    assert_eq!(smart_query.has_index, qmd.has_index);
    assert_eq!(smart_query.has_models, qmd.has_models);
    assert_eq!(smart_query.has_device, qmd.has_device);

    Ok(())
}

#[test]
fn status_json_runtime_contract_reports_registered_collection_summary() -> Result<(), String> {
    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let output = run_smart_query(
        harness.path(),
        &["status", "--collection", &harness.collection_name, "--json"],
    )?;
    let parsed: Value = serde_json::from_str(&output).map_err(|error| error.to_string())?;

    assert_eq!(
        parsed["collection"],
        Value::String(harness.collection_name.clone())
    );
    assert_eq!(parsed["document_count"].as_u64(), Some(2));
    assert!(parsed["registry"].is_object());
    assert!(parsed["registered_collections"].is_array());
    assert!(parsed["index"].is_object());
    assert!(parsed["models"].is_object());
    assert!(parsed["device"].is_object());

    Ok(())
}

const EXPANDED_CORPUS_HIT_QUERIES: &[&str] = &[
    "deterministic corpus",
    "snippet",
    "snippet stability",
    "snippet stable",
    "side by side parity",
    "registry",
    "registry health",
    "health",
    "aggregate registry",
    "aggregate registry health",
    "aggregate registry summaries",
    "snapshot",
    "snapshot drift",
    "snapshot drifts",
    "snapshot visible",
    "snapshot drift visible",
    "line mapping",
    "path mapping",
    "line mapping matter",
    "trust",
    "trustworthy retrieval",
    "retrieval trust",
    "trustworthy line mapping",
    "query coverage",
    "query coverages",
    "broader query coverage",
    "queries",
    "qmd evidence",
    "path and line mapping",
    "mapping matters",
    "status output",
    "status outputs",
    "status output drift",
    "status output release",
    "status drift",
    "cargo workspace",
    "ship cargo workspace",
    "cargo workspace scaffold",
    "cargo workspace freeze",
    "release checklist",
    "freeze command surface",
    "glossy demo",
    "glossy demos",
    "cell wants",
    "corpus",
    "memory",
    "memory synthesis",
    "vague synthesis",
    "registries",
    "matters",
    "summary",
    "summaries",
    "mapping freeze",
    "demos registry",
    "evidence search",
    "output release",
    "release surface",
    "qmd evidence search",
];

const EXPANDED_CORPUS_SCORE_QUERIES: &[(&str, f32)] = &[
    ("snippet", 0.02),
    ("snippet stability", 0.01),
    ("side by side parity", 0.02),
    ("registry", 0.01),
    ("registries", 0.01),
    ("matter", 0.03),
    ("matters", 0.03),
    ("summary", 0.04),
    ("summaries", 0.04),
    ("health", 0.03),
    ("aggregate registry health", 0.01),
    ("aggregate registry", 0.01),
    ("snapshot", 0.01),
    ("snapshot drift", 0.0),
    ("snapshot drifts", 0.0),
    ("line mapping", 0.08),
    ("trust", 0.05),
    ("trustworthy retrieval", 0.03),
    ("deterministic corpus", 0.01),
    ("query coverage", 0.01),
    ("queries", 0.03),
    ("cargo workspace", 0.05),
    ("qmd evidence", 0.01),
    ("status output", 0.05),
    ("status outputs", 0.02),
    ("glossy demo", 0.02),
    ("glossy demos", 0.02),
    ("cell wants", 0.04),
    ("corpus", 0.02),
    ("memory", 0.04),
    ("path and line mapping", 0.03),
    ("ship cargo workspace", 0.02),
    ("cargo workspace scaffold", 0.02),
];

const SEARCH_PATH_CORPUS_HIT_QUERIES: &[&str] = &[
    "path formatting",
    "path format",
    "path formatting survive",
    "qmd style migration",
    "snippet anchors",
    "snippet anchor",
    "snippet anchors remain stable",
    "nested ordering",
    "nested path",
    "nested paths",
    "nested path formatting",
    "nested path formatting visible",
    "remain stable",
    "remain stable for",
    "direct hit",
    "direct hits",
    "direct hits remain stable",
    "stable direct hits",
    "deeper match",
    "deeper matches",
    "deeper matches remain stable",
    "deeper matches path order",
    "stable deeper matches",
    "nested collection uri",
    "qmd collection uris",
    "visible in qmd collection uris",
    "earlier matching line",
    "earlier matching lines",
    "earlier matching lines path order",
    "earlier line",
    "earlier lines",
];

const EXPANDED_CORPUS_RICHER_HUMAN_SEARCH_QUERIES: &[&str] = &[
    "trustworthy retrieval",
    "aggregate registry summaries",
    "cargo workspace freeze",
    "broader query coverage",
];

const NESTED_PATH_FULL_OUTPUT_QUERIES: &[&str] = &[
    "path formatting survive",
    "nested path formatting visible",
    "snippet anchors remain stable",
    "deeper matches path order",
];

const RICHER_FULL_OUTPUT_CORPUS_QUERIES: &[&str] = &[
    "path and line mapping",
    "broader query coverage",
    "status output",
    "snapshot drift visible",
    "registry health summaries",
];

const BLOCKY_FULL_OUTPUT_CORPUS_QUERIES: &[&str] = &[
    "rendered bodies",
    "code fence visibility",
    "blockquote detail",
    "appendix body visibility",
    "release notes",
];

const LISTY_FULL_OUTPUT_CORPUS_QUERIES: &[&str] = &[
    "checklist items",
    "ordered rollout",
    "nested bullets visible",
    "release readiness",
    "mapping substeps",
];

const TABLEY_FULL_OUTPUT_CORPUS_QUERIES: &[&str] = &[
    "table headers visible",
    "owner column stays visible",
    "readiness status rows",
    "mapping confidence cells",
    "release table notes",
];

const LINKY_FULL_OUTPUT_CORPUS_QUERIES: &[&str] = &[
    "inline link labels",
    "reference target definitions",
    "autolink witness lines",
    "audit trail anchors",
    "release handoff links",
];

const SECTIONY_FULL_OUTPUT_CORPUS_QUERIES: &[&str] = &[
    "milestone headings visible",
    "decision section anchors",
    "registry chapter markers",
    "handoff subsection detail",
    "mapping appendix headings",
];

const INLINEY_FULL_OUTPUT_CORPUS_QUERIES: &[&str] = &[
    "bold emphasis visible",
    "inline code spans",
    "escaped markdown markers",
    "command backticks visible",
    "strikethrough audit note",
];

const FOOTNOTEY_FULL_OUTPUT_CORPUS_QUERIES: &[&str] = &[
    "footnote labels visible",
    "backreference markers",
    "citation detail",
    "supporting note body",
    "release footnote trail",
];

const RICHER_FULL_OUTPUT_CORPUS_SCORE_QUERIES: &[(&str, f32)] = &[
    ("path and line mapping", 0.04),
    ("broader query coverage", 0.03),
    ("status output", 0.03),
    ("snapshot drift visible", 0.10),
    ("registry health summaries", 0.03),
];

#[test]
fn search_expanded_corpus_matches_live_qmd_hit_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    for query in EXPANDED_CORPUS_HIT_QUERIES {
        let smart_query_output = run_smart_query(
            harness.path(),
            &[
                "search",
                query,
                "--collection",
                &harness.collection_name,
                "--json",
            ],
        )?;
        let qmd_output = run_qmd_harness(
            &harness,
            &["search", query, &harness.collection_name, "--json"],
        )?;

        let smart_query = parse_smart_query_search_hits_in_order(&smart_query_output)?;
        let qmd = parse_qmd_search_hits_in_order(&qmd_output)?;

        assert_eq!(
            smart_query, qmd,
            "expanded-corpus drift for query `{query}`"
        );
    }

    Ok(())
}

#[test]
fn search_expanded_corpus_scores_stay_within_live_qmd_tolerance() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    assert_search_scores_stay_within_live_qmd_tolerance(
        &harness,
        EXPANDED_CORPUS_SCORE_QUERIES,
        "expanded-corpus",
    )
}

fn assert_search_scores_stay_within_live_qmd_tolerance(
    harness: &HarnessWorkspace,
    queries: &[(&str, f32)],
    corpus_label: &str,
) -> Result<(), String> {
    for (query, max_drift) in queries {
        let smart_query_output = run_smart_query(
            harness.path(),
            &[
                "search",
                query,
                "--collection",
                &harness.collection_name,
                "--json",
            ],
        )?;
        let qmd_output = run_qmd_harness(
            harness,
            &["search", query, &harness.collection_name, "--json"],
        )?;

        let smart_query_scores = parse_smart_query_search_scores(&smart_query_output)?;
        let qmd_scores = parse_qmd_search_scores(&qmd_output)?;

        assert_eq!(
            smart_query_scores.len(),
            qmd_scores.len(),
            "{corpus_label} score result-count drift for `{query}`"
        );

        for (smart_query_score, qmd_score) in smart_query_scores.iter().zip(qmd_scores.iter()) {
            let observed_drift = (smart_query_score.score - qmd_score.score).abs();
            assert!(
                observed_drift <= *max_drift + 0.001,
                "{corpus_label} search JSON score drift for `{query}` was too large: smart-query={}, qmd={}, observed_drift={}, tolerance={}",
                smart_query_score.score,
                qmd_score.score,
                observed_drift,
                max_drift,
            );
        }
    }

    Ok(())
}

#[test]
fn search_richer_full_output_corpus_matches_live_qmd_hit_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-full")?;
    prepare_qmd_collection(&harness)?;

    for query in RICHER_FULL_OUTPUT_CORPUS_QUERIES {
        let smart_query_output = run_smart_query(
            harness.path(),
            &[
                "search",
                query,
                "--collection",
                &harness.collection_name,
                "--json",
            ],
        )?;
        let qmd_output = run_qmd_harness(
            &harness,
            &["search", query, &harness.collection_name, "--json"],
        )?;

        let smart_query = parse_smart_query_search_hits_in_order(&smart_query_output)?;
        let qmd = parse_qmd_search_hits_in_order(&qmd_output)?;

        assert_eq!(
            smart_query, qmd,
            "richer-full-output corpus drift for query `{query}`"
        );
    }

    Ok(())
}

#[test]
fn search_richer_full_output_corpus_scores_stay_within_live_qmd_tolerance() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-full")?;
    prepare_qmd_collection(&harness)?;

    assert_search_scores_stay_within_live_qmd_tolerance(
        &harness,
        RICHER_FULL_OUTPUT_CORPUS_SCORE_QUERIES,
        "richer-full-output corpus",
    )
}

#[test]
fn search_richer_full_output_corpus_default_output_matches_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-full")?;
    prepare_qmd_collection(&harness)?;

    assert_search_default_output_matches_live_qmd_for_queries(
        &harness,
        RICHER_FULL_OUTPUT_CORPUS_QUERIES,
        "richer-full-output corpus",
    )
}

#[test]
fn search_richer_full_output_corpus_files_match_live_qmd_output_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-full")?;
    prepare_qmd_collection(&harness)?;

    assert_search_files_matches_live_qmd_for_queries(
        &harness,
        RICHER_FULL_OUTPUT_CORPUS_QUERIES,
        "richer-full-output corpus",
    )
}

#[test]
fn search_nested_path_corpus_matches_live_qmd_hit_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    for query in SEARCH_PATH_CORPUS_HIT_QUERIES {
        let smart_query_output = run_smart_query(
            harness.path(),
            &[
                "search",
                query,
                "--collection",
                &harness.collection_name,
                "--json",
            ],
        )?;
        let qmd_output = run_qmd_harness(
            &harness,
            &["search", query, &harness.collection_name, "--json"],
        )?;

        let smart_query = parse_smart_query_search_hits_in_order(&smart_query_output)?;
        let qmd = parse_qmd_search_hits_in_order(&qmd_output)?;

        assert_eq!(
            smart_query, qmd,
            "nested-path expanded search drift for query `{query}`"
        );
    }

    Ok(())
}

fn assert_search_human_output_matches_live_qmd_for_queries_with_flags(
    harness: &HarnessWorkspace,
    queries: &[&str],
    corpus_label: &str,
    smart_query_flags: &[&str],
    qmd_flags: &[&str],
    mode_label: &str,
) -> Result<(), String> {
    for query in queries {
        let mut smart_query_args = vec!["search", query, "--collection", &harness.collection_name];
        smart_query_args.extend_from_slice(smart_query_flags);
        let smart_query_output = run_smart_query(harness.path(), &smart_query_args)?;

        let mut qmd_args = vec!["search", query, &harness.collection_name];
        qmd_args.extend_from_slice(qmd_flags);
        let qmd_output = run_qmd_harness(harness, &qmd_args)?;

        if smart_query_output.trim() == "No results found."
            || qmd_output.trim() == "No results found."
        {
            assert_eq!(
                smart_query_output.trim(),
                qmd_output.trim(),
                "{corpus_label} {mode_label} search no-results drift for query `{query}`"
            );
            continue;
        }

        assert_eq!(
            parse_search_default_output(&smart_query_output)?,
            parse_search_default_output(&qmd_output)?,
            "{corpus_label} {mode_label} search output drift for query `{query}`"
        );
    }

    Ok(())
}

fn assert_search_default_output_matches_live_qmd_for_queries(
    harness: &HarnessWorkspace,
    queries: &[&str],
    corpus_label: &str,
) -> Result<(), String> {
    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        harness,
        queries,
        corpus_label,
        &[],
        &[],
        "default",
    )
}

fn assert_search_files_matches_live_qmd_for_queries(
    harness: &HarnessWorkspace,
    queries: &[&str],
    corpus_label: &str,
) -> Result<(), String> {
    for query in queries {
        let smart_query_output = run_smart_query(
            harness.path(),
            &[
                "search",
                query,
                "--collection",
                &harness.collection_name,
                "--files",
            ],
        )?;
        let qmd_output = run_qmd_harness(
            harness,
            &["search", query, &harness.collection_name, "--files"],
        )?;

        assert_eq!(
            parse_search_files_output(&smart_query_output)?,
            parse_search_files_output(&qmd_output)?,
            "{corpus_label} search --files drift for query `{query}`"
        );
    }

    Ok(())
}

fn assert_search_full_json_matches_live_qmd_for_queries(
    harness: &HarnessWorkspace,
    queries: &[&str],
    corpus_label: &str,
) -> Result<(), String> {
    for query in queries {
        let smart_query_output = run_smart_query(
            harness.path(),
            &[
                "search",
                query,
                "--collection",
                &harness.collection_name,
                "--full",
                "--json",
            ],
        )?;
        let qmd_output = run_qmd_harness(
            harness,
            &[
                "search",
                query,
                &harness.collection_name,
                "--full",
                "--json",
            ],
        )?;

        assert_eq!(
            parse_search_full_json_output(&smart_query_output)?,
            parse_search_full_json_output(&qmd_output)?,
            "{corpus_label} search --full --json drift for query `{query}`"
        );
    }

    Ok(())
}

fn assert_search_full_csv_matches_live_qmd_for_queries(
    harness: &HarnessWorkspace,
    queries: &[&str],
    corpus_label: &str,
) -> Result<(), String> {
    for query in queries {
        let smart_query_output = run_smart_query(
            harness.path(),
            &[
                "search",
                query,
                "--collection",
                &harness.collection_name,
                "--full",
                "--csv",
            ],
        )?;
        let qmd_output = run_qmd_harness(
            harness,
            &["search", query, &harness.collection_name, "--full", "--csv"],
        )?;

        assert_eq!(
            parse_search_csv_output(&smart_query_output)?,
            parse_search_csv_output(&qmd_output)?,
            "{corpus_label} search --full --csv drift for query `{query}`"
        );
    }

    Ok(())
}

fn assert_search_full_text_output_matches_live_qmd_for_queries(
    harness: &HarnessWorkspace,
    queries: &[&str],
    corpus_label: &str,
    format_flag: &str,
) -> Result<(), String> {
    for query in queries {
        let smart_query_output = run_smart_query(
            harness.path(),
            &[
                "search",
                query,
                "--collection",
                &harness.collection_name,
                "--full",
                format_flag,
            ],
        )?;
        let qmd_output = run_qmd_harness(
            harness,
            &[
                "search",
                query,
                &harness.collection_name,
                "--full",
                format_flag,
            ],
        )?;

        assert_eq!(
            normalize_output_lines(&smart_query_output),
            normalize_output_lines(&qmd_output),
            "{corpus_label} search --full {format_flag} drift for query `{query}`"
        );
    }

    Ok(())
}

#[test]
fn search_expanded_corpus_default_output_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    assert_search_default_output_matches_live_qmd_for_queries(
        &harness,
        EXPANDED_CORPUS_HIT_QUERIES,
        "expanded-corpus",
    )
}

#[test]
fn search_expanded_corpus_files_match_live_qmd_output_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    assert_search_files_matches_live_qmd_for_queries(
        &harness,
        EXPANDED_CORPUS_HIT_QUERIES,
        "expanded-corpus",
    )
}

#[test]
fn search_expanded_corpus_full_output_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        EXPANDED_CORPUS_RICHER_HUMAN_SEARCH_QUERIES,
        "expanded-corpus",
        &["--full"],
        &["--full"],
        "full",
    )
}

#[test]
fn search_expanded_corpus_full_line_numbers_match_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        EXPANDED_CORPUS_RICHER_HUMAN_SEARCH_QUERIES,
        "expanded-corpus",
        &["--full", "--line-numbers"],
        &["--full", "--line-numbers"],
        "full --line-numbers",
    )
}

#[test]
fn search_expanded_corpus_explain_output_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-expanded")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        EXPANDED_CORPUS_RICHER_HUMAN_SEARCH_QUERIES,
        "expanded-corpus",
        &["--explain"],
        &["--explain"],
        "explain",
    )
}

#[test]
fn search_richer_full_output_corpus_full_output_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-full")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        RICHER_FULL_OUTPUT_CORPUS_QUERIES,
        "richer-full-output corpus",
        &["--full"],
        &["--full"],
        "full",
    )
}

#[test]
fn search_richer_full_output_corpus_full_line_numbers_match_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-full")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        RICHER_FULL_OUTPUT_CORPUS_QUERIES,
        "richer-full-output corpus",
        &["--full", "--line-numbers"],
        &["--full", "--line-numbers"],
        "full --line-numbers",
    )
}

#[test]
fn search_richer_full_output_corpus_explain_output_matches_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-full")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        RICHER_FULL_OUTPUT_CORPUS_QUERIES,
        "richer-full-output corpus",
        &["--explain"],
        &["--explain"],
        "explain",
    )
}

#[test]
fn search_richer_full_output_corpus_full_json_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-full")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_json_matches_live_qmd_for_queries(
        &harness,
        RICHER_FULL_OUTPUT_CORPUS_QUERIES,
        "richer-full-output corpus",
    )
}

#[test]
fn search_richer_full_output_corpus_full_csv_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-full")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_csv_matches_live_qmd_for_queries(
        &harness,
        RICHER_FULL_OUTPUT_CORPUS_QUERIES,
        "richer-full-output corpus",
    )
}

#[test]
fn search_richer_full_output_corpus_full_markdown_matches_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-full")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_text_output_matches_live_qmd_for_queries(
        &harness,
        RICHER_FULL_OUTPUT_CORPUS_QUERIES,
        "richer-full-output corpus",
        "--md",
    )
}

#[test]
fn search_richer_full_output_corpus_full_xml_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-full")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_text_output_matches_live_qmd_for_queries(
        &harness,
        RICHER_FULL_OUTPUT_CORPUS_QUERIES,
        "richer-full-output corpus",
        "--xml",
    )
}

#[test]
fn search_blocky_full_output_corpus_matches_live_qmd_hit_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-blocks")?;
    prepare_qmd_collection(&harness)?;

    for query in BLOCKY_FULL_OUTPUT_CORPUS_QUERIES {
        let smart_query_output = run_smart_query(
            harness.path(),
            &[
                "search",
                query,
                "--collection",
                &harness.collection_name,
                "--json",
            ],
        )?;
        let qmd_output = run_qmd_harness(
            &harness,
            &["search", query, &harness.collection_name, "--json"],
        )?;

        let smart_query = parse_smart_query_search_hits_in_order(&smart_query_output)?;
        let qmd = parse_qmd_search_hits_in_order(&qmd_output)?;

        assert_eq!(
            smart_query, qmd,
            "blocky-full-output corpus drift for query `{query}`"
        );
    }

    Ok(())
}

#[test]
fn search_blocky_full_output_corpus_default_output_matches_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-blocks")?;
    prepare_qmd_collection(&harness)?;

    assert_search_default_output_matches_live_qmd_for_queries(
        &harness,
        BLOCKY_FULL_OUTPUT_CORPUS_QUERIES,
        "blocky-full-output corpus",
    )
}

#[test]
fn search_blocky_full_output_corpus_files_match_live_qmd_output_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-blocks")?;
    prepare_qmd_collection(&harness)?;

    assert_search_files_matches_live_qmd_for_queries(
        &harness,
        BLOCKY_FULL_OUTPUT_CORPUS_QUERIES,
        "blocky-full-output corpus",
    )
}

#[test]
fn search_blocky_full_output_corpus_full_output_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-blocks")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        BLOCKY_FULL_OUTPUT_CORPUS_QUERIES,
        "blocky-full-output corpus",
        &["--full"],
        &["--full"],
        "full",
    )
}

#[test]
fn search_blocky_full_output_corpus_full_line_numbers_match_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-blocks")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        BLOCKY_FULL_OUTPUT_CORPUS_QUERIES,
        "blocky-full-output corpus",
        &["--full", "--line-numbers"],
        &["--full", "--line-numbers"],
        "full --line-numbers",
    )
}

#[test]
fn search_blocky_full_output_corpus_explain_output_matches_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-blocks")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        BLOCKY_FULL_OUTPUT_CORPUS_QUERIES,
        "blocky-full-output corpus",
        &["--explain"],
        &["--explain"],
        "explain",
    )
}

#[test]
fn search_blocky_full_output_corpus_full_json_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-blocks")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_json_matches_live_qmd_for_queries(
        &harness,
        BLOCKY_FULL_OUTPUT_CORPUS_QUERIES,
        "blocky-full-output corpus",
    )
}

#[test]
fn search_blocky_full_output_corpus_full_csv_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-blocks")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_csv_matches_live_qmd_for_queries(
        &harness,
        BLOCKY_FULL_OUTPUT_CORPUS_QUERIES,
        "blocky-full-output corpus",
    )
}

#[test]
fn search_blocky_full_output_corpus_full_markdown_matches_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-blocks")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_text_output_matches_live_qmd_for_queries(
        &harness,
        BLOCKY_FULL_OUTPUT_CORPUS_QUERIES,
        "blocky-full-output corpus",
        "--md",
    )
}

#[test]
fn search_blocky_full_output_corpus_full_xml_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-blocks")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_text_output_matches_live_qmd_for_queries(
        &harness,
        BLOCKY_FULL_OUTPUT_CORPUS_QUERIES,
        "blocky-full-output corpus",
        "--xml",
    )
}

#[test]
fn search_listy_full_output_corpus_matches_live_qmd_hit_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-lists")?;
    prepare_qmd_collection(&harness)?;

    for query in LISTY_FULL_OUTPUT_CORPUS_QUERIES {
        let smart_query_output = run_smart_query(
            harness.path(),
            &[
                "search",
                query,
                "--collection",
                &harness.collection_name,
                "--json",
            ],
        )?;
        let qmd_output = run_qmd_harness(
            &harness,
            &["search", query, &harness.collection_name, "--json"],
        )?;

        let smart_query = parse_smart_query_search_hits_in_order(&smart_query_output)?;
        let qmd = parse_qmd_search_hits_in_order(&qmd_output)?;

        assert_eq!(
            smart_query, qmd,
            "listy-full-output corpus drift for query `{query}`"
        );
    }

    Ok(())
}

#[test]
fn search_listy_full_output_corpus_default_output_matches_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-lists")?;
    prepare_qmd_collection(&harness)?;

    assert_search_default_output_matches_live_qmd_for_queries(
        &harness,
        LISTY_FULL_OUTPUT_CORPUS_QUERIES,
        "listy-full-output corpus",
    )
}

#[test]
fn search_listy_full_output_corpus_files_match_live_qmd_output_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-lists")?;
    prepare_qmd_collection(&harness)?;

    assert_search_files_matches_live_qmd_for_queries(
        &harness,
        LISTY_FULL_OUTPUT_CORPUS_QUERIES,
        "listy-full-output corpus",
    )
}

#[test]
fn search_listy_full_output_corpus_full_output_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-lists")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        LISTY_FULL_OUTPUT_CORPUS_QUERIES,
        "listy-full-output corpus",
        &["--full"],
        &["--full"],
        "full",
    )
}

#[test]
fn search_listy_full_output_corpus_full_line_numbers_match_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-lists")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        LISTY_FULL_OUTPUT_CORPUS_QUERIES,
        "listy-full-output corpus",
        &["--full", "--line-numbers"],
        &["--full", "--line-numbers"],
        "full --line-numbers",
    )
}

#[test]
fn search_listy_full_output_corpus_explain_output_matches_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-lists")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        LISTY_FULL_OUTPUT_CORPUS_QUERIES,
        "listy-full-output corpus",
        &["--explain"],
        &["--explain"],
        "explain",
    )
}

#[test]
fn search_listy_full_output_corpus_full_json_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-lists")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_json_matches_live_qmd_for_queries(
        &harness,
        LISTY_FULL_OUTPUT_CORPUS_QUERIES,
        "listy-full-output corpus",
    )
}

#[test]
fn search_listy_full_output_corpus_full_csv_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-lists")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_csv_matches_live_qmd_for_queries(
        &harness,
        LISTY_FULL_OUTPUT_CORPUS_QUERIES,
        "listy-full-output corpus",
    )
}

#[test]
fn search_listy_full_output_corpus_full_markdown_matches_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-lists")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_text_output_matches_live_qmd_for_queries(
        &harness,
        LISTY_FULL_OUTPUT_CORPUS_QUERIES,
        "listy-full-output corpus",
        "--md",
    )
}

#[test]
fn search_listy_full_output_corpus_full_xml_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-lists")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_text_output_matches_live_qmd_for_queries(
        &harness,
        LISTY_FULL_OUTPUT_CORPUS_QUERIES,
        "listy-full-output corpus",
        "--xml",
    )
}

#[test]
fn search_tabley_full_output_corpus_matches_live_qmd_hit_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-tables")?;
    prepare_qmd_collection(&harness)?;

    for query in TABLEY_FULL_OUTPUT_CORPUS_QUERIES {
        let smart_query_output = run_smart_query(
            harness.path(),
            &[
                "search",
                query,
                "--collection",
                &harness.collection_name,
                "--json",
            ],
        )?;
        let qmd_output = run_qmd_harness(
            &harness,
            &["search", query, &harness.collection_name, "--json"],
        )?;

        let smart_query = parse_smart_query_search_hits_in_order(&smart_query_output)?;
        let qmd = parse_qmd_search_hits_in_order(&qmd_output)?;

        assert_eq!(
            smart_query, qmd,
            "tabley-full-output corpus drift for query `{query}`"
        );
    }

    Ok(())
}

#[test]
fn search_tabley_full_output_corpus_default_output_matches_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-tables")?;
    prepare_qmd_collection(&harness)?;

    assert_search_default_output_matches_live_qmd_for_queries(
        &harness,
        TABLEY_FULL_OUTPUT_CORPUS_QUERIES,
        "tabley-full-output corpus",
    )
}

#[test]
fn search_tabley_full_output_corpus_files_match_live_qmd_output_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-tables")?;
    prepare_qmd_collection(&harness)?;

    assert_search_files_matches_live_qmd_for_queries(
        &harness,
        TABLEY_FULL_OUTPUT_CORPUS_QUERIES,
        "tabley-full-output corpus",
    )
}

#[test]
fn search_tabley_full_output_corpus_full_output_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-tables")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        TABLEY_FULL_OUTPUT_CORPUS_QUERIES,
        "tabley-full-output corpus",
        &["--full"],
        &["--full"],
        "full",
    )
}

#[test]
fn search_tabley_full_output_corpus_full_line_numbers_match_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-tables")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        TABLEY_FULL_OUTPUT_CORPUS_QUERIES,
        "tabley-full-output corpus",
        &["--full", "--line-numbers"],
        &["--full", "--line-numbers"],
        "full --line-numbers",
    )
}

#[test]
fn search_tabley_full_output_corpus_explain_output_matches_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-tables")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        TABLEY_FULL_OUTPUT_CORPUS_QUERIES,
        "tabley-full-output corpus",
        &["--explain"],
        &["--explain"],
        "explain",
    )
}

#[test]
fn search_tabley_full_output_corpus_full_json_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-tables")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_json_matches_live_qmd_for_queries(
        &harness,
        TABLEY_FULL_OUTPUT_CORPUS_QUERIES,
        "tabley-full-output corpus",
    )
}

#[test]
fn search_tabley_full_output_corpus_full_csv_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-tables")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_csv_matches_live_qmd_for_queries(
        &harness,
        TABLEY_FULL_OUTPUT_CORPUS_QUERIES,
        "tabley-full-output corpus",
    )
}

#[test]
fn search_tabley_full_output_corpus_full_markdown_matches_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-tables")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_text_output_matches_live_qmd_for_queries(
        &harness,
        TABLEY_FULL_OUTPUT_CORPUS_QUERIES,
        "tabley-full-output corpus",
        "--md",
    )
}

#[test]
fn search_tabley_full_output_corpus_full_xml_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-tables")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_text_output_matches_live_qmd_for_queries(
        &harness,
        TABLEY_FULL_OUTPUT_CORPUS_QUERIES,
        "tabley-full-output corpus",
        "--xml",
    )
}

#[test]
fn search_linky_full_output_corpus_matches_live_qmd_hit_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-links")?;
    prepare_qmd_collection(&harness)?;

    for query in LINKY_FULL_OUTPUT_CORPUS_QUERIES {
        let smart_query_output = run_smart_query(
            harness.path(),
            &[
                "search",
                query,
                "--collection",
                &harness.collection_name,
                "--json",
            ],
        )?;
        let qmd_output = run_qmd_harness(
            &harness,
            &["search", query, &harness.collection_name, "--json"],
        )?;

        let smart_query = parse_smart_query_search_hits_in_order(&smart_query_output)?;
        let qmd = parse_qmd_search_hits_in_order(&qmd_output)?;

        assert_eq!(
            smart_query, qmd,
            "linky-full-output corpus drift for query `{query}`"
        );
    }

    Ok(())
}

#[test]
fn search_linky_full_output_corpus_default_output_matches_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-links")?;
    prepare_qmd_collection(&harness)?;

    assert_search_default_output_matches_live_qmd_for_queries(
        &harness,
        LINKY_FULL_OUTPUT_CORPUS_QUERIES,
        "linky-full-output corpus",
    )
}

#[test]
fn search_linky_full_output_corpus_files_match_live_qmd_output_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-links")?;
    prepare_qmd_collection(&harness)?;

    assert_search_files_matches_live_qmd_for_queries(
        &harness,
        LINKY_FULL_OUTPUT_CORPUS_QUERIES,
        "linky-full-output corpus",
    )
}

#[test]
fn search_linky_full_output_corpus_full_output_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-links")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        LINKY_FULL_OUTPUT_CORPUS_QUERIES,
        "linky-full-output corpus",
        &["--full"],
        &["--full"],
        "full",
    )
}

#[test]
fn search_linky_full_output_corpus_full_line_numbers_match_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-links")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        LINKY_FULL_OUTPUT_CORPUS_QUERIES,
        "linky-full-output corpus",
        &["--full", "--line-numbers"],
        &["--full", "--line-numbers"],
        "full --line-numbers",
    )
}

#[test]
fn search_linky_full_output_corpus_explain_output_matches_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-links")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        LINKY_FULL_OUTPUT_CORPUS_QUERIES,
        "linky-full-output corpus",
        &["--explain"],
        &["--explain"],
        "explain",
    )
}

#[test]
fn search_linky_full_output_corpus_full_json_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-links")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_json_matches_live_qmd_for_queries(
        &harness,
        LINKY_FULL_OUTPUT_CORPUS_QUERIES,
        "linky-full-output corpus",
    )
}

#[test]
fn search_linky_full_output_corpus_full_csv_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-links")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_csv_matches_live_qmd_for_queries(
        &harness,
        LINKY_FULL_OUTPUT_CORPUS_QUERIES,
        "linky-full-output corpus",
    )
}

#[test]
fn search_linky_full_output_corpus_full_markdown_matches_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-links")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_text_output_matches_live_qmd_for_queries(
        &harness,
        LINKY_FULL_OUTPUT_CORPUS_QUERIES,
        "linky-full-output corpus",
        "--md",
    )
}

#[test]
fn search_linky_full_output_corpus_full_xml_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-links")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_text_output_matches_live_qmd_for_queries(
        &harness,
        LINKY_FULL_OUTPUT_CORPUS_QUERIES,
        "linky-full-output corpus",
        "--xml",
    )
}

#[test]
fn search_sectiony_full_output_corpus_matches_live_qmd_hit_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-sections")?;
    prepare_qmd_collection(&harness)?;

    for query in SECTIONY_FULL_OUTPUT_CORPUS_QUERIES {
        let smart_query_output = run_smart_query(
            harness.path(),
            &[
                "search",
                query,
                "--collection",
                &harness.collection_name,
                "--json",
            ],
        )?;
        let qmd_output = run_qmd_harness(
            &harness,
            &["search", query, &harness.collection_name, "--json"],
        )?;

        let smart_query = parse_smart_query_search_hits_in_order(&smart_query_output)?;
        let qmd = parse_qmd_search_hits_in_order(&qmd_output)?;

        assert_eq!(
            smart_query, qmd,
            "sectiony-full-output corpus drift for query `{query}`"
        );
    }

    Ok(())
}

#[test]
fn search_sectiony_full_output_corpus_default_output_matches_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-sections")?;
    prepare_qmd_collection(&harness)?;

    assert_search_default_output_matches_live_qmd_for_queries(
        &harness,
        SECTIONY_FULL_OUTPUT_CORPUS_QUERIES,
        "sectiony-full-output corpus",
    )
}

#[test]
fn search_sectiony_full_output_corpus_files_match_live_qmd_output_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-sections")?;
    prepare_qmd_collection(&harness)?;

    assert_search_files_matches_live_qmd_for_queries(
        &harness,
        SECTIONY_FULL_OUTPUT_CORPUS_QUERIES,
        "sectiony-full-output corpus",
    )
}

#[test]
fn search_sectiony_full_output_corpus_full_output_matches_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-sections")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        SECTIONY_FULL_OUTPUT_CORPUS_QUERIES,
        "sectiony-full-output corpus",
        &["--full"],
        &["--full"],
        "full",
    )
}

#[test]
fn search_sectiony_full_output_corpus_full_line_numbers_match_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-sections")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        SECTIONY_FULL_OUTPUT_CORPUS_QUERIES,
        "sectiony-full-output corpus",
        &["--full", "--line-numbers"],
        &["--full", "--line-numbers"],
        "full --line-numbers",
    )
}

#[test]
fn search_sectiony_full_output_corpus_explain_output_matches_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-sections")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        SECTIONY_FULL_OUTPUT_CORPUS_QUERIES,
        "sectiony-full-output corpus",
        &["--explain"],
        &["--explain"],
        "explain",
    )
}

#[test]
fn search_sectiony_full_output_corpus_full_json_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-sections")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_json_matches_live_qmd_for_queries(
        &harness,
        SECTIONY_FULL_OUTPUT_CORPUS_QUERIES,
        "sectiony-full-output corpus",
    )
}

#[test]
fn search_sectiony_full_output_corpus_full_csv_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-sections")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_csv_matches_live_qmd_for_queries(
        &harness,
        SECTIONY_FULL_OUTPUT_CORPUS_QUERIES,
        "sectiony-full-output corpus",
    )
}

#[test]
fn search_sectiony_full_output_corpus_full_markdown_matches_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-sections")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_text_output_matches_live_qmd_for_queries(
        &harness,
        SECTIONY_FULL_OUTPUT_CORPUS_QUERIES,
        "sectiony-full-output corpus",
        "--md",
    )
}

#[test]
fn search_sectiony_full_output_corpus_full_xml_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-sections")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_text_output_matches_live_qmd_for_queries(
        &harness,
        SECTIONY_FULL_OUTPUT_CORPUS_QUERIES,
        "sectiony-full-output corpus",
        "--xml",
    )
}

#[test]
fn search_inliney_full_output_corpus_matches_live_qmd_hit_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-inline")?;
    prepare_qmd_collection(&harness)?;

    for query in INLINEY_FULL_OUTPUT_CORPUS_QUERIES {
        let smart_query_output = run_smart_query(
            harness.path(),
            &[
                "search",
                query,
                "--collection",
                &harness.collection_name,
                "--json",
            ],
        )?;
        let qmd_output = run_qmd_harness(
            &harness,
            &["search", query, &harness.collection_name, "--json"],
        )?;

        let smart_query = parse_smart_query_search_hits_in_order(&smart_query_output)?;
        let qmd = parse_qmd_search_hits_in_order(&qmd_output)?;

        assert_eq!(
            smart_query, qmd,
            "inliney-full-output corpus drift for query `{query}`"
        );
    }

    Ok(())
}

#[test]
fn search_inliney_full_output_corpus_default_output_matches_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-inline")?;
    prepare_qmd_collection(&harness)?;

    assert_search_default_output_matches_live_qmd_for_queries(
        &harness,
        INLINEY_FULL_OUTPUT_CORPUS_QUERIES,
        "inliney-full-output corpus",
    )
}

#[test]
fn search_inliney_full_output_corpus_files_match_live_qmd_output_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-inline")?;
    prepare_qmd_collection(&harness)?;

    assert_search_files_matches_live_qmd_for_queries(
        &harness,
        INLINEY_FULL_OUTPUT_CORPUS_QUERIES,
        "inliney-full-output corpus",
    )
}

#[test]
fn search_inliney_full_output_corpus_full_output_matches_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-inline")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        INLINEY_FULL_OUTPUT_CORPUS_QUERIES,
        "inliney-full-output corpus",
        &["--full"],
        &["--full"],
        "full",
    )
}

#[test]
fn search_inliney_full_output_corpus_full_line_numbers_match_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-inline")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        INLINEY_FULL_OUTPUT_CORPUS_QUERIES,
        "inliney-full-output corpus",
        &["--full", "--line-numbers"],
        &["--full", "--line-numbers"],
        "full --line-numbers",
    )
}

#[test]
fn search_inliney_full_output_corpus_explain_output_matches_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-inline")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        INLINEY_FULL_OUTPUT_CORPUS_QUERIES,
        "inliney-full-output corpus",
        &["--explain"],
        &["--explain"],
        "explain",
    )
}

#[test]
fn search_inliney_full_output_corpus_full_json_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-inline")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_json_matches_live_qmd_for_queries(
        &harness,
        INLINEY_FULL_OUTPUT_CORPUS_QUERIES,
        "inliney-full-output corpus",
    )
}

#[test]
fn search_inliney_full_output_corpus_full_csv_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-inline")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_csv_matches_live_qmd_for_queries(
        &harness,
        INLINEY_FULL_OUTPUT_CORPUS_QUERIES,
        "inliney-full-output corpus",
    )
}

#[test]
fn search_inliney_full_output_corpus_full_markdown_matches_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-inline")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_text_output_matches_live_qmd_for_queries(
        &harness,
        INLINEY_FULL_OUTPUT_CORPUS_QUERIES,
        "inliney-full-output corpus",
        "--md",
    )
}

#[test]
fn search_inliney_full_output_corpus_full_xml_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-inline")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_text_output_matches_live_qmd_for_queries(
        &harness,
        INLINEY_FULL_OUTPUT_CORPUS_QUERIES,
        "inliney-full-output corpus",
        "--xml",
    )
}

#[test]
fn search_footnotey_full_output_corpus_matches_live_qmd_hit_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-footnotes")?;
    prepare_qmd_collection(&harness)?;

    for query in FOOTNOTEY_FULL_OUTPUT_CORPUS_QUERIES {
        let smart_query_output = run_smart_query(
            harness.path(),
            &[
                "search",
                query,
                "--collection",
                &harness.collection_name,
                "--json",
            ],
        )?;
        let qmd_output = run_qmd_harness(
            &harness,
            &["search", query, &harness.collection_name, "--json"],
        )?;

        let smart_query = parse_smart_query_search_hits_in_order(&smart_query_output)?;
        let qmd = parse_qmd_search_hits_in_order(&qmd_output)?;

        assert_eq!(
            smart_query, qmd,
            "footnotey-full-output corpus drift for query `{query}`"
        );
    }

    Ok(())
}

#[test]
fn search_footnotey_full_output_corpus_default_output_matches_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-footnotes")?;
    prepare_qmd_collection(&harness)?;

    assert_search_default_output_matches_live_qmd_for_queries(
        &harness,
        FOOTNOTEY_FULL_OUTPUT_CORPUS_QUERIES,
        "footnotey-full-output corpus",
    )
}

#[test]
fn search_footnotey_full_output_corpus_files_match_live_qmd_output_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-footnotes")?;
    prepare_qmd_collection(&harness)?;

    assert_search_files_matches_live_qmd_for_queries(
        &harness,
        FOOTNOTEY_FULL_OUTPUT_CORPUS_QUERIES,
        "footnotey-full-output corpus",
    )
}

#[test]
fn search_footnotey_full_output_corpus_full_output_matches_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-footnotes")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        FOOTNOTEY_FULL_OUTPUT_CORPUS_QUERIES,
        "footnotey-full-output corpus",
        &["--full"],
        &["--full"],
        "full",
    )
}

#[test]
fn search_footnotey_full_output_corpus_full_line_numbers_match_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-footnotes")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        FOOTNOTEY_FULL_OUTPUT_CORPUS_QUERIES,
        "footnotey-full-output corpus",
        &["--full", "--line-numbers"],
        &["--full", "--line-numbers"],
        "full --line-numbers",
    )
}

#[test]
fn search_footnotey_full_output_corpus_explain_output_matches_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-footnotes")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        FOOTNOTEY_FULL_OUTPUT_CORPUS_QUERIES,
        "footnotey-full-output corpus",
        &["--explain"],
        &["--explain"],
        "explain",
    )
}

#[test]
fn search_footnotey_full_output_corpus_full_json_matches_live_qmd_contracts() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-footnotes")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_json_matches_live_qmd_for_queries(
        &harness,
        FOOTNOTEY_FULL_OUTPUT_CORPUS_QUERIES,
        "footnotey-full-output corpus",
    )
}

#[test]
fn search_footnotey_full_output_corpus_full_csv_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-footnotes")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_csv_matches_live_qmd_for_queries(
        &harness,
        FOOTNOTEY_FULL_OUTPUT_CORPUS_QUERIES,
        "footnotey-full-output corpus",
    )
}

#[test]
fn search_footnotey_full_output_corpus_full_markdown_matches_live_qmd_contracts()
-> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-footnotes")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_text_output_matches_live_qmd_for_queries(
        &harness,
        FOOTNOTEY_FULL_OUTPUT_CORPUS_QUERIES,
        "footnotey-full-output corpus",
        "--md",
    )
}

#[test]
fn search_footnotey_full_output_corpus_full_xml_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-footnotes")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_text_output_matches_live_qmd_for_queries(
        &harness,
        FOOTNOTEY_FULL_OUTPUT_CORPUS_QUERIES,
        "footnotey-full-output corpus",
        "--xml",
    )
}

#[test]
fn search_nested_path_corpus_default_output_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_search_default_output_matches_live_qmd_for_queries(
        &harness,
        SEARCH_PATH_CORPUS_HIT_QUERIES,
        "nested-path corpus",
    )
}

#[test]
fn search_nested_path_corpus_files_match_live_qmd_output_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_search_files_matches_live_qmd_for_queries(
        &harness,
        SEARCH_PATH_CORPUS_HIT_QUERIES,
        "nested-path corpus",
    )
}

#[test]
fn search_nested_path_corpus_full_output_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        NESTED_PATH_FULL_OUTPUT_QUERIES,
        "nested-path corpus",
        &["--full"],
        &["--full"],
        "full",
    )
}

#[test]
fn search_nested_path_corpus_full_line_numbers_match_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        NESTED_PATH_FULL_OUTPUT_QUERIES,
        "nested-path corpus",
        &["--full", "--line-numbers"],
        &["--full", "--line-numbers"],
        "full --line-numbers",
    )
}

#[test]
fn search_nested_path_corpus_explain_output_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_search_human_output_matches_live_qmd_for_queries_with_flags(
        &harness,
        NESTED_PATH_FULL_OUTPUT_QUERIES,
        "nested-path corpus",
        &["--explain"],
        &["--explain"],
        "explain",
    )
}

#[test]
fn search_nested_path_corpus_full_json_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_json_matches_live_qmd_for_queries(
        &harness,
        NESTED_PATH_FULL_OUTPUT_QUERIES,
        "nested-path corpus",
    )
}

#[test]
fn search_nested_path_corpus_full_csv_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_csv_matches_live_qmd_for_queries(
        &harness,
        NESTED_PATH_FULL_OUTPUT_QUERIES,
        "nested-path corpus",
    )
}

#[test]
fn search_nested_path_corpus_full_markdown_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_text_output_matches_live_qmd_for_queries(
        &harness,
        NESTED_PATH_FULL_OUTPUT_QUERIES,
        "nested-path corpus",
        "--md",
    )
}

#[test]
fn search_nested_path_corpus_full_xml_matches_live_qmd_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-paths")?;
    prepare_qmd_collection(&harness)?;

    assert_search_full_text_output_matches_live_qmd_for_queries(
        &harness,
        NESTED_PATH_FULL_OUTPUT_QUERIES,
        "nested-path corpus",
        "--xml",
    )
}

#[test]
fn get_matches_live_qmd_output() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "get",
            &format!("qmd://{}/memory-notes.md:1", harness.collection_name),
            "-l",
            "4",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "get",
            &format!("qmd://{}/memory-notes.md:1", harness.collection_name),
            "-l",
            "4",
        ],
    )?;

    assert_eq!(smart_query_output, qmd_output);

    Ok(())
}

#[test]
fn ls_matches_live_qmd_rows() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let smart_query_output = run_smart_query(
        harness.path(),
        &["ls", "--collection", &harness.collection_name],
    )?;
    let qmd_output = run_qmd_harness(&harness, &["ls", &harness.collection_name])?;

    assert_eq!(
        normalize_output_lines(&smart_query_output),
        normalize_output_lines(&qmd_output)
    );

    Ok(())
}

#[test]
fn search_matches_live_qmd_key_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "search",
            "trust",
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &["search", "trust", &harness.collection_name, "--json"],
    )?;

    let smart_query = parse_smart_query_search(&smart_query_output)?;
    let qmd = parse_qmd_search(&qmd_output)?;

    assert_eq!(smart_query.docid, qmd.docid);
    assert_eq!(smart_query.path, qmd.path);
    assert_eq!(smart_query.title, qmd.title);
    assert!(!smart_query.snippet.is_empty());
    assert_eq!(smart_query.snippet, qmd.snippet);

    Ok(())
}

#[test]
fn search_without_explicit_limit_matches_live_qmd_human_default_result_count() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-default-limit")?;
    prepare_qmd_collection(&harness)?;

    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "search",
            "default limit parity",
            "--collection",
            &harness.collection_name,
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &["search", "default limit parity", &harness.collection_name],
    )?;

    let smart_query_scores = parse_search_score_percents(&smart_query_output)?;
    let qmd_scores = parse_search_score_percents(&qmd_output)?;

    assert_eq!(smart_query_scores.len(), 5);
    assert_eq!(qmd_scores.len(), 5);

    Ok(())
}

#[test]
fn search_json_without_explicit_limit_matches_live_qmd_default_result_count() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-default-limit")?;
    prepare_qmd_collection(&harness)?;

    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "search",
            "default limit parity",
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "search",
            "default limit parity",
            &harness.collection_name,
            "--json",
        ],
    )?;

    let smart_query = parse_smart_query_search_hits_in_order(&smart_query_output)?;
    let qmd = parse_qmd_search_hits_in_order(&qmd_output)?;

    assert_eq!(smart_query.len(), 6);
    assert_eq!(qmd.len(), 6);
    assert_eq!(smart_query, qmd);

    Ok(())
}

#[test]
fn search_files_without_explicit_limit_matches_live_qmd_default_result_count() -> Result<(), String>
{
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-default-limit")?;
    prepare_qmd_collection(&harness)?;

    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "search",
            "default limit parity",
            "--collection",
            &harness.collection_name,
            "--files",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "search",
            "default limit parity",
            &harness.collection_name,
            "--files",
        ],
    )?;

    let smart_query_rows = parse_search_files_output(&smart_query_output)?;
    let qmd_rows = parse_search_files_output(&qmd_output)?;

    assert_eq!(smart_query_rows.len(), 6);
    assert_eq!(qmd_rows.len(), 6);
    assert_eq!(smart_query_rows, qmd_rows);

    Ok(())
}

#[test]
fn search_all_matches_live_qmd_human_output_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup_with_fixture_dir("fixtures/corpus-search-default-limit")?;
    prepare_qmd_collection(&harness)?;

    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "search",
            "default limit parity",
            "--collection",
            &harness.collection_name,
            "--all",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "search",
            "default limit parity",
            &harness.collection_name,
            "--all",
        ],
    )?;

    let smart_query_hits = parse_search_default_output(&smart_query_output)?;
    let qmd_hits = parse_search_default_output(&qmd_output)?;

    assert_eq!(smart_query_hits.len(), 6);
    assert_eq!(qmd_hits.len(), 6);
    assert_eq!(smart_query_hits, qmd_hits);

    Ok(())
}

#[test]
fn search_min_score_matches_live_qmd_json_filtering() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "search",
            "line mapping",
            "--collection",
            &harness.collection_name,
            "--json",
            "--min-score",
            "0.88",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "search",
            "line mapping",
            &harness.collection_name,
            "--json",
            "--min-score",
            "0.88",
        ],
    )?;

    assert_eq!(smart_query_output.trim(), "[]");
    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        vec![]
    );
    assert_eq!(smart_query_output, qmd_output);

    Ok(())
}

#[test]
fn search_default_output_matches_live_qmd_score_percents() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    for query in ["trust", "line mapping"] {
        let max_percent_drift = match query {
            "line mapping" => 2,
            _ => 1,
        };
        let smart_query_output = run_smart_query(
            harness.path(),
            &["search", query, "--collection", &harness.collection_name],
        )?;
        let qmd_output = run_qmd_harness(&harness, &["search", query, &harness.collection_name])?;
        let smart_query_scores = parse_search_score_percents(&smart_query_output)?;
        let qmd_scores = parse_search_score_percents(&qmd_output)?;

        assert_eq!(smart_query_scores.len(), qmd_scores.len());

        for (smart_query_score, qmd_score) in smart_query_scores.iter().zip(qmd_scores.iter()) {
            assert!(
                smart_query_score.abs_diff(*qmd_score) <= max_percent_drift,
                "search score percent drift for `{query}` was too large: smart-query={smart_query_score}, qmd={qmd_score}, tolerance={max_percent_drift}"
            );
        }
    }

    Ok(())
}

#[test]
fn search_files_matches_live_qmd_output() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "search",
            "line mapping",
            "--collection",
            &harness.collection_name,
            "--files",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "search",
            "line mapping",
            &harness.collection_name,
            "--files",
        ],
    )?;

    assert_eq!(
        parse_search_files_output(&smart_query_output)?,
        parse_search_files_output(&qmd_output)?
    );

    Ok(())
}

#[test]
fn search_csv_matches_live_qmd_output_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "search",
            "line mapping",
            "--collection",
            &harness.collection_name,
            "--csv",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &["search", "line mapping", &harness.collection_name, "--csv"],
    )?;

    assert_eq!(
        parse_search_csv_output(&smart_query_output)?,
        parse_search_csv_output(&qmd_output)?
    );

    Ok(())
}

#[test]
fn search_markdown_matches_live_qmd_output_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "search",
            "line mapping",
            "--collection",
            &harness.collection_name,
            "--md",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &["search", "line mapping", &harness.collection_name, "--md"],
    )?;

    assert_eq!(
        normalize_output_lines(&smart_query_output),
        normalize_output_lines(&qmd_output)
    );

    Ok(())
}

#[test]
fn search_xml_matches_live_qmd_output_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "search",
            "line mapping",
            "--collection",
            &harness.collection_name,
            "--xml",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &["search", "line mapping", &harness.collection_name, "--xml"],
    )?;

    assert_eq!(
        normalize_output_lines(&smart_query_output),
        normalize_output_lines(&qmd_output)
    );

    Ok(())
}

#[test]
fn search_full_json_matches_live_qmd_output_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "search",
            "line mapping",
            "--collection",
            &harness.collection_name,
            "--full",
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "search",
            "line mapping",
            &harness.collection_name,
            "--full",
            "--json",
        ],
    )?;

    assert_eq!(
        parse_search_full_json_output(&smart_query_output)?,
        parse_search_full_json_output(&qmd_output)?
    );

    Ok(())
}

#[test]
fn search_full_csv_matches_live_qmd_output_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "search",
            "line mapping",
            "--collection",
            &harness.collection_name,
            "--full",
            "--csv",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "search",
            "line mapping",
            &harness.collection_name,
            "--full",
            "--csv",
        ],
    )?;

    assert_eq!(
        parse_search_csv_output(&smart_query_output)?,
        parse_search_csv_output(&qmd_output)?
    );

    Ok(())
}

#[test]
fn search_full_markdown_matches_live_qmd_output_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "search",
            "line mapping",
            "--collection",
            &harness.collection_name,
            "--full",
            "--md",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "search",
            "line mapping",
            &harness.collection_name,
            "--full",
            "--md",
        ],
    )?;

    assert_eq!(
        normalize_output_lines(&smart_query_output),
        normalize_output_lines(&qmd_output)
    );

    Ok(())
}

#[test]
fn search_full_xml_matches_live_qmd_output_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "search",
            "line mapping",
            "--collection",
            &harness.collection_name,
            "--full",
            "--xml",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "search",
            "line mapping",
            &harness.collection_name,
            "--full",
            "--xml",
        ],
    )?;

    assert_eq!(
        normalize_output_lines(&smart_query_output),
        normalize_output_lines(&qmd_output)
    );

    Ok(())
}

#[test]
fn search_explain_matches_live_qmd_observed_output_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let smart_query_human = run_smart_query(
        harness.path(),
        &[
            "search",
            "trust",
            "--collection",
            &harness.collection_name,
            "--explain",
        ],
    )?;
    let qmd_human = run_qmd_harness(
        &harness,
        &["search", "trust", &harness.collection_name, "--explain"],
    )?;

    assert_eq!(
        parse_search_default_output(&smart_query_human)?,
        parse_search_default_output(&qmd_human)?
    );

    let smart_query_json = run_smart_query(
        harness.path(),
        &[
            "search",
            "trust",
            "--collection",
            &harness.collection_name,
            "--explain",
            "--json",
        ],
    )?;
    let qmd_json = run_qmd_harness(
        &harness,
        &[
            "search",
            "trust",
            &harness.collection_name,
            "--explain",
            "--json",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits(&smart_query_json)?,
        parse_qmd_search_hits(&qmd_json)?
    );

    Ok(())
}

#[test]
fn search_line_numbers_matches_live_qmd_default_output() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "search",
            "line mapping",
            "--collection",
            &harness.collection_name,
            "--line-numbers",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "search",
            "line mapping",
            &harness.collection_name,
            "--line-numbers",
        ],
    )?;

    assert_eq!(
        parse_search_default_output(&smart_query_output)?,
        parse_search_default_output(&qmd_output)?
    );

    Ok(())
}

#[test]
fn search_line_numbers_match_live_qmd_json_snippets() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "search",
            "line mapping",
            "--collection",
            &harness.collection_name,
            "--json",
            "--line-numbers",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &[
            "search",
            "line mapping",
            &harness.collection_name,
            "--json",
            "--line-numbers",
        ],
    )?;

    assert_eq!(
        parse_smart_query_search_hits_in_order(&smart_query_output)?,
        parse_qmd_search_hits_in_order(&qmd_output)?
    );

    Ok(())
}

#[test]
fn search_json_scores_match_live_qmd() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    for query in ["trust", "line mapping"] {
        let max_score_drift = match query {
            "line mapping" => 0.02,
            _ => 0.011,
        };
        let smart_query_output = run_smart_query(
            harness.path(),
            &[
                "search",
                query,
                "--collection",
                &harness.collection_name,
                "--json",
            ],
        )?;
        let qmd_output = run_qmd_harness(
            &harness,
            &["search", query, &harness.collection_name, "--json"],
        )?;
        let smart_query_scores = parse_smart_query_search_scores(&smart_query_output)?;
        let qmd_scores = parse_qmd_search_scores(&qmd_output)?;

        assert_eq!(smart_query_scores.len(), qmd_scores.len());

        for (smart_query_score, qmd_score) in smart_query_scores.iter().zip(qmd_scores.iter()) {
            let observed_drift = (smart_query_score.score - qmd_score.score).abs();
            assert!(
                observed_drift <= max_score_drift,
                "search JSON score drift for `{query}` was too large: smart-query={}, qmd={}, observed_drift={}, tolerance={}",
                smart_query_score.score,
                qmd_score.score,
                observed_drift,
                max_score_drift,
            );
        }
    }

    Ok(())
}

#[test]
fn search_line_mapping_query_matches_live_qmd_hit_contracts() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "search",
            "line mapping",
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &["search", "line mapping", &harness.collection_name, "--json"],
    )?;

    let smart_query = parse_smart_query_search_hits(&smart_query_output)?;
    let qmd = parse_qmd_search_hits(&qmd_output)?;

    assert_eq!(smart_query.len(), 2);
    assert_eq!(smart_query, qmd);

    Ok(())
}

#[test]
fn search_line_mapping_query_matches_live_qmd_ordering() -> Result<(), String> {
    if !qmd_available() {
        eprintln!("skipping qmd side-by-side test because `qmd` is not available on PATH");
        return Ok(());
    }

    let _guard = qmd_test_guard()?;

    let harness = HarnessWorkspace::setup()?;
    prepare_qmd_collection(&harness)?;

    let smart_query_output = run_smart_query(
        harness.path(),
        &[
            "search",
            "line mapping",
            "--collection",
            &harness.collection_name,
            "--json",
        ],
    )?;
    let qmd_output = run_qmd_harness(
        &harness,
        &["search", "line mapping", &harness.collection_name, "--json"],
    )?;

    let smart_query = parse_smart_query_search_hits_in_order(&smart_query_output)?;
    let qmd = parse_qmd_search_hits_in_order(&qmd_output)?;

    assert_eq!(smart_query.len(), 2);
    assert_eq!(smart_query, qmd);

    Ok(())
}

fn qmd_available() -> bool {
    Command::new("qmd")
        .arg("--help")
        .output()
        .map(|output| output.status.success())
        .unwrap_or(false)
}

fn qmd_test_lock() -> &'static Mutex<()> {
    static LOCK: OnceLock<Mutex<()>> = OnceLock::new();
    LOCK.get_or_init(|| Mutex::new(()))
}

fn qmd_process_lock() -> Result<&'static QmdProcessLock, String> {
    static LOCK: OnceLock<Result<QmdProcessLock, String>> = OnceLock::new();

    LOCK.get_or_init(|| {
        let file_lock = OpenOptions::new()
            .create(true)
            .truncate(false)
            .read(true)
            .write(true)
            .open(std::env::temp_dir().join("smart-query-qmd-side-by-side.lock"))
            .map_err(|error| error.to_string())?;

        file_lock
            .lock_exclusive()
            .map_err(|error| error.to_string())?;

        Ok(QmdProcessLock {
            _file_lock: file_lock,
        })
    })
    .as_ref()
    .map_err(Clone::clone)
}

fn qmd_test_guard() -> Result<QmdTestGuard, String> {
    let _ = qmd_process_lock()?;
    let process_guard = qmd_test_lock()
        .lock()
        .unwrap_or_else(|poisoned| poisoned.into_inner());

    Ok(QmdTestGuard {
        _process_guard: process_guard,
    })
}

fn prepare_qmd_collection(harness: &HarnessWorkspace) -> Result<(), String> {
    run_qmd_harness(
        harness,
        &[
            "collection",
            "add",
            "fixtures/corpus",
            "--name",
            &harness.collection_name,
            "--glob",
            "**/*.md",
        ],
    )?;
    run_qmd_harness(harness, &["update", &harness.collection_name])?;
    Ok(())
}

fn prepare_qmd_collection_with_embeddings(harness: &HarnessWorkspace) -> Result<(), String> {
    prepare_qmd_collection(harness)?;
    run_qmd_harness(harness, &["embed", "-c", &harness.collection_name])?;
    run_smart_query(harness.path(), &["embed", "-c", &harness.collection_name])?;
    Ok(())
}

fn prepare_qmd_collection_with_only_qmd_embeddings(
    harness: &HarnessWorkspace,
) -> Result<(), String> {
    prepare_qmd_collection(harness)?;
    run_qmd_harness(harness, &["embed", "-c", &harness.collection_name])?;
    Ok(())
}

fn prepare_smart_query_collection_with_embeddings(
    harness: &HarnessWorkspace,
) -> Result<(), String> {
    run_smart_query(harness.path(), &["embed", "-c", &harness.collection_name])?;
    Ok(())
}

fn prepare_split_query_expand_harnesses(split: &SplitHarnessWorkspace) -> Result<(), String> {
    prepare_smart_query_collection_with_embeddings(&split.smart_query)?;
    prepare_qmd_collection_with_only_qmd_embeddings(&split.qmd)?;
    Ok(())
}

fn assert_multi_get_outputs_match_live_qmd_on_fixture(fixture_dir: &str) -> Result<(), String> {
    let harness = HarnessWorkspace::setup_with_fixture_dir(fixture_dir)?;
    prepare_qmd_collection(&harness)?;

    let target = format!("qmd://{}/*.md", harness.collection_name);

    assert_multi_get_outputs_match_live_qmd(&harness, &target, "20")
}

fn assert_multi_get_outputs_match_live_qmd_on_fixture_target<F>(
    fixture_dir: &str,
    line_limit: &str,
    build_target: F,
) -> Result<(), String>
where
    F: FnOnce(&HarnessWorkspace) -> String,
{
    let harness = HarnessWorkspace::setup_with_fixture_dir(fixture_dir)?;
    prepare_qmd_collection(&harness)?;

    let target = build_target(&harness);

    assert_multi_get_outputs_match_live_qmd(&harness, &target, line_limit)
}

fn assert_multi_get_outputs_match_live_qmd(
    harness: &HarnessWorkspace,
    target: &str,
    line_limit: &str,
) -> Result<(), String> {
    assert_multi_get_markdown_matches_live_qmd(harness, target, line_limit)?;

    let smart_query_json = run_smart_query(
        harness.path(),
        &["multi-get", "--json", target, "-l", line_limit],
    )?;
    let qmd_json = run_qmd_harness(harness, &["multi-get", target, "--json", "-l", line_limit])?;
    let smart_query_json: Value =
        serde_json::from_str(&smart_query_json).map_err(|error| error.to_string())?;
    let qmd_json: Value = serde_json::from_str(&qmd_json).map_err(|error| error.to_string())?;
    assert_eq!(smart_query_json, qmd_json);

    let smart_query_csv = run_smart_query(
        harness.path(),
        &["multi-get", "--csv", target, "-l", line_limit],
    )?;
    let qmd_csv = run_qmd_harness(harness, &["multi-get", target, "--csv", "-l", line_limit])?;
    assert_eq!(smart_query_csv, qmd_csv);

    let smart_query_xml = run_smart_query(
        harness.path(),
        &["multi-get", "--xml", target, "-l", line_limit],
    )?;
    let qmd_xml = run_qmd_harness(harness, &["multi-get", target, "--xml", "-l", line_limit])?;
    assert_eq!(smart_query_xml, qmd_xml);

    let smart_query_files = run_smart_query(
        harness.path(),
        &["multi-get", "--files", target, "-l", line_limit],
    )?;
    let qmd_files = run_qmd_harness(harness, &["multi-get", target, "--files", "-l", line_limit])?;
    assert_eq!(
        normalize_output_lines(&smart_query_files),
        normalize_output_lines(&qmd_files)
    );

    Ok(())
}

fn assert_multi_get_markdown_matches_live_qmd(
    harness: &HarnessWorkspace,
    target: &str,
    line_limit: &str,
) -> Result<(), String> {
    let smart_query_markdown = run_smart_query_raw(
        harness.path(),
        &["multi-get", "--md", target, "-l", line_limit],
    )?;
    let qmd_markdown =
        run_qmd_raw_harness(harness, &["multi-get", target, "--md", "-l", line_limit])?;

    assert_eq!(smart_query_markdown, qmd_markdown);
    assert_eq!(
        parse_markdown_sections(&smart_query_markdown),
        parse_markdown_sections(&qmd_markdown)
    );

    Ok(())
}

fn assert_multi_get_raw_markdown_matches_live_qmd(
    harness: &HarnessWorkspace,
    target: &str,
    line_limit: &str,
) -> Result<(), String> {
    let smart_query_markdown = run_smart_query_raw(
        harness.path(),
        &["multi-get", "--md", target, "-l", line_limit],
    )?;
    let qmd_markdown =
        run_qmd_raw_harness(harness, &["multi-get", target, "--md", "-l", line_limit])?;

    assert_eq!(smart_query_markdown, qmd_markdown);

    Ok(())
}

fn assert_multi_get_failure_exit_code_matches_live_qmd(
    harness: &HarnessWorkspace,
    target: &str,
    line_limit: &str,
) -> Result<(), String> {
    let smart_query = run_smart_query_capture(
        harness.path(),
        &["multi-get", "--md", target, "-l", line_limit],
    )?;
    let qmd = run_qmd_capture_harness(harness, &["multi-get", target, "--md", "-l", line_limit])?;

    assert!(
        !smart_query.success,
        "smart-query unexpectedly succeeded for {target}"
    );
    assert!(!qmd.success, "qmd unexpectedly succeeded for {target}");
    assert_eq!(smart_query.exit_code, qmd.exit_code);
    assert_eq!(smart_query.stdout, qmd.stdout);
    assert_eq!(smart_query.stderr, qmd.stderr);

    Ok(())
}

fn assert_multi_get_bare_collection_relative_missing_file_behavior_matches_live_qmd(
    harness: &HarnessWorkspace,
    target: &str,
    line_limit: &str,
) -> Result<(), String> {
    let smart_query = run_smart_query_capture(
        harness.path(),
        &["multi-get", "--md", target, "-l", line_limit],
    )?;
    let qmd = run_qmd_capture_harness(harness, &["multi-get", target, "--md", "-l", line_limit])?;

    assert_eq!(smart_query.success, qmd.success);
    assert_eq!(smart_query.stderr, qmd.stderr);
    assert_eq!(
        normalize_markdown_section_headings_to_relative_paths(parse_markdown_sections(
            &smart_query.stdout,
        )),
        normalize_markdown_section_headings_to_relative_paths(parse_markdown_sections(&qmd.stdout)),
    );

    Ok(())
}

fn run_smart_query(cwd: &Path, args: &[&str]) -> Result<String, String> {
    let output = run_smart_query_capture(cwd, args)?;

    if !output.success {
        return Err(format!(
            "smart-query command failed: {}\nstdout:\n{}\nstderr:\n{}",
            args.join(" "),
            output.stdout,
            output.stderr
        ));
    }

    Ok(output.stdout)
}

fn run_smart_query_raw(cwd: &Path, args: &[&str]) -> Result<String, String> {
    let output = Command::new(env!("CARGO_BIN_EXE_smart-query"))
        .current_dir(cwd)
        .args(args)
        .output()
        .map_err(|error| error.to_string())?;

    if !output.status.success() {
        return Err(format!(
            "smart-query command failed: {}\nstdout:\n{}\nstderr:\n{}",
            args.join(" "),
            String::from_utf8_lossy(&output.stdout),
            String::from_utf8_lossy(&output.stderr)
        ));
    }

    Ok(String::from_utf8_lossy(&output.stdout).into_owned())
}

fn run_smart_query_capture(cwd: &Path, args: &[&str]) -> Result<CommandCapture, String> {
    let output = Command::new(env!("CARGO_BIN_EXE_smart-query"))
        .current_dir(cwd)
        .args(args)
        .output()
        .map_err(|error| error.to_string())?;

    let raw_stdout = String::from_utf8_lossy(&output.stdout).into_owned();
    let raw_stderr = String::from_utf8_lossy(&output.stderr).into_owned();

    let command_argv = std::iter::once(env!("CARGO_BIN_EXE_smart-query").to_owned())
        .chain(args.iter().map(|arg| (*arg).to_owned()))
        .collect::<Vec<_>>();

    Ok(CommandCapture {
        success: output.status.success(),
        exit_code: output.status.code().unwrap_or_default(),
        stdout: raw_stdout.trim().to_owned(),
        stderr: raw_stderr.trim().to_owned(),
        raw_stdout,
        raw_stderr,
        command_argv_raw: command_argv.clone(),
        command_argv_effective: command_argv.clone(),
        command_argv,
        command_binary: capture_command_binary_summary(env!("CARGO_BIN_EXE_smart-query")),
        invocation_cwd: cwd.display().to_string(),
        runtime_env: summarize_output_capture_runtime_env_for_child(
            [
                ("STDIN_CONTEXT", "null"),
                ("STDOUT_CONTEXT", "pipe"),
                ("STDERR_CONTEXT", "pipe"),
            ],
            cwd,
            &[],
        ),
        qmd_env: None,
    })
}

fn run_qmd(cwd: &Path, args: &[&str]) -> Result<String, String> {
    let output = run_qmd_capture(cwd, args)?;

    if !output.success {
        return Err(format!(
            "qmd command failed: {}\nstdout:\n{}\nstderr:\n{}",
            args.join(" "),
            output.stdout,
            output.stderr
        ));
    }

    Ok(output.stdout)
}

fn run_qmd_harness(harness: &HarnessWorkspace, args: &[&str]) -> Result<String, String> {
    let output = run_qmd_capture_harness(harness, args)?;

    if !output.success {
        return Err(format!(
            "qmd command failed: {}\nstdout:\n{}\nstderr:\n{}",
            args.join(" "),
            output.stdout,
            output.stderr
        ));
    }

    Ok(output.stdout)
}

fn run_qmd_capture(cwd: &Path, args: &[&str]) -> Result<CommandCapture, String> {
    let mut command = Command::new("qmd");
    let output = configure_qmd_invocation_context(&mut command, cwd)
        .args(args)
        .output()
        .map_err(|error| error.to_string())?;

    let raw_stdout = String::from_utf8_lossy(&output.stdout).into_owned();
    let raw_stderr = String::from_utf8_lossy(&output.stderr).into_owned();

    let command_argv = std::iter::once("qmd".to_owned())
        .chain(args.iter().map(|arg| (*arg).to_owned()))
        .collect::<Vec<_>>();

    Ok(CommandCapture {
        success: output.status.success(),
        exit_code: output.status.code().unwrap_or_default(),
        stdout: raw_stdout.trim().to_owned(),
        stderr: raw_stderr.trim().to_owned(),
        raw_stdout,
        raw_stderr,
        command_argv_raw: command_argv.clone(),
        command_argv_effective: command_argv.clone(),
        command_argv,
        command_binary: capture_command_binary_summary("qmd"),
        invocation_cwd: cwd.display().to_string(),
        runtime_env: summarize_output_capture_runtime_env_for_child(
            [
                ("STDIN_CONTEXT", "null"),
                ("STDOUT_CONTEXT", "pipe"),
                ("STDERR_CONTEXT", "pipe"),
            ],
            cwd,
            &[("PWD", cwd.as_os_str().to_os_string())],
        ),
        qmd_env: None,
    })
}

fn run_smart_query_capture_owned(cwd: &Path, args: &[String]) -> Result<CommandCapture, String> {
    let refs = args.iter().map(String::as_str).collect::<Vec<_>>();
    run_smart_query_capture(cwd, &refs)
}

fn run_qmd_raw_harness(harness: &HarnessWorkspace, args: &[&str]) -> Result<String, String> {
    let mut command = Command::new("qmd");
    let output = harness
        .configure_qmd_command(command.current_dir(harness.path()))
        .args(args)
        .output()
        .map_err(|error| error.to_string())?;

    if !output.status.success() {
        return Err(format!(
            "qmd command failed: {}\nstdout:\n{}\nstderr:\n{}",
            args.join(" "),
            String::from_utf8_lossy(&output.stdout),
            String::from_utf8_lossy(&output.stderr)
        ));
    }

    Ok(String::from_utf8_lossy(&output.stdout).into_owned())
}

fn run_qmd_capture_harness_owned(
    harness: &HarnessWorkspace,
    args: &[String],
) -> Result<CommandCapture, String> {
    let refs = args.iter().map(String::as_str).collect::<Vec<_>>();
    run_qmd_capture_harness(harness, &refs)
}

fn assert_search_hits_match_with_capture_context_and_extra(
    label: &str,
    smart_query: &CommandCapture,
    qmd: &CommandCapture,
    extra_context: Option<&str>,
) -> Result<(), String> {
    let debug_context =
        render_capture_debug_context_with_extra(label, smart_query, qmd, extra_context);

    assert!(
        smart_query.success,
        "smart-query command failed for {label}\n{}",
        debug_context
    );
    assert!(
        qmd.success,
        "qmd command failed for {label}\n{}",
        debug_context
    );

    let smart_hits = parse_smart_query_search_hits_in_order(&smart_query.stdout)?;
    let qmd_hits = parse_qmd_search_hits_in_order(&qmd.stdout)?;

    assert_eq!(
        smart_hits, qmd_hits,
        "raw harness context for {label}\n{}",
        debug_context
    );

    Ok(())
}

fn assert_search_scores_match_with_capture_context_and_extra(
    label: &str,
    smart_query: &CommandCapture,
    qmd: &CommandCapture,
    extra_context: Option<&str>,
) -> Result<(), String> {
    let debug_context =
        render_capture_debug_context_with_extra(label, smart_query, qmd, extra_context);

    assert!(
        smart_query.success,
        "smart-query command failed for {label}\n{}",
        debug_context
    );
    assert!(
        qmd.success,
        "qmd command failed for {label}\n{}",
        debug_context
    );

    let smart_scores = parse_smart_query_search_scores(&smart_query.stdout)?;
    let qmd_scores = parse_qmd_search_scores(&qmd.stdout)?;

    assert_eq!(
        smart_scores, qmd_scores,
        "raw harness context for {label}\n{}",
        debug_context
    );

    Ok(())
}

fn render_capture_debug_context_with_extra(
    label: &str,
    smart_query: &CommandCapture,
    qmd: &CommandCapture,
    extra_context: Option<&str>,
) -> String {
    let base = render_capture_debug_context(label, smart_query, qmd);
    match extra_context {
        Some(extra) if !extra.trim().is_empty() => format!("{base}\n\n{extra}"),
        _ => base,
    }
}

fn render_capture_debug_context(
    label: &str,
    smart_query: &CommandCapture,
    qmd: &CommandCapture,
) -> String {
    let qmd_structured_query_count = parse_qmd_structured_query_count(&qmd.raw_stderr)
        .or_else(|| parse_qmd_structured_query_count(&qmd.raw_stdout))
        .or_else(|| parse_qmd_structured_query_count(&qmd.stderr))
        .or_else(|| parse_qmd_structured_query_count(&qmd.stdout));
    let qmd_expansion_prelude = parse_qmd_expansion_prelude(&qmd.raw_stderr);

    format!(
        "label: {label}\nsmart-query: success={} exit_code={}\nsmart-query trimmed stdout:\n{}\n\nsmart-query trimmed stderr:\n{}\n\nsmart-query raw stdout:\n{}\n\nsmart-query raw stderr:\n{}\n\nqmd: success={} exit_code={} structured_query_count={:?} expansion_prelude={:?}\nqmd trimmed stdout:\n{}\n\nqmd trimmed stderr:\n{}\n\nqmd raw stdout:\n{}\n\nqmd raw stderr:\n{}",
        smart_query.success,
        smart_query.exit_code,
        smart_query.stdout,
        smart_query.stderr,
        smart_query.raw_stdout,
        smart_query.raw_stderr,
        qmd.success,
        qmd.exit_code,
        qmd_structured_query_count,
        qmd_expansion_prelude,
        qmd.stdout,
        qmd.stderr,
        qmd.raw_stdout,
        qmd.raw_stderr,
    )
}

fn summarize_harness_workspace(harness: &HarnessWorkspace) -> Value {
    json!({
        "workspace_root": harness.path().display().to_string(),
        "workspace_root_normalized": normalize_harness_path_text(harness.path(), harness),
        "collection_name": harness.collection_name.clone(),
        "collection_uri_prefix": format!("qmd://{}", harness.collection_name),
        "qmd_env": {
            "home": harness.qmd_env_root.display().to_string(),
            "home_normalized": normalize_harness_path_text(&harness.qmd_env_root, harness),
            "pwd": harness.path().display().to_string(),
            "xdg_config_home": harness.qmd_env_root.join(".config").display().to_string(),
            "xdg_cache_home": harness.qmd_cache_home().display().to_string(),
            "xdg_data_home": harness.qmd_env_root.join(".local/share").display().to_string(),
            "xdg_state_home": harness.qmd_env_root.join(".local/state").display().to_string(),
            "shared_models_source": shared_qmd_models_dir().map(|path| path.display().to_string()),
        },
    })
}

fn summarize_qmd_harness_env(harness: &HarnessWorkspace) -> Value {
    json!({
        "home": harness.qmd_env_root.display().to_string(),
        "pwd": harness.path().display().to_string(),
        "xdg_config_home": harness.qmd_env_root.join(".config").display().to_string(),
        "xdg_cache_home": harness.qmd_cache_home().display().to_string(),
        "xdg_data_home": harness.qmd_env_root.join(".local/share").display().to_string(),
        "xdg_state_home": harness.qmd_env_root.join(".local/state").display().to_string(),
        "shared_models_source": shared_qmd_models_dir().map(|path| path.display().to_string()),
        "shared_models_env": shared_qmd_models_dir().map(|path| path.display().to_string()),
    })
}

fn capture_command_binary_summary(program: &str) -> Option<Value> {
    let requested_path = PathBuf::from(program);
    let resolved_path = resolve_command_path(program)?;
    let metadata = fs::metadata(&resolved_path).ok()?;
    let raw_bytes = fs::read(&resolved_path).ok()?;
    let canonical_path = resolved_path.canonicalize().ok();
    let launcher_targets = summarize_launcher_target_summaries(&raw_bytes);
    let launcher_target_paths = launcher_targets
        .iter()
        .filter_map(|entry| entry.get("path").and_then(Value::as_str))
        .map(PathBuf::from)
        .collect::<Vec<_>>();
    let package_roots = summarize_command_package_roots(
        std::iter::once(resolved_path.as_path())
            .chain(launcher_target_paths.iter().map(PathBuf::as_path)),
    );
    let qmd_expand_contract = summarize_qmd_expand_contract(
        std::iter::once(resolved_path.as_path())
            .chain(launcher_target_paths.iter().map(PathBuf::as_path)),
    );

    let mut summary = json!({
        "program": program,
        "requested_path": requested_path.display().to_string(),
        "resolved_path": resolved_path.display().to_string(),
        "canonical_path": canonical_path.map(|path| path.display().to_string()),
        "size_bytes": metadata.len(),
        "sha256": sha256_hex(&raw_bytes),
    });

    if let Some(object) = summary.as_object_mut() {
        if !launcher_targets.is_empty() {
            object.insert(
                "launcher_targets".to_owned(),
                Value::Array(launcher_targets),
            );
        }
        if !package_roots.is_empty() {
            object.insert("package_roots".to_owned(), Value::Array(package_roots));
        }
        if let Some(qmd_expand_contract) = qmd_expand_contract {
            object.insert("qmd_expand_contract".to_owned(), qmd_expand_contract);
        }
    }

    Some(summary)
}

fn summarize_qmd_expand_contract<'a>(paths: impl Iterator<Item = &'a Path>) -> Option<Value> {
    let mut seen_roots = BTreeSet::new();

    for path in paths {
        let Some(root) = nearest_package_root(path) else {
            continue;
        };
        let root_key = root.display().to_string();
        if !seen_roots.insert(root_key) {
            continue;
        }

        let package_json_bytes = match fs::read(root.join("package.json")) {
            Ok(bytes) => bytes,
            Err(_) => continue,
        };
        let package_name = serde_json::from_slice::<Value>(&package_json_bytes)
            .ok()
            .and_then(|value| value.get("name").and_then(Value::as_str).map(str::to_owned));
        if package_name.as_deref() != Some("@tobilu/qmd") {
            continue;
        }

        let llm_js_path = root.join("dist/llm.js");
        let llm_js_bytes = match fs::read(&llm_js_path) {
            Ok(bytes) => bytes,
            Err(_) => continue,
        };
        let llm_js_text = String::from_utf8_lossy(&llm_js_bytes);
        let Some(mut summary) = summarize_qmd_expand_contract_from_text(&llm_js_text) else {
            continue;
        };

        if let Some(object) = summary.as_object_mut() {
            object.insert("path".to_owned(), json!(llm_js_path.display().to_string()));
            object.insert("sha256".to_owned(), json!(sha256_hex(&llm_js_bytes)));
        }

        return Some(summary);
    }

    None
}

fn summarize_qmd_expand_contract_from_text(source: &str) -> Option<Value> {
    let mut summary = serde_json::Map::new();

    if let Some(default_context_size) =
        extract_js_u64_literal(source, "const DEFAULT_EXPAND_CONTEXT_SIZE =")
    {
        summary.insert(
            "default_expand_context_size".to_owned(),
            json!(default_context_size),
        );
    }

    if source.contains("process.env.QMD_EXPAND_CONTEXT_SIZE") {
        summary.insert(
            "expand_context_size_env".to_owned(),
            json!("QMD_EXPAND_CONTEXT_SIZE"),
        );
    }

    if source.contains("_ciMode = !!process.env.CI") {
        summary.insert("ci_env_guard".to_owned(), json!("CI"));
    }

    if let Some(prompt_section) = extract_between(
        source,
        "const prompt = intent",
        "// Create a bounded context for expansion to prevent large default VRAM allocations.",
    ) {
        let mut prompt_templates = serde_json::Map::new();
        if let Some(with_intent) = extract_backtick_literal_after(prompt_section, "? `") {
            prompt_templates.insert("with_intent".to_owned(), json!(with_intent));
        }
        if let Some(without_intent) = extract_backtick_literal_after(prompt_section, ": `") {
            prompt_templates.insert("without_intent".to_owned(), json!(without_intent));
        }
        if !prompt_templates.is_empty() {
            summary.insert(
                "prompt_templates".to_owned(),
                Value::Object(prompt_templates),
            );
        }
    }

    if let Some(prompt_options_section) = extract_between(
        source,
        "const result = await session.prompt(prompt, {",
        "});",
    ) {
        let mut sampling = serde_json::Map::new();
        if let Some(value) = extract_js_u64_literal(prompt_options_section, "maxTokens:") {
            sampling.insert("max_tokens".to_owned(), json!(value));
        }
        if let Some(value) = extract_js_f64_literal(prompt_options_section, "temperature:") {
            sampling.insert("temperature".to_owned(), json!(value));
        }
        if let Some(value) = extract_js_u64_literal(prompt_options_section, "topK:") {
            sampling.insert("top_k".to_owned(), json!(value));
        }
        if let Some(value) = extract_js_f64_literal(prompt_options_section, "topP:") {
            sampling.insert("top_p".to_owned(), json!(value));
        }
        if let Some(value) = extract_js_u64_literal(prompt_options_section, "lastTokens:") {
            sampling.insert("repeat_penalty_last_tokens".to_owned(), json!(value));
        }
        if let Some(value) = extract_js_f64_literal(prompt_options_section, "presencePenalty:") {
            sampling.insert("presence_penalty".to_owned(), json!(value));
        }
        sampling.insert(
            "explicit_seed".to_owned(),
            json!(prompt_options_section.contains("seed:")),
        );

        if !sampling.is_empty() {
            summary.insert("sampling".to_owned(), Value::Object(sampling));
        }
    }

    if summary.is_empty() {
        None
    } else {
        Some(Value::Object(summary))
    }
}

fn extract_between<'a>(source: &'a str, start: &str, end: &str) -> Option<&'a str> {
    let start_offset = source.find(start)? + start.len();
    let rest = &source[start_offset..];
    let end_offset = rest.find(end)?;
    Some(&rest[..end_offset])
}

fn extract_backtick_literal_after(source: &str, marker: &str) -> Option<String> {
    let start_offset = source.find(marker)? + marker.len();
    let rest = &source[start_offset..];
    let end_offset = rest.find('`')?;
    Some(rest[..end_offset].to_owned())
}

fn extract_js_numeric_token<'a>(source: &'a str, marker: &str) -> Option<&'a str> {
    let start_offset = source.find(marker)? + marker.len();
    let rest = source[start_offset..].trim_start();
    let end_offset = rest
        .find(|character: char| !character.is_ascii_digit() && character != '.')
        .unwrap_or(rest.len());
    if end_offset == 0 {
        None
    } else {
        Some(&rest[..end_offset])
    }
}

fn extract_js_u64_literal(source: &str, marker: &str) -> Option<u64> {
    extract_js_numeric_token(source, marker)?.parse().ok()
}

fn extract_js_f64_literal(source: &str, marker: &str) -> Option<f64> {
    extract_js_numeric_token(source, marker)?.parse().ok()
}

fn summarize_command_package_roots<'a>(paths: impl Iterator<Item = &'a Path>) -> Vec<Value> {
    let mut seen_roots = BTreeSet::new();
    let mut summaries = Vec::new();
    for path in paths {
        let Some(root) = nearest_package_root(path) else {
            continue;
        };
        let root_key = root.display().to_string();
        if !seen_roots.insert(root_key) {
            continue;
        }
        let Some(summary) = summarize_command_package_root(&root) else {
            continue;
        };
        summaries.push(summary);
    }
    summaries
}

fn nearest_package_root(path: &Path) -> Option<PathBuf> {
    let mut current = if path.is_dir() {
        path.to_path_buf()
    } else {
        path.parent()?.to_path_buf()
    };

    loop {
        if current.join("package.json").is_file() {
            return current.canonicalize().ok().or(Some(current));
        }
        let Some(parent) = current.parent() else {
            return None;
        };
        current = parent.to_path_buf();
    }
}

fn summarize_command_package_root(root: &Path) -> Option<Value> {
    const PACKAGE_MANIFEST_ENTRY_LIMIT: usize = 256;

    let package_json_path = root.join("package.json");
    let package_json_bytes = fs::read(&package_json_path).ok()?;
    let package_metadata = serde_json::from_slice::<Value>(&package_json_bytes).ok();
    let package_name = package_metadata
        .as_ref()
        .and_then(|value| value.get("name"))
        .and_then(Value::as_str);
    let package_version = package_metadata
        .as_ref()
        .and_then(|value| value.get("version"))
        .and_then(Value::as_str);

    let mut manifest = Vec::new();
    let mut truncated = false;
    collect_command_package_manifest_entries(
        root,
        root,
        &mut manifest,
        &mut truncated,
        PACKAGE_MANIFEST_ENTRY_LIMIT,
    )
    .ok()?;

    let dependency_packages =
        summarize_command_package_dependencies(root, package_metadata.as_ref());

    let mut summary = json!({
        "root_path": root.display().to_string(),
        "canonical_root_path": root.canonicalize().ok().map(|value| value.display().to_string()),
        "package_name": package_name,
        "package_version": package_version,
        "package_json_sha256": sha256_hex(&package_json_bytes),
        "manifest_entry_count": manifest.len(),
        "manifest_truncated": truncated,
        "manifest_signature": sha256_json_array(&manifest),
        "manifest": manifest,
    });

    if let Some(object) = summary.as_object_mut() {
        if !dependency_packages.is_empty() {
            object.insert(
                "dependency_packages".to_owned(),
                Value::Array(dependency_packages),
            );
        }
    }

    Some(summary)
}

fn summarize_command_package_dependencies(
    root: &Path,
    package_metadata: Option<&Value>,
) -> Vec<Value> {
    const DEPENDENCY_MANIFEST_ENTRY_LIMIT: usize = 128;
    const DEPENDENCY_MANIFEST_PREVIEW_LIMIT: usize = 16;

    let mut declared_dependencies = BTreeMap::new();
    let Some(package_metadata) = package_metadata.and_then(Value::as_object) else {
        return Vec::new();
    };

    for (group_key, group_label) in [
        ("dependencies", "dependencies"),
        ("optionalDependencies", "optionalDependencies"),
    ] {
        let Some(group) = package_metadata.get(group_key).and_then(Value::as_object) else {
            continue;
        };

        for (dependency_name, requested_version) in group {
            let Some(requested_version) = requested_version.as_str() else {
                continue;
            };
            declared_dependencies.insert(
                dependency_name.to_owned(),
                (group_label.to_owned(), requested_version.to_owned()),
            );
        }
    }

    let mut summaries = Vec::new();
    for (dependency_name, (dependency_group, requested_version)) in declared_dependencies {
        let Some(dependency_root) = resolve_command_package_dependency_root(root, &dependency_name)
        else {
            summaries.push(json!({
                "dependency_name": dependency_name,
                "dependency_group": dependency_group,
                "requested_version": requested_version,
                "resolved": false,
            }));
            continue;
        };

        let package_json_path = dependency_root.join("package.json");
        let package_json_bytes = match fs::read(&package_json_path) {
            Ok(bytes) => bytes,
            Err(_) => {
                summaries.push(json!({
                    "dependency_name": dependency_name,
                    "dependency_group": dependency_group,
                    "requested_version": requested_version,
                    "resolved": false,
                }));
                continue;
            }
        };
        let dependency_metadata = serde_json::from_slice::<Value>(&package_json_bytes).ok();
        let package_name = dependency_metadata
            .as_ref()
            .and_then(|value| value.get("name"))
            .and_then(Value::as_str);
        let package_version = dependency_metadata
            .as_ref()
            .and_then(|value| value.get("version"))
            .and_then(Value::as_str);

        let mut manifest = Vec::new();
        let mut truncated = false;
        if collect_command_package_manifest_entries(
            &dependency_root,
            &dependency_root,
            &mut manifest,
            &mut truncated,
            DEPENDENCY_MANIFEST_ENTRY_LIMIT,
        )
        .is_err()
        {
            summaries.push(json!({
                "dependency_name": dependency_name,
                "dependency_group": dependency_group,
                "requested_version": requested_version,
                "resolved": false,
            }));
            continue;
        }

        let manifest_preview_paths = manifest
            .iter()
            .filter_map(|entry| entry.get("path").and_then(Value::as_str))
            .take(DEPENDENCY_MANIFEST_PREVIEW_LIMIT)
            .map(|value| Value::String(value.to_owned()))
            .collect::<Vec<_>>();

        summaries.push(json!({
            "dependency_name": dependency_name,
            "dependency_group": dependency_group,
            "requested_version": requested_version,
            "resolved": true,
            "root_path": dependency_root.display().to_string(),
            "canonical_root_path": dependency_root.canonicalize().ok().map(|value| value.display().to_string()),
            "package_name": package_name,
            "package_version": package_version,
            "package_json_sha256": sha256_hex(&package_json_bytes),
            "manifest_entry_count": manifest.len(),
            "manifest_truncated": truncated,
            "manifest_signature": sha256_json_array(&manifest),
            "manifest_preview_paths": manifest_preview_paths,
        }));
    }

    summaries
}

fn resolve_command_package_dependency_root(root: &Path, dependency_name: &str) -> Option<PathBuf> {
    let dependency_path = dependency_name
        .split('/')
        .fold(PathBuf::new(), |mut path, segment| {
            path.push(segment);
            path
        });

    for current in root.ancestors() {
        let mut candidates = vec![current.join("node_modules").join(&dependency_path)];
        if current.file_name().and_then(|value| value.to_str()) == Some("node_modules") {
            candidates.push(current.join(&dependency_path));
        }

        for candidate in candidates {
            if candidate.join("package.json").is_file() {
                return candidate.canonicalize().ok().or(Some(candidate));
            }
        }
    }

    None
}

fn collect_command_package_manifest_entries(
    root: &Path,
    current: &Path,
    entries: &mut Vec<Value>,
    truncated: &mut bool,
    limit: usize,
) -> Result<(), String> {
    if *truncated || entries.len() >= limit {
        *truncated = true;
        return Ok(());
    }

    let mut children = fs::read_dir(current)
        .map_err(|error| error.to_string())?
        .collect::<Result<Vec<_>, _>>()
        .map_err(|error| error.to_string())?;
    children.sort_by_key(|entry| entry.file_name());

    for child in children {
        if *truncated || entries.len() >= limit {
            *truncated = true;
            break;
        }

        let path = child.path();
        let metadata = fs::symlink_metadata(&path).map_err(|error| error.to_string())?;
        let relative = path
            .strip_prefix(root)
            .map_err(|error| error.to_string())?
            .to_string_lossy()
            .replace('\\', "/");

        if metadata.file_type().is_symlink() {
            entries.push(json!({
                "path": relative,
                "kind": "symlink",
                "target": fs::read_link(&path)
                    .map_err(|error| error.to_string())?
                    .display()
                    .to_string(),
            }));
            continue;
        }

        if metadata.file_type().is_dir() {
            entries.push(json!({
                "path": relative,
                "kind": "dir",
            }));
            collect_command_package_manifest_entries(root, &path, entries, truncated, limit)?;
            continue;
        }

        let mut entry = json!({
            "path": relative,
            "kind": "file",
            "size_bytes": metadata.len(),
        });
        if should_hash_models_manifest_file(&path, metadata.len()) {
            let raw_bytes = fs::read(&path).map_err(|error| error.to_string())?;
            entry["sha256"] = json!(sha256_hex(&raw_bytes));
        }
        entries.push(entry);
    }

    Ok(())
}

fn summarize_launcher_target_summaries(raw_bytes: &[u8]) -> Vec<Value> {
    let Ok(text) = std::str::from_utf8(raw_bytes) else {
        return Vec::new();
    };

    let mut candidates = Vec::new();
    if let Some(first_line) = text.lines().next() {
        if let Some(shebang) = first_line.strip_prefix("#!") {
            if let Some(interpreter) = shebang.split_whitespace().next() {
                candidates.push(("shebang".to_owned(), interpreter.to_owned()));
            }
        }
    }

    for (line_index, line) in text.lines().take(8).enumerate() {
        let trimmed = line.trim_start();
        let Some(rest) = trimmed.strip_prefix("exec ") else {
            continue;
        };
        for (token_index, token) in rest.split_whitespace().enumerate() {
            candidates.push((
                format!("exec:{}:{}", line_index + 1, token_index),
                token.to_owned(),
            ));
        }
    }

    let mut seen_paths = BTreeSet::new();
    let mut summaries = Vec::new();
    for (source, token) in candidates {
        let Some(path) = launcher_token_path(&token) else {
            continue;
        };
        if !seen_paths.insert(path.clone()) {
            continue;
        }
        let Some(mut summary) = capture_launcher_target_summary(&path) else {
            continue;
        };
        if let Some(object) = summary.as_object_mut() {
            object.insert("source".to_owned(), json!(source));
        }
        summaries.push(summary);
    }

    summaries
}

fn launcher_token_path(token: &str) -> Option<PathBuf> {
    let trimmed = token.trim_matches(|character| matches!(character, '"' | '\''));
    if !trimmed.starts_with('/') {
        return None;
    }

    let path = PathBuf::from(trimmed);
    path.is_file().then_some(path)
}

fn capture_launcher_target_summary(path: &Path) -> Option<Value> {
    let metadata = fs::metadata(path).ok()?;
    let canonical_path = path.canonicalize().ok();
    let mut summary = json!({
        "path": path.display().to_string(),
        "canonical_path": canonical_path.map(|value| value.display().to_string()),
        "size_bytes": metadata.len(),
    });

    if should_hash_launcher_target(path, metadata.len()) {
        let raw_bytes = fs::read(path).ok()?;
        if let Some(object) = summary.as_object_mut() {
            object.insert("sha256".to_owned(), json!(sha256_hex(&raw_bytes)));
        }
    }

    Some(summary)
}

fn should_hash_launcher_target(path: &Path, size_bytes: u64) -> bool {
    if size_bytes <= 1_048_576 {
        return true;
    }

    matches!(
        path.extension().and_then(|extension| extension.to_str()),
        Some("js" | "mjs" | "cjs" | "py" | "sh" | "bash" | "zsh" | "ts" | "mts" | "cts")
    )
}

fn resolve_command_path(program: &str) -> Option<PathBuf> {
    let candidate = PathBuf::from(program);
    if candidate.is_absolute() || candidate.components().count() > 1 {
        return candidate.exists().then_some(candidate);
    }

    let path = env::var_os("PATH")?;
    env::split_paths(&path)
        .map(|prefix| prefix.join(program))
        .find(|candidate| candidate.is_file())
}

const OUTPUT_CAPTURE_RUNTIME_ENV_KEYS: &[&str] = &[
    "PATH",
    "PWD",
    "HOME",
    "XDG_CONFIG_HOME",
    "XDG_DATA_HOME",
    "XDG_STATE_HOME",
    "XDG_CACHE_HOME",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "LC_COLLATE",
    "LC_MESSAGES",
    "TZ",
    "TMPDIR",
    "TEMP",
    "TMP",
    "TERM",
    "COLORTERM",
    "CLICOLOR",
    "CLICOLOR_FORCE",
    "NO_COLOR",
    "SHELL",
    "INIT_CWD",
    "CI",
    "INDEX_PATH",
    "WSL_DISTRO_NAME",
    "WSL_INTEROP",
    "npm_config_user_agent",
    "QMD_CONFIG_DIR",
    "QMD_EDITOR_URI",
    "QMD_EMBED_CONTEXT_SIZE",
    "QMD_EMBED_MODEL",
    "QMD_EXPAND_CONTEXT_SIZE",
    "QMD_GENERATE_MODEL",
    "QMD_LLAMA_GPU",
    "QMD_RERANK_CONTEXT_SIZE",
    "QMD_RERANK_MODEL",
];

fn summarize_output_capture_runtime_env_for_child<const N: usize>(
    stdio_context: [(&str, &str); N],
    child_cwd: &Path,
    env_overrides: &[(&str, OsString)],
) -> Option<Value> {
    summarize_runtime_env_with_stdio_context_from_lookup(stdio_context, |key| {
        env_overrides
            .iter()
            .rev()
            .find(|(override_key, _)| *override_key == key)
            .map(|(_, value)| value.clone())
            .or_else(|| {
                if key == "PWD" {
                    Some(child_cwd.as_os_str().to_os_string())
                } else {
                    env::var_os(key)
                }
            })
    })
}

fn summarize_output_capture_runtime_env() -> Option<Value> {
    let cwd = env::current_dir().ok()?;
    summarize_output_capture_runtime_env_for_child(
        [
            ("STDIN_CONTEXT", "null"),
            ("STDOUT_CONTEXT", "pipe"),
            ("STDERR_CONTEXT", "pipe"),
        ],
        &cwd,
        &[],
    )
}

fn summarize_runtime_env_with_stdio_context_from_lookup<const N: usize, F>(
    stdio_context: [(&str, &str); N],
    mut lookup: F,
) -> Option<Value>
where
    F: FnMut(&str) -> Option<OsString>,
{
    let mut env_summary = serde_json::Map::new();
    for key in OUTPUT_CAPTURE_RUNTIME_ENV_KEYS {
        if let Some(value) = lookup(key) {
            env_summary.insert(
                (*key).to_owned(),
                json!(PathBuf::from(value).display().to_string()),
            );
        }
    }

    for (key, value) in stdio_context {
        env_summary.insert(key.to_owned(), json!(value));
    }

    if env_summary.is_empty() {
        None
    } else {
        Some(Value::Object(env_summary))
    }
}

fn write_qmd_state_snapshot_artifact(
    artifact_dir: &Path,
    name: &str,
    snapshot: &QmdHarnessStateSnapshot,
) -> Result<(), String> {
    let snapshot_dir = artifact_dir.join(name);
    fs::create_dir_all(&snapshot_dir).map_err(|error| error.to_string())?;

    fs::write(
        snapshot_dir.join("summary.json"),
        serde_json::to_string_pretty(&snapshot.summary).map_err(|error| error.to_string())?,
    )
    .map_err(|error| error.to_string())?;

    if let Some(raw_config_text) = &snapshot.raw_config_text {
        fs::write(snapshot_dir.join("index.raw.yml"), raw_config_text)
            .map_err(|error| error.to_string())?;
    }

    if let Some(normalized_config_text) = &snapshot.normalized_config_text {
        fs::write(
            snapshot_dir.join("index.normalized.yml"),
            normalized_config_text,
        )
        .map_err(|error| error.to_string())?;
    }

    if let Some(parsed_config) = &snapshot.parsed_config {
        fs::write(
            snapshot_dir.join("index.parsed.json"),
            serde_json::to_string_pretty(parsed_config).map_err(|error| error.to_string())?,
        )
        .map_err(|error| error.to_string())?;
    }

    if let Some(normalized_parsed_config) = &snapshot.normalized_parsed_config {
        fs::write(
            snapshot_dir.join("index.parsed.normalized.json"),
            serde_json::to_string_pretty(normalized_parsed_config)
                .map_err(|error| error.to_string())?,
        )
        .map_err(|error| error.to_string())?;
    }

    if let Some(sqlite_bytes) = &snapshot.sqlite_bytes {
        fs::write(snapshot_dir.join("index.sqlite"), sqlite_bytes)
            .map_err(|error| error.to_string())?;
    }

    Ok(())
}

fn capture_qmd_harness_state_snapshot(
    harness: &HarnessWorkspace,
    phase: &str,
) -> Result<QmdHarnessStateSnapshot, String> {
    let config_path = harness.qmd_env_root.join(".config/qmd/index.yml");
    let sqlite_path = harness.qmd_cache_home().join("qmd/index.sqlite");
    let qmd_home_manifest = collect_qmd_home_manifest(&harness.qmd_env_root, harness)?;
    let workspace_manifest = collect_workspace_manifest(harness.path(), harness)?;
    let models_summary =
        summarize_models_path(&harness.qmd_cache_home().join("qmd/models"), harness)?;

    let raw_config_text = fs::read_to_string(&config_path).ok();
    let normalized_config_text = raw_config_text
        .as_ref()
        .map(|text| normalize_harness_text(text, harness));
    let raw_config_digest = raw_config_text
        .as_ref()
        .map(|text| sha256_hex(text.as_bytes()));
    let normalized_config_digest = normalized_config_text
        .as_ref()
        .map(|text| sha256_hex(text.as_bytes()));
    let parsed_config = raw_config_text
        .as_ref()
        .map(|text| load_simple_yaml_mapping(text));
    let parsed_config_digest = parsed_config
        .as_ref()
        .map(|value| sha256_hex(canonical_json_string(value).as_bytes()));
    let normalized_parsed_config = parsed_config
        .as_ref()
        .map(|value| normalize_harness_json_value(value, harness));
    let normalized_parsed_config_digest = normalized_parsed_config
        .as_ref()
        .map(|value| sha256_hex(canonical_json_string(value).as_bytes()));
    let sqlite_bytes = fs::read(&sqlite_path).ok();
    let sqlite_digest = sqlite_bytes.as_ref().map(|bytes| sha256_hex(bytes));
    let sqlite_size_bytes = sqlite_bytes.as_ref().map(Vec::len);
    let (sqlite_summary, store_config_hash) = capture_qmd_sqlite_summary(&sqlite_path, harness)?;
    let store_config_hash_match = match store_config_hash.as_deref() {
        Some(hash) if raw_config_digest.as_deref() == Some(hash) => {
            Some("raw-config-digest".to_owned())
        }
        Some(hash) if normalized_config_digest.as_deref() == Some(hash) => {
            Some("normalized-config-digest".to_owned())
        }
        Some(hash) if parsed_config_digest.as_deref() == Some(hash) => {
            Some("parsed-config-digest".to_owned())
        }
        Some(hash) if normalized_parsed_config_digest.as_deref() == Some(hash) => {
            Some("normalized-parsed-config-digest".to_owned())
        }
        Some(_) => Some("other".to_owned()),
        None => None,
    };

    let summary = json!({
        "phase": phase,
        "workspace": summarize_harness_workspace(harness),
        "paths": {
            "config_path": config_path.display().to_string(),
            "config_path_normalized": normalize_harness_path_text(&config_path, harness),
            "sqlite_path": sqlite_path.display().to_string(),
            "sqlite_path_normalized": normalize_harness_path_text(&sqlite_path, harness),
        },
        "config": {
            "exists": raw_config_text.is_some(),
            "raw_digest": raw_config_digest,
            "normalized_digest": normalized_config_digest,
            "parsed_digest": parsed_config_digest,
            "normalized_parsed_digest": normalized_parsed_config_digest,
        },
        "sqlite": {
            "exists": sqlite_bytes.is_some(),
            "size_bytes": sqlite_size_bytes,
            "digest": sqlite_digest,
            "store_config_hash": store_config_hash,
            "store_config_hash_match": store_config_hash_match,
            "summary": sqlite_summary,
        },
        "models": models_summary,
        "qmd_home_manifest": qmd_home_manifest,
        "workspace_manifest": workspace_manifest,
    });

    Ok(QmdHarnessStateSnapshot {
        summary,
        raw_config_text,
        normalized_config_text,
        parsed_config,
        normalized_parsed_config,
        sqlite_bytes,
    })
}

fn clear_qmd_harness_llm_cache(harness: &HarnessWorkspace) -> Result<(), String> {
    let sqlite_path = harness.qmd_cache_home().join("qmd/index.sqlite");
    if !sqlite_path.exists() {
        return Ok(());
    }

    let connection = Connection::open_with_flags(
        &sqlite_path,
        OpenFlags::SQLITE_OPEN_READ_WRITE | OpenFlags::SQLITE_OPEN_URI,
    )
    .map_err(|error| format!("failed to open {}: {error}", sqlite_path.display()))?;
    connection
        .execute("DELETE FROM llm_cache", [])
        .map_err(|error| {
            format!(
                "failed to clear llm_cache in {}: {error}",
                sqlite_path.display()
            )
        })?;
    Ok(())
}

fn capture_qmd_sqlite_summary(
    sqlite_path: &Path,
    harness: &HarnessWorkspace,
) -> Result<(Value, Option<String>), String> {
    if !sqlite_path.exists() {
        return Ok((
            json!({
                "tables": [],
                "content": [],
                "content_vectors": [],
                "documents": [],
                "row_counts": {},
                "row_count_errors": {},
                "store_config": [],
                "store_collections": [],
                "llm_cache": [],
                "table_row_errors": {},
            }),
            None,
        ));
    }

    let connection =
        match Connection::open_with_flags(sqlite_path, OpenFlags::SQLITE_OPEN_READ_ONLY) {
            Ok(connection) => connection,
            Err(error) => {
                return Ok((
                    json!({
                        "open_error": error.to_string(),
                    }),
                    None,
                ));
            }
        };
    let table_names = {
        let mut statement = match connection
            .prepare("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")
        {
            Ok(statement) => statement,
            Err(error) => {
                return Ok((
                    json!({
                        "query_error": error.to_string(),
                    }),
                    None,
                ));
            }
        };
        let rows = match statement.query_map([], |row| row.get::<_, String>(0)) {
            Ok(rows) => rows,
            Err(error) => {
                return Ok((
                    json!({
                        "query_error": error.to_string(),
                    }),
                    None,
                ));
            }
        };
        let mut names = Vec::new();
        for row in rows {
            match row {
                Ok(name) => names.push(name),
                Err(error) => {
                    return Ok((
                        json!({
                            "query_error": error.to_string(),
                        }),
                        None,
                    ));
                }
            }
        }
        names
    };

    let mut row_counts = BTreeMap::new();
    let mut row_count_errors = BTreeMap::new();
    for table_name in &table_names {
        match count_sqlite_table_rows(&connection, table_name) {
            Ok(count) => {
                row_counts.insert(table_name.clone(), count);
            }
            Err(error) => {
                row_count_errors.insert(table_name.clone(), error);
            }
        }
    }

    let mut table_row_errors = BTreeMap::new();
    let store_config_rows = query_sqlite_table_rows_with_error_capture(
        &connection,
        "store_config",
        harness,
        &mut table_row_errors,
    );
    let store_collections_rows = query_sqlite_table_rows_with_error_capture(
        &connection,
        "store_collections",
        harness,
        &mut table_row_errors,
    );
    let (llm_cache_columns, llm_cache_rows) =
        match query_sqlite_table(&connection, "llm_cache", harness) {
            Ok((columns, rows)) => (columns, rows),
            Err(error) => {
                table_row_errors.insert("llm_cache".to_owned(), error);
                (Vec::new(), Vec::new())
            }
        };
    let mut llm_cache_row_digests = Vec::new();
    let mut llm_cache_result_digests = Vec::new();
    let mut llm_cache_result_summary_digests = Vec::new();
    let mut llm_cache_preserved_input_digests = Vec::new();
    let mut llm_cache_preserved_input_columns = BTreeSet::new();
    let mut llm_cache_summary_rows = Vec::new();
    for row in &llm_cache_rows {
        llm_cache_row_digests.push(sha256_hex(canonical_json_string(row).as_bytes()));
        let Some(object) = row.as_object() else {
            continue;
        };

        let summary_row = summarize_llm_cache_row(object);
        if let Some(digest) = summary_row
            .get("preserved_input_digest")
            .and_then(Value::as_str)
        {
            llm_cache_preserved_input_digests.push(digest.to_owned());
        }
        llm_cache_preserved_input_columns.extend(
            summary_row
                .get("preserved_input_columns")
                .and_then(Value::as_array)
                .into_iter()
                .flatten()
                .filter_map(Value::as_str)
                .map(str::to_owned),
        );
        if let Some(digest) = summary_row.get("result_digest").and_then(Value::as_str) {
            llm_cache_result_digests.push(digest.to_owned());
        }
        if let Some(digest) = summary_row
            .get("result_summary_digest")
            .and_then(Value::as_str)
        {
            llm_cache_result_summary_digests.push(digest.to_owned());
        }
        llm_cache_summary_rows.push(summary_row);
    }
    llm_cache_row_digests.sort();
    llm_cache_result_digests.sort();
    llm_cache_result_summary_digests.sort();
    llm_cache_preserved_input_digests.sort();
    let vectors_vec_info_rows = query_sqlite_table_rows_with_error_capture(
        &connection,
        "vectors_vec_info",
        harness,
        &mut table_row_errors,
    );
    let vectors_vec_chunks_rows = query_sqlite_table_rows_with_error_capture(
        &connection,
        "vectors_vec_chunks",
        harness,
        &mut table_row_errors,
    );
    let vectors_vec_rowids_rows = query_sqlite_table_rows_with_error_capture(
        &connection,
        "vectors_vec_rowids",
        harness,
        &mut table_row_errors,
    );
    let vectors_vec_vector_chunks_rows = query_sqlite_table_rows_with_error_capture(
        &connection,
        "vectors_vec_vector_chunks00",
        harness,
        &mut table_row_errors,
    );
    let vector_index_semantics = capture_vector_index_semantics(&connection)?;
    let content_rows = query_sqlite_table_rows_with_error_capture(
        &connection,
        "content",
        harness,
        &mut table_row_errors,
    );
    let content_vectors_rows = query_sqlite_table_rows_with_error_capture(
        &connection,
        "content_vectors",
        harness,
        &mut table_row_errors,
    );
    let documents_rows = query_sqlite_table_rows_with_error_capture(
        &connection,
        "documents",
        harness,
        &mut table_row_errors,
    );
    let store_config_hash = extract_store_config_hash(&store_config_rows);
    let llm_cache_preserved_input_columns = llm_cache_preserved_input_columns
        .into_iter()
        .collect::<Vec<_>>();
    let llm_cache_preserved_input_signature = sha256_json_array(
        &llm_cache_preserved_input_digests
            .iter()
            .cloned()
            .map(Value::String)
            .collect::<Vec<_>>(),
    );

    Ok((
        json!({
            "tables": table_names,
            "content": content_rows,
            "content_vectors": content_vectors_rows,
            "documents": documents_rows,
            "row_counts": row_counts,
            "row_count_errors": row_count_errors,
            "store_config": store_config_rows,
            "store_collections": store_collections_rows,
            "llm_cache": llm_cache_rows,
            "llm_cache_columns": llm_cache_columns,
            "llm_cache_rows": llm_cache_summary_rows,
            "llm_cache_row_digests": llm_cache_row_digests,
            "llm_cache_signature": sha256_json_array(
                &llm_cache_row_digests
                    .iter()
                    .cloned()
                    .map(Value::String)
                    .collect::<Vec<_>>(),
            ),
            "llm_cache_preserved_input_columns": llm_cache_preserved_input_columns,
            "llm_cache_preserved_input_digests": llm_cache_preserved_input_digests,
            "llm_cache_preserved_input_signature": llm_cache_preserved_input_signature,
            "llm_cache_result_digests": llm_cache_result_digests,
            "llm_cache_result_signature": sha256_json_array(
                &llm_cache_result_digests
                    .iter()
                    .cloned()
                    .map(Value::String)
                    .collect::<Vec<_>>(),
            ),
            "llm_cache_result_summary_digests": llm_cache_result_summary_digests,
            "llm_cache_result_summary_signature": sha256_json_array(
                &llm_cache_result_summary_digests
                    .iter()
                    .cloned()
                    .map(Value::String)
                    .collect::<Vec<_>>(),
            ),
            "vectors_vec_info": vectors_vec_info_rows,
            "vectors_vec_chunks": vectors_vec_chunks_rows,
            "vectors_vec_rowids": vectors_vec_rowids_rows,
            "vectors_vec_vector_chunks00": vectors_vec_vector_chunks_rows,
            "vector_index_semantics": vector_index_semantics,
            "table_row_errors": table_row_errors,
        }),
        store_config_hash,
    ))
}

fn capture_vector_index_semantics(connection: &Connection) -> Result<Value, String> {
    let mut vector_bytes_by_rowid = BTreeMap::new();
    {
        let mut statement = match connection
            .prepare("SELECT rowid, vectors FROM \"vectors_vec_vector_chunks00\" ORDER BY rowid")
        {
            Ok(statement) => statement,
            Err(_) => {
                return Ok(json!({
                    "exists": false,
                    "chunks": [],
                }));
            }
        };
        let mut rows = statement.query([]).map_err(|error| error.to_string())?;
        while let Some(row) = rows.next().map_err(|error| error.to_string())? {
            let rowid = row.get::<_, i64>(0).map_err(|error| error.to_string())?;
            let vectors = row
                .get_ref(1)
                .map_err(|error| error.to_string())?
                .as_blob()
                .map_err(|error| error.to_string())?
                .to_vec();
            vector_bytes_by_rowid.insert(rowid, vectors);
        }
    }

    let mut chunks = Vec::new();
    let mut aggregate_rowids = Vec::new();
    let mut aggregate_rowid_vectors = Vec::new();
    let mut statement = match connection.prepare(
        "SELECT rowid, chunk_id, size, validity, rowids FROM \"vectors_vec_chunks\" ORDER BY rowid",
    ) {
        Ok(statement) => statement,
        Err(_) => {
            return Ok(json!({
                "exists": false,
                "chunks": [],
            }));
        }
    };
    let mut rows = statement.query([]).map_err(|error| error.to_string())?;
    while let Some(row) = rows.next().map_err(|error| error.to_string())? {
        let rowid = row.get::<_, i64>(0).map_err(|error| error.to_string())?;
        let chunk_id = row.get::<_, i64>(1).map_err(|error| error.to_string())?;
        let chunk_size = row.get::<_, i64>(2).map_err(|error| error.to_string())?;
        let validity_bytes = row
            .get_ref(3)
            .map_err(|error| error.to_string())?
            .as_blob()
            .map_err(|error| error.to_string())?;
        let rowids_bytes = row
            .get_ref(4)
            .map_err(|error| error.to_string())?
            .as_blob()
            .map_err(|error| error.to_string())?;
        let rowids = decode_u64_le_values(rowids_bytes);
        let nonzero_rowids = rowids
            .iter()
            .enumerate()
            .filter_map(|(slot, value)| (*value != 0).then_some((slot, *value)))
            .collect::<Vec<_>>();
        let validity_bits = decode_set_bit_positions(validity_bytes);
        let vector_bytes = vector_bytes_by_rowid.get(&rowid);

        let vector_slot_width_bytes = vector_bytes.and_then(|bytes| {
            (!rowids.is_empty() && bytes.len() % rowids.len() == 0)
                .then_some(bytes.len() / rowids.len())
        });

        let mut ordered_rowid_vectors = Vec::new();
        if let (Some(bytes), Some(slot_width)) = (vector_bytes, vector_slot_width_bytes) {
            for (slot, rowid_value) in &nonzero_rowids {
                let start = slot * slot_width;
                let end = start + slot_width;
                if end > bytes.len() {
                    continue;
                }
                ordered_rowid_vectors.push(json!({
                    "slot": *slot,
                    "rowid": *rowid_value,
                    "vector_bytes_sha256": sha256_hex(&bytes[start..end]),
                }));
            }
        }

        let mut sorted_rowid_vectors = ordered_rowid_vectors.clone();
        sorted_rowid_vectors.sort_by_key(|value| {
            value
                .get("rowid")
                .and_then(Value::as_u64)
                .unwrap_or_default()
        });

        aggregate_rowids.extend(
            nonzero_rowids
                .iter()
                .map(|(_, rowid_value)| json!(rowid_value)),
        );
        aggregate_rowid_vectors.extend(sorted_rowid_vectors.iter().cloned());

        let nonzero_slot_indices = nonzero_rowids
            .iter()
            .map(|(slot, _)| json!(slot))
            .collect::<Vec<_>>();
        let nonzero_rowid_values = nonzero_rowids
            .iter()
            .map(|(_, rowid_value)| json!(rowid_value))
            .collect::<Vec<_>>();
        chunks.push(json!({
            "rowid": rowid,
            "chunk_id": chunk_id,
            "chunk_size": chunk_size,
            "slot_count": rowids.len(),
            "validity": {
                "size_bytes": validity_bytes.len(),
                "bytes_sha256": sha256_hex(validity_bytes),
                "set_bit_count": validity_bits.len(),
                "set_bit_positions_prefix": validity_bits.iter().take(16).copied().collect::<Vec<_>>(),
                "set_bit_positions_digest": sha256_json_array(&validity_bits.iter().copied().map(|value| json!(value)).collect::<Vec<_>>()),
            },
            "rowids": {
                "size_bytes": rowids_bytes.len(),
                "bytes_sha256": sha256_hex(rowids_bytes),
                "u64_count": rowids.len(),
                "nonzero_count": nonzero_rowids.len(),
                "nonzero_slot_indices_prefix": nonzero_rowids.iter().take(16).map(|(slot, _)| *slot).collect::<Vec<_>>(),
                "nonzero_values_prefix": nonzero_rowids.iter().take(16).map(|(_, value)| *value).collect::<Vec<_>>(),
                "nonzero_slot_indices_digest": sha256_json_array(&nonzero_slot_indices),
                "nonzero_values_digest": sha256_json_array(&nonzero_rowid_values),
            },
            "validity_matches_nonzero_slots": validity_bits == nonzero_rowids.iter().map(|(slot, _)| *slot).collect::<Vec<_>>(),
            "vectors": {
                "size_bytes": vector_bytes.map(Vec::len),
                "bytes_sha256": vector_bytes.map(|bytes| sha256_hex(bytes)),
                "slot_width_bytes": vector_slot_width_bytes,
                "slot_count_matches_rowids": vector_bytes.and_then(|bytes| vector_slot_width_bytes.map(|_| bytes.len() % rowids.len() == 0)).unwrap_or(false),
                "ordered_nonzero_rowid_vector_signature": sha256_json_array(&ordered_rowid_vectors),
                "sorted_nonzero_rowid_vector_signature": sha256_json_array(&sorted_rowid_vectors),
                "ordered_nonzero_rowid_vector_pairs_prefix": ordered_rowid_vectors.into_iter().take(8).collect::<Vec<_>>(),
                "sorted_nonzero_rowid_vector_pairs_prefix": sorted_rowid_vectors.into_iter().take(8).collect::<Vec<_>>(),
            },
        }));
    }

    aggregate_rowid_vectors.sort_by_key(|value| {
        (
            value
                .get("rowid")
                .and_then(Value::as_u64)
                .unwrap_or_default(),
            value
                .get("vector_bytes_sha256")
                .and_then(Value::as_str)
                .unwrap_or_default()
                .to_owned(),
        )
    });
    aggregate_rowids.sort_by_key(|value| value.as_u64().unwrap_or_default());

    Ok(json!({
        "exists": true,
        "chunk_count": chunks.len(),
        "active_rowid_count": aggregate_rowids.len(),
        "active_rowid_signature": sha256_json_array(&aggregate_rowids),
        "active_rowid_vector_signature": sha256_json_array(&aggregate_rowid_vectors),
        "active_rowids_prefix": aggregate_rowids.into_iter().take(16).collect::<Vec<_>>(),
        "active_rowid_vectors_prefix": aggregate_rowid_vectors.into_iter().take(8).collect::<Vec<_>>(),
        "chunks": chunks,
    }))
}

fn decode_u64_le_values(bytes: &[u8]) -> Vec<u64> {
    let mut values = Vec::new();
    for chunk in bytes.chunks_exact(8) {
        let mut array = [0_u8; 8];
        array.copy_from_slice(chunk);
        values.push(u64::from_le_bytes(array));
    }
    values
}

fn decode_set_bit_positions(bytes: &[u8]) -> Vec<usize> {
    let mut positions = Vec::new();
    for (byte_index, byte) in bytes.iter().enumerate() {
        for bit_index in 0..8 {
            if (byte >> bit_index) & 1 == 1 {
                positions.push(byte_index * 8 + bit_index);
            }
        }
    }
    positions
}

fn sha256_json_array(values: &[Value]) -> String {
    sha256_hex(canonical_json_string(&Value::Array(values.to_vec())).as_bytes())
}

fn preview_compact_text(text: &str, limit: usize) -> String {
    let compact = text.split_whitespace().collect::<Vec<_>>().join(" ");
    let compact_chars = compact.chars().collect::<Vec<_>>();
    if compact_chars.len() <= limit {
        compact
    } else {
        compact_chars[..limit.saturating_sub(3)]
            .iter()
            .collect::<String>()
            + "..."
    }
}

fn normalize_expansion_step(step: &str) -> String {
    let lower = step.trim().to_ascii_lowercase();
    let Some((prefix, body)) = lower.split_once(':') else {
        return lower;
    };

    let tokens = body
        .split(|character: char| !character.is_ascii_alphanumeric())
        .filter(|token| !token.is_empty())
        .map(ToOwned::to_owned)
        .collect::<BTreeSet<_>>();

    let mut markers = Vec::new();
    if tokens.contains("definition") {
        markers.push("definition");
    }
    if tokens.contains("importance") {
        markers.push("importance");
    }
    if tokens.contains("retrieval") {
        markers.push("retrieval");
    }
    if tokens.contains("research") {
        markers.push("research");
    }
    if tokens.contains("context") || tokens.contains("contexts") {
        markers.push("contexts");
    }
    if tokens.contains("data") || tokens.contains("processing") {
        markers.push("data");
    }
    if tokens.contains("application") || tokens.contains("applications") {
        markers.push("applications");
    }
    if tokens.contains("significance") {
        markers.push("significance");
    }
    if tokens.contains("effective") || tokens.contains("efficient") || tokens.contains("efficiency")
    {
        markers.push("efficiency");
    }
    if tokens.contains("development") || tokens.contains("modern") {
        markers.push("development");
    }
    if tokens.contains("future")
        || tokens.contains("ethical")
        || tokens.contains("debates")
        || tokens.contains("topic")
    {
        markers.push("speculative");
    }
    if tokens.contains("understanding") {
        markers.push("understanding");
    }
    if tokens.contains("retrieving") {
        markers.push("retrieving");
    }
    if tokens.contains("how") {
        markers.push("how");
    }
    if tokens.contains("used") || tokens.contains("use") {
        markers.push("used");
    }

    if markers.is_empty() {
        markers.push("other");
    }

    format!("{prefix}:{}", markers.join("+"))
}

fn normalize_expansion_signature(query_plan: &[String]) -> Vec<String> {
    query_plan
        .iter()
        .map(|step| normalize_expansion_step(step))
        .collect()
}

fn summarize_llm_cache_result(value: &Value) -> Value {
    if let Some(object) = value.as_object() {
        if object.contains_key("bytes_sha256") || object.contains_key("size") {
            return json!({
                "kind": "bytes",
                "bytes_sha256": object.get("bytes_sha256").cloned().unwrap_or(Value::Null),
                "size": object.get("size").cloned().unwrap_or(Value::Null),
            });
        }
    }

    let Some(result_text) = value.as_str() else {
        return json!({
            "kind": "other",
            "value": value,
        });
    };

    let result_sha256 = sha256_hex(result_text.as_bytes());

    if let Ok(parsed) = serde_json::from_str::<Value>(result_text) {
        if let Some(items) = parsed.as_array() {
            let mut query_plan = Vec::new();
            for item in items {
                let Some(item_object) = item.as_object() else {
                    query_plan.clear();
                    break;
                };
                let Some(step_type) = item_object.get("type").and_then(Value::as_str) else {
                    query_plan.clear();
                    break;
                };
                let Some(query) = item_object.get("query").and_then(Value::as_str) else {
                    query_plan.clear();
                    break;
                };
                query_plan.push(format!("{step_type}: {query}"));
            }

            if !query_plan.is_empty() {
                return json!({
                    "kind": "typed-query-plan",
                    "result_sha256": result_sha256,
                    "query_plan": query_plan,
                    "query_signature": normalize_expansion_signature(&query_plan),
                    "preview": preview_compact_text(&query_plan.join(" | "), 160),
                });
            }

            return json!({
                "kind": "json",
                "result_sha256": result_sha256,
                "preview": preview_compact_text(result_text, 160),
            });
        }
    }

    if let Ok(numeric_value) = result_text.parse::<f64>() {
        if numeric_value.is_finite() {
            return json!({
                "kind": "numeric-text",
                "result_sha256": result_sha256,
                "numeric_value": numeric_value,
                "preview": result_text,
            });
        }
    }

    json!({
        "kind": "text",
        "result_sha256": result_sha256,
        "preview": preview_compact_text(result_text, 160),
    })
}

fn digest_llm_cache_result(value: &Value) -> String {
    if let Some(result_text) = value.as_str() {
        sha256_hex(result_text.as_bytes())
    } else {
        sha256_hex(canonical_json_string(value).as_bytes())
    }
}

fn llm_cache_preserved_input_fields(
    object: &serde_json::Map<String, Value>,
) -> serde_json::Map<String, Value> {
    object
        .iter()
        .filter(|(key, _)| !matches!(key.as_str(), "rowid" | "hash" | "created_at" | "result"))
        .map(|(key, value)| (key.clone(), value.clone()))
        .collect()
}

fn summarize_llm_cache_preserved_input_value(value: &Value) -> Value {
    if let Some(object) = value.as_object() {
        if let Some(bytes_sha256) = object.get("bytes_sha256").and_then(Value::as_str) {
            return json!({
                "kind": "bytes",
                "bytes_sha256": bytes_sha256,
                "size": object.get("size").cloned().unwrap_or(Value::Null),
            });
        }
    }

    if let Some(text) = value.as_str() {
        let mut summary = json!({
            "kind": "text",
            "digest": sha256_hex(text.as_bytes()),
            "preview": preview_compact_text(text, 240),
        });
        if let Ok(parsed) = serde_json::from_str::<Value>(text) {
            let normalized = canonical_json_string(&parsed);
            summary["kind"] = json!("json-text");
            summary["normalized_digest"] = json!(sha256_hex(normalized.as_bytes()));
            summary["preview"] = json!(preview_compact_text(&normalized, 240));
        }
        return summary;
    }

    if value.is_array() || value.is_object() {
        let normalized = canonical_json_string(value);
        return json!({
            "kind": "json",
            "digest": sha256_hex(normalized.as_bytes()),
            "preview": preview_compact_text(&normalized, 240),
        });
    }

    if value.is_null() {
        return json!({"kind": "null"});
    }

    json!({
        "kind": match value {
            Value::Bool(_) => "bool",
            Value::Number(_) => "number",
            _ => "other",
        },
        "value": value,
    })
}

fn summarize_llm_cache_preserved_input_fields(fields: &serde_json::Map<String, Value>) -> Value {
    let summarized = fields
        .iter()
        .map(|(key, value)| {
            (
                key.clone(),
                summarize_llm_cache_preserved_input_value(value),
            )
        })
        .collect::<serde_json::Map<String, Value>>();
    Value::Object(summarized)
}

fn summarize_llm_cache_row(object: &serde_json::Map<String, Value>) -> Value {
    let preserved_input_fields = llm_cache_preserved_input_fields(object);
    let preserved_input_digest = if preserved_input_fields.is_empty() {
        None
    } else {
        Some(sha256_hex(
            canonical_json_string(&Value::Object(preserved_input_fields.clone())).as_bytes(),
        ))
    };
    let preserved_input_summary =
        summarize_llm_cache_preserved_input_fields(&preserved_input_fields);

    let result = object.get("result").cloned().unwrap_or(Value::Null);
    let result_summary = summarize_llm_cache_result(&result);
    let result_digest = digest_llm_cache_result(&result);
    let result_summary_digest = sha256_hex(canonical_json_string(&result_summary).as_bytes());

    json!({
        "rowid": object.get("rowid").cloned().unwrap_or(Value::Null),
        "hash": object.get("hash").cloned().unwrap_or(Value::Null),
        "hash_prefix": object
            .get("hash")
            .and_then(Value::as_str)
            .map(|hash| hash.chars().take(12).collect::<String>()),
        "created_at": object.get("created_at").cloned().unwrap_or(Value::Null),
        "preserved_input_columns": preserved_input_fields.keys().cloned().collect::<Vec<_>>(),
        "preserved_input_summary": preserved_input_summary,
        "preserved_input_digest": preserved_input_digest,
        "result": result,
        "result_summary": result_summary,
        "result_digest": result_digest,
        "result_summary_digest": result_summary_digest,
    })
}

#[test]
fn summarize_llm_cache_result_detects_typed_query_plan() {
    let result = summarize_llm_cache_result(&json!(
        "[{\"type\":\"lex\",\"query\":\"definition of retrieval\"},{\"type\":\"vec\",\"query\":\"definition of retrieval in data processing\"}]"
    ));

    assert_eq!(result["kind"], json!("typed-query-plan"));
    assert_eq!(
        result["query_plan"],
        json!([
            "lex: definition of retrieval",
            "vec: definition of retrieval in data processing"
        ])
    );
    assert_eq!(
        result["query_signature"],
        json!(["lex:definition+retrieval", "vec:definition+retrieval+data"])
    );
}

#[test]
fn summarize_llm_cache_result_detects_numeric_text() {
    let result = summarize_llm_cache_result(&json!("0.5352383848428399"));

    assert_eq!(result["kind"], json!("numeric-text"));
    assert_eq!(result["numeric_value"], json!(0.5352383848428399_f64));
    assert_eq!(result["preview"], json!("0.5352383848428399"));
}

#[test]
fn summarize_llm_cache_preserved_input_fields_summarizes_text_and_json() {
    let fields = serde_json::Map::from_iter([
        (
            "prompt".to_owned(),
            json!("system: expand retrieval using the current bootstrap prompt"),
        ),
        (
            "request".to_owned(),
            json!("{\"query\":\"expand: retrieval\",\"limit\":4}"),
        ),
    ]);

    let summary = summarize_llm_cache_preserved_input_fields(&fields);

    assert_eq!(summary["prompt"]["kind"], json!("text"));
    assert_eq!(summary["request"]["kind"], json!("json-text"));
    assert!(summary["request"].get("normalized_digest").is_some());
}

#[test]
fn summarize_llm_cache_row_preserves_rowid_in_summary() {
    let row = serde_json::Map::from_iter([
        ("rowid".to_owned(), json!(17)),
        ("hash".to_owned(), json!("abc123def4567890fedcba9876543210")),
        ("created_at".to_owned(), json!("2026-04-23T01:24:00Z")),
        (
            "request".to_owned(),
            json!("{\"query\":\"expand: retrieval\"}"),
        ),
        (
            "result".to_owned(),
            json!("[{\"type\":\"lex\",\"query\":\"definition of retrieval\"}]"),
        ),
    ]);

    let summary = summarize_llm_cache_row(&row);

    assert_eq!(summary["rowid"], json!(17));
    assert_eq!(summary["hash_prefix"], json!("abc123def456"));
    assert_eq!(summary["preserved_input_columns"], json!(["request"]));
    assert_eq!(summary["result_summary"]["kind"], json!("typed-query-plan"));
}

fn count_sqlite_table_rows(connection: &Connection, table_name: &str) -> Result<i64, String> {
    let query = format!(
        "SELECT COUNT(*) FROM \"{}\"",
        table_name.replace('"', "\"\"")
    );
    connection
        .query_row(&query, [], |row| row.get::<_, i64>(0))
        .map_err(|error| error.to_string())
}

fn query_sqlite_table_rows_with_error_capture(
    connection: &Connection,
    table_name: &str,
    harness: &HarnessWorkspace,
    table_row_errors: &mut BTreeMap<String, String>,
) -> Vec<Value> {
    match query_sqlite_table_rows(connection, table_name, harness) {
        Ok(rows) => rows,
        Err(error) => {
            table_row_errors.insert(table_name.to_owned(), error);
            Vec::new()
        }
    }
}

fn query_sqlite_table(
    connection: &Connection,
    table_name: &str,
    harness: &HarnessWorkspace,
) -> Result<(Vec<String>, Vec<Value>), String> {
    let table_exists = connection
        .query_row(
            "SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name = ?1",
            [table_name],
            |row| row.get::<_, i64>(0),
        )
        .map_err(|error| error.to_string())?
        > 0;
    if !table_exists {
        return Ok((Vec::new(), Vec::new()));
    }

    let query = format!(
        "SELECT rowid, * FROM \"{}\" ORDER BY rowid",
        table_name.replace('"', "\"\"")
    );
    let mut statement = connection
        .prepare(&query)
        .map_err(|error| error.to_string())?;
    let column_names = statement
        .column_names()
        .into_iter()
        .map(ToOwned::to_owned)
        .collect::<Vec<_>>();
    let mut rows = statement.query([]).map_err(|error| error.to_string())?;
    let mut values = Vec::new();
    while let Some(row) = rows.next().map_err(|error| error.to_string())? {
        let mut object = serde_json::Map::new();
        for (index, column_name) in column_names.iter().enumerate() {
            let value = row.get_ref(index).map_err(|error| error.to_string())?;
            object.insert(
                column_name.clone(),
                rusqlite_value_to_json(value, harness, table_name, column_name),
            );
        }
        values.push(Value::Object(object));
    }
    Ok((column_names, values))
}

fn query_sqlite_table_rows(
    connection: &Connection,
    table_name: &str,
    harness: &HarnessWorkspace,
) -> Result<Vec<Value>, String> {
    query_sqlite_table(connection, table_name, harness).map(|(_, rows)| rows)
}

fn extract_store_config_hash(rows: &[Value]) -> Option<String> {
    rows.iter().find_map(|row| {
        let object = row.as_object()?;
        match (object.get("key"), object.get("value")) {
            (Some(Value::String(key)), Some(Value::String(value))) if key == "config_hash" => {
                Some(value.clone())
            }
            _ => None,
        }
    })
}

fn collect_qmd_home_manifest(
    root: &Path,
    harness: &HarnessWorkspace,
) -> Result<Vec<Value>, String> {
    let mut entries = Vec::new();
    collect_manifest_entries(
        root,
        root,
        harness,
        &mut entries,
        &[],
        &mut |relative, _| relative == ".cache/qmd/models",
    )?;
    Ok(entries)
}

fn collect_workspace_manifest(
    root: &Path,
    harness: &HarnessWorkspace,
) -> Result<Vec<Value>, String> {
    let mut entries = Vec::new();
    collect_manifest_entries(
        root,
        root,
        harness,
        &mut entries,
        &[harness.qmd_env_root.as_path()],
        &mut |_, _| false,
    )?;
    Ok(entries)
}

fn collect_manifest_entries<F>(
    root: &Path,
    current: &Path,
    harness: &HarnessWorkspace,
    entries: &mut Vec<Value>,
    skip_subtrees: &[&Path],
    should_prune_dir: &mut F,
) -> Result<(), String>
where
    F: FnMut(&str, &Path) -> bool,
{
    let mut children = fs::read_dir(current)
        .map_err(|error| error.to_string())?
        .collect::<Result<Vec<_>, _>>()
        .map_err(|error| error.to_string())?;
    children.sort_by_key(|entry| entry.file_name());

    for child in children {
        let path = child.path();
        if skip_subtrees
            .iter()
            .any(|skip_root| path.starts_with(skip_root))
        {
            continue;
        }

        let relative = path
            .strip_prefix(root)
            .map_err(|error| error.to_string())?
            .to_string_lossy()
            .replace('\\', "/");
        let metadata = fs::symlink_metadata(&path).map_err(|error| error.to_string())?;
        let file_type = metadata.file_type();

        let mut entry = serde_json::Map::new();
        entry.insert("path".to_owned(), json!(relative));
        entry.insert(
            "path_normalized".to_owned(),
            json!(normalize_harness_path_text(&path, harness)),
        );
        entry.insert("size_bytes".to_owned(), json!(metadata.len()));

        if file_type.is_symlink() {
            entry.insert("kind".to_owned(), json!("symlink"));
            let target = fs::read_link(&path).map_err(|error| error.to_string())?;
            entry.insert("target".to_owned(), json!(target.display().to_string()));
            entry.insert(
                "target_normalized".to_owned(),
                json!(normalize_harness_path_text(&target, harness)),
            );
            entries.push(Value::Object(entry));
            continue;
        }

        if file_type.is_dir() {
            entry.insert("kind".to_owned(), json!("dir"));
            entries.push(Value::Object(entry));
            if should_prune_dir(&relative, &path) {
                continue;
            }
            collect_manifest_entries(
                root,
                &path,
                harness,
                entries,
                skip_subtrees,
                should_prune_dir,
            )?;
            continue;
        }

        entry.insert("kind".to_owned(), json!("file"));
        let raw_bytes = fs::read(&path).map_err(|error| error.to_string())?;
        let raw_sha256 = sha256_hex(&raw_bytes);
        entry.insert("sha256".to_owned(), json!(raw_sha256.clone()));
        entry.insert("raw_sha256".to_owned(), json!(raw_sha256));
        if manifest_text_like(&path) {
            if let Ok(raw_text) = std::str::from_utf8(&raw_bytes) {
                let normalized_text = normalize_harness_text(raw_text, harness);
                entry.insert(
                    "normalized_sha256".to_owned(),
                    json!(sha256_hex(normalized_text.as_bytes())),
                );
            }
        }
        entries.push(Value::Object(entry));
    }

    Ok(())
}

fn summarize_models_path(path: &Path, harness: &HarnessWorkspace) -> Result<Value, String> {
    if !path.exists() {
        return Ok(json!({"exists": false}));
    }

    let metadata = fs::symlink_metadata(path).map_err(|error| error.to_string())?;
    if metadata.file_type().is_symlink() {
        let target = fs::read_link(path).map_err(|error| error.to_string())?;
        let resolved = path.canonicalize().ok();
        let entries = match resolved.as_ref() {
            Some(resolved_path) if resolved_path.is_dir() => {
                collect_models_manifest_entries(resolved_path, resolved_path)?
            }
            Some(resolved_path) if resolved_path.is_file() => {
                vec![summarize_models_manifest_file_entry(
                    resolved_path,
                    resolved_path,
                )?]
            }
            _ => Vec::new(),
        };
        return Ok(json!({
            "exists": true,
            "kind": "symlink",
            "path": path.display().to_string(),
            "path_normalized": normalize_harness_path_text(path, harness),
            "target": target.display().to_string(),
            "target_normalized": normalize_harness_path_text(&target, harness),
            "entries": entries,
        }));
    }

    if metadata.file_type().is_dir() {
        let entries = collect_models_manifest_entries(path, path)?;
        return Ok(json!({
            "exists": true,
            "kind": "dir",
            "path": path.display().to_string(),
            "path_normalized": normalize_harness_path_text(path, harness),
            "entries": entries,
        }));
    }

    Ok(json!({
        "exists": true,
        "kind": "file",
        "path": path.display().to_string(),
        "path_normalized": normalize_harness_path_text(path, harness),
        "size_bytes": metadata.len(),
    }))
}

fn collect_models_manifest_entries(root: &Path, current: &Path) -> Result<Vec<Value>, String> {
    let mut entries = fs::read_dir(current)
        .map_err(|error| error.to_string())?
        .collect::<Result<Vec<_>, _>>()
        .map_err(|error| error.to_string())?;
    entries.sort_by_key(|entry| entry.file_name());

    let mut manifest = Vec::new();
    for entry in entries {
        let path = entry.path();
        let metadata = fs::symlink_metadata(&path).map_err(|error| error.to_string())?;
        let relative = path
            .strip_prefix(root)
            .map_err(|error| error.to_string())?
            .to_string_lossy()
            .replace('\\', "/");

        if metadata.file_type().is_symlink() {
            manifest.push(json!({
                "path": relative,
                "kind": "symlink",
                "target": fs::read_link(&path)
                    .map_err(|error| error.to_string())?
                    .display()
                    .to_string(),
            }));
            continue;
        }

        if metadata.file_type().is_dir() {
            manifest.push(json!({
                "path": relative,
                "kind": "dir",
            }));
            manifest.extend(collect_models_manifest_entries(root, &path)?);
            continue;
        }

        manifest.push(summarize_models_manifest_file_entry(root, &path)?);
    }

    Ok(manifest)
}

fn summarize_models_manifest_file_entry(root: &Path, path: &Path) -> Result<Value, String> {
    let metadata = fs::metadata(path).map_err(|error| error.to_string())?;
    let relative = path
        .strip_prefix(root)
        .map_err(|error| error.to_string())?
        .to_string_lossy()
        .replace('\\', "/");

    let mut entry = json!({
        "path": relative,
        "kind": "file",
        "size": metadata.len(),
    });

    if should_hash_models_manifest_file(path, metadata.len()) {
        let raw_bytes = fs::read(path).map_err(|error| error.to_string())?;
        entry["sha256"] = json!(sha256_hex(&raw_bytes));
    }

    Ok(entry)
}

fn should_hash_models_manifest_file(path: &Path, size_bytes: u64) -> bool {
    if size_bytes <= 1_048_576 {
        return true;
    }

    matches!(
        path.extension().and_then(|extension| extension.to_str()),
        Some(
            "json"
                | "jsonl"
                | "txt"
                | "md"
                | "yaml"
                | "yml"
                | "toml"
                | "ini"
                | "cfg"
                | "tmpl"
                | "prompt"
                | "jinja"
                | "j2"
                | "py"
                | "js"
                | "mjs"
                | "cjs"
                | "ts"
                | "mts"
                | "cts"
        )
    )
}

fn rusqlite_value_to_json(
    value: ValueRef<'_>,
    harness: &HarnessWorkspace,
    table_name: &str,
    column_name: &str,
) -> Value {
    match value {
        ValueRef::Null => Value::Null,
        ValueRef::Integer(value) => json!(value),
        ValueRef::Real(value) => json!(value),
        ValueRef::Text(value) => {
            json!(normalize_harness_text(
                &String::from_utf8_lossy(value),
                harness
            ))
        }
        ValueRef::Blob(value) => summarize_sqlite_blob(value, table_name, column_name),
    }
}

fn summarize_sqlite_blob(value: &[u8], table_name: &str, column_name: &str) -> Value {
    let mut summary = json!({
        "size": value.len(),
        "bytes_sha256": sha256_hex(value),
    });

    if table_name == "vectors_vec_chunks" && column_name == "validity" {
        let set_bits = decode_set_bit_positions(value);
        summary["encoding"] = json!("bitset-lsb");
        summary["set_bit_count"] = json!(set_bits.len());
        summary["set_bit_positions_prefix"] =
            json!(set_bits.into_iter().take(16).collect::<Vec<_>>());
    } else if table_name == "vectors_vec_chunks" && column_name == "rowids" {
        let values = decode_u64_le_values(value);
        let nonzero_values = values
            .iter()
            .copied()
            .filter(|entry| *entry != 0)
            .collect::<Vec<_>>();
        summary["encoding"] = json!("u64le-array");
        summary["u64_count"] = json!(values.len());
        summary["nonzero_count"] = json!(nonzero_values.len());
        summary["nonzero_values_prefix"] =
            json!(nonzero_values.into_iter().take(16).collect::<Vec<_>>());
    }

    summary
}

fn normalize_harness_path_text(path: &Path, harness: &HarnessWorkspace) -> String {
    normalize_harness_text(&path.display().to_string(), harness)
}

fn normalize_harness_text(input: &str, harness: &HarnessWorkspace) -> String {
    let mut normalized = input.to_owned();
    let replacements = [
        (
            harness.qmd_env_root.display().to_string(),
            "<qmd-home>".to_owned(),
        ),
        (
            harness.path().display().to_string(),
            "<workspace-root>".to_owned(),
        ),
        (harness.collection_name.clone(), "<collection>".to_owned()),
    ];

    for (from, to) in replacements {
        if !from.is_empty() {
            normalized = normalized.replace(&from, &to);
        }
    }

    normalized
}

fn manifest_text_like(path: &Path) -> bool {
    matches!(
        path.extension().and_then(|value| value.to_str()),
        Some("json" | "jsonl" | "txt" | "yml" | "yaml")
    )
}

fn sha256_hex(bytes: &[u8]) -> String {
    let mut hasher = Sha256::new();
    hasher.update(bytes);
    format!("{:x}", hasher.finalize())
}

fn canonical_json_string(value: &Value) -> String {
    match value {
        Value::Null => "null".to_owned(),
        Value::Bool(value) => value.to_string(),
        Value::Number(value) => value.to_string(),
        Value::String(value) => {
            serde_json::to_string(value).expect("serializing JSON string should succeed")
        }
        Value::Array(values) => format!(
            "[{}]",
            values
                .iter()
                .map(canonical_json_string)
                .collect::<Vec<_>>()
                .join(",")
        ),
        Value::Object(values) => {
            let mut keys = values.keys().cloned().collect::<Vec<_>>();
            keys.sort();
            format!(
                "{{{}}}",
                keys.into_iter()
                    .map(|key| {
                        let key_json = serde_json::to_string(&key)
                            .expect("serializing JSON object key should succeed");
                        let value_json = values
                            .get(&key)
                            .map(canonical_json_string)
                            .unwrap_or_else(|| "null".to_owned());
                        format!("{key_json}:{value_json}")
                    })
                    .collect::<Vec<_>>()
                    .join(",")
            )
        }
    }
}

fn normalize_harness_json_value(value: &Value, harness: &HarnessWorkspace) -> Value {
    match value {
        Value::Null => Value::Null,
        Value::Bool(value) => Value::Bool(*value),
        Value::Number(value) => Value::Number(value.clone()),
        Value::String(value) => Value::String(normalize_harness_text(value, harness)),
        Value::Array(values) => Value::Array(
            values
                .iter()
                .map(|value| normalize_harness_json_value(value, harness))
                .collect(),
        ),
        Value::Object(values) => Value::Object(
            values
                .iter()
                .map(|(key, value)| {
                    (
                        normalize_harness_text(key, harness),
                        normalize_harness_json_value(value, harness),
                    )
                })
                .collect(),
        ),
    }
}

fn parse_simple_yaml_scalar(raw: &str) -> Value {
    let value = raw.trim();
    if value.is_empty() {
        return Value::String(String::new());
    }
    match value {
        "null" | "Null" | "NULL" | "~" => Value::Null,
        "true" | "True" | "TRUE" => Value::Bool(true),
        "false" | "False" | "FALSE" => Value::Bool(false),
        _ if value.len() >= 2
            && value.starts_with(['"', '\''])
            && value.ends_with(['"', '\''])
            && value.chars().next() == value.chars().last() =>
        {
            Value::String(value[1..value.len() - 1].to_owned())
        }
        _ => Value::String(value.to_owned()),
    }
}

fn object_mut_at_path<'a>(
    value: &'a mut Value,
    path: &[String],
) -> Option<&'a mut serde_json::Map<String, Value>> {
    let mut current = value;
    for segment in path {
        current = current.as_object_mut()?.get_mut(segment)?;
    }
    current.as_object_mut()
}

fn load_simple_yaml_mapping(text: &str) -> Value {
    let mut root = Value::Object(serde_json::Map::new());
    let mut stack: Vec<(usize, Vec<String>)> = vec![(usize::MAX, Vec::new())];

    for raw_line in text.lines() {
        let trimmed = raw_line.trim();
        if trimmed.is_empty() || trimmed.starts_with('#') {
            continue;
        }

        let indent = raw_line.len() - raw_line.trim_start_matches(' ').len();
        let Some((raw_key, raw_remainder)) = trimmed.split_once(':') else {
            continue;
        };

        let key = raw_key.trim();
        let remainder = raw_remainder.trim();

        while stack.len() > 1 && indent <= stack.last().map(|(level, _)| *level).unwrap_or(0) {
            stack.pop();
        }

        let parent_path = stack
            .last()
            .map(|(_, path)| path.clone())
            .unwrap_or_default();
        let Some(parent) = object_mut_at_path(&mut root, &parent_path) else {
            continue;
        };

        if remainder.is_empty() {
            parent.insert(key.to_owned(), Value::Object(serde_json::Map::new()));
            let mut child_path = parent_path;
            child_path.push(key.to_owned());
            stack.push((indent, child_path));
            continue;
        }

        parent.insert(key.to_owned(), parse_simple_yaml_scalar(remainder));
    }

    root
}

fn render_broader_expand_replay_debug_context(
    label: &str,
    harness: &SplitHarnessWorkspace,
    qmd_pre_query_state: &QmdHarnessStateSnapshot,
    query: &str,
    mode_args: &[&str],
    smart_query: &CommandCapture,
    qmd: &CommandCapture,
) -> Result<String, String> {
    let qmd_expand_contract = summarize_qmd_expand_contract(
        qmd.command_binary
            .iter()
            .filter_map(|value| value.get("resolved_path").and_then(Value::as_str))
            .map(Path::new),
    );
    let qmd_after_default_query_state =
        capture_qmd_harness_state_snapshot(&harness.qmd, "after-default-query")?;
    let revealed_typed_query = build_revealed_typed_replay_query_from_qmd_capture(qmd);
    let Some((replay_query, replay_query_source)) =
        build_replay_query_from_qmd_capture_and_state(qmd, &qmd_after_default_query_state)
    else {
        return Ok(
            "replay query: unavailable (qmd did not expose typed lex:/vec:/intent: lines and no full typed plan was captured from llm_cache)"
                .to_owned(),
        );
    };

    let replay_lex_only_query = select_replay_query_lines(&replay_query, &["intent:", "lex:"]);
    let replay_vec_only_query =
        select_replay_query_lines(&replay_query, &["intent:", "vec:", "hyde:"]);

    let mut smart_query_replay_args = vec![
        "query".to_owned(),
        replay_query.clone(),
        "--collection".to_owned(),
        harness.smart_query.collection_name.clone(),
    ];
    smart_query_replay_args.extend(mode_args.iter().map(|value| (*value).to_owned()));

    let mut smart_query_replay_lex_only_args = vec![
        "query".to_owned(),
        replay_lex_only_query.clone(),
        "--collection".to_owned(),
        harness.smart_query.collection_name.clone(),
    ];
    smart_query_replay_lex_only_args.extend(mode_args.iter().map(|value| (*value).to_owned()));

    let mut smart_query_replay_vec_only_args = vec![
        "query".to_owned(),
        replay_vec_only_query.clone(),
        "--collection".to_owned(),
        harness.smart_query.collection_name.clone(),
    ];
    smart_query_replay_vec_only_args.extend(mode_args.iter().map(|value| (*value).to_owned()));

    let mut qmd_replay_args = vec![
        "query".to_owned(),
        replay_query.clone(),
        "--collection".to_owned(),
        harness.qmd.collection_name.clone(),
    ];
    qmd_replay_args.extend(mode_args.iter().map(|value| (*value).to_owned()));

    let mut qmd_llm_cache_reset_args = vec![
        "query".to_owned(),
        query.to_owned(),
        "--collection".to_owned(),
        harness.qmd.collection_name.clone(),
    ];
    qmd_llm_cache_reset_args.extend(mode_args.iter().map(|value| (*value).to_owned()));

    clear_qmd_harness_llm_cache(&harness.qmd)?;
    let qmd_after_llm_cache_reset_before_query_state =
        capture_qmd_harness_state_snapshot(&harness.qmd, "after-llm-cache-reset-before-query")?;

    let smart_query_replay =
        run_smart_query_capture_owned(harness.smart_query.path(), &smart_query_replay_args)?;
    let smart_query_replay_lex_only = run_smart_query_capture_owned(
        harness.smart_query.path(),
        &smart_query_replay_lex_only_args,
    )?;
    let smart_query_replay_vec_only = run_smart_query_capture_owned(
        harness.smart_query.path(),
        &smart_query_replay_vec_only_args,
    )?;
    let qmd_replay = run_qmd_capture_harness_owned(&harness.qmd, &qmd_replay_args)?;
    let qmd_after_llm_cache_reset =
        run_qmd_capture_harness_owned(&harness.qmd, &qmd_llm_cache_reset_args)?;
    let qmd_after_llm_cache_reset_query_state =
        capture_qmd_harness_state_snapshot(&harness.qmd, "after-llm-cache-reset-query")?;

    let artifact_dir = write_query_expand_side_by_side_artifact_bundle(
        label,
        harness,
        qmd_pre_query_state,
        &qmd_after_default_query_state,
        &qmd_after_llm_cache_reset_before_query_state,
        &qmd_after_llm_cache_reset_query_state,
        query,
        revealed_typed_query.as_deref(),
        qmd_expand_contract.as_ref(),
        &replay_query,
        &replay_query_source,
        smart_query,
        qmd,
        &smart_query_replay,
        &smart_query_replay_lex_only,
        &smart_query_replay_vec_only,
        &qmd_replay,
        &qmd_after_llm_cache_reset,
    )?;

    let smart_query_order = render_capture_hit_paths(smart_query, false);
    let qmd_order = render_capture_hit_paths(qmd, true);
    let smart_query_replay_order = render_capture_hit_paths(&smart_query_replay, false);
    let smart_query_replay_lex_only_order =
        render_capture_hit_paths(&smart_query_replay_lex_only, false);
    let smart_query_replay_vec_only_order =
        render_capture_hit_paths(&smart_query_replay_vec_only, false);
    let qmd_replay_order = render_capture_hit_paths(&qmd_replay, true);
    let qmd_after_llm_cache_reset_order =
        render_capture_hit_paths(&qmd_after_llm_cache_reset, true);
    let qmd_divergence = render_first_divergence(qmd, &qmd_replay, true, true);
    let qmd_llm_cache_reset_divergence =
        render_first_divergence(qmd, &qmd_after_llm_cache_reset, true, true);
    let qmd_vs_smart_replay_divergence =
        render_first_divergence(qmd, &smart_query_replay, true, false);
    let revealed_typed_query_display = revealed_typed_query
        .as_deref()
        .unwrap_or("<unavailable>")
        .lines()
        .map(str::trim)
        .filter(|line| !line.is_empty())
        .collect::<Vec<_>>()
        .join(" | ");

    Ok(format!(
        "revealed request-side typed query: {}\nreplay query ({}): {}\noriginal smart-query order: {}\noriginal qmd order: {}\nsmart-query replay order: {}\nsmart-query replay lexical-only order: {}\nsmart-query replay vector-only order: {}\nqmd replay order: {}\nqmd after llm_cache reset order: {}\nqmd vs smart-query replay first divergence: {}\nqmd vs qmd replay first divergence: {}\nqmd vs qmd-after-llm-cache-reset first divergence: {}\nreplay-aware artifact bundle: {}",
        revealed_typed_query_display,
        replay_query_source,
        replay_query
            .lines()
            .map(str::trim)
            .filter(|line| !line.is_empty())
            .collect::<Vec<_>>()
            .join(" | "),
        smart_query_order,
        qmd_order,
        smart_query_replay_order,
        smart_query_replay_lex_only_order,
        smart_query_replay_vec_only_order,
        qmd_replay_order,
        qmd_after_llm_cache_reset_order,
        qmd_vs_smart_replay_divergence,
        qmd_divergence,
        qmd_llm_cache_reset_divergence,
        artifact_dir.display(),
    ))
}

fn build_revealed_typed_replay_query_from_qmd_capture(qmd: &CommandCapture) -> Option<String> {
    let mut prelude = parse_qmd_expansion_prelude(&qmd.raw_stderr);
    if prelude.is_empty() {
        prelude = parse_qmd_expansion_prelude(&qmd.raw_stdout);
    }

    let mut typed_steps = Vec::new();
    let mut seen = BTreeSet::new();

    for step in prelude {
        let lower = step.trim().to_ascii_lowercase();
        if lower.starts_with("expand:") || lower.starts_with("hyde:") {
            continue;
        }
        if !(lower.starts_with("lex:") || lower.starts_with("vec:") || lower.starts_with("intent:"))
        {
            continue;
        }
        if seen.insert(step.clone()) {
            typed_steps.push(step);
        }
    }

    if typed_steps.is_empty() {
        None
    } else {
        Some(typed_steps.join("\n"))
    }
}

fn typed_replay_query_lines_from_qmd_state_snapshot(
    snapshot: &QmdHarnessStateSnapshot,
) -> Option<Vec<String>> {
    snapshot
        .summary
        .get("sqlite")
        .and_then(Value::as_object)
        .and_then(|sqlite| sqlite.get("summary"))
        .and_then(Value::as_object)
        .and_then(|summary| summary.get("llm_cache_rows"))
        .and_then(Value::as_array)
        .and_then(|rows| {
            rows.iter().find_map(|row| {
                let result_summary = row.get("result_summary")?.as_object()?;
                if result_summary.get("kind") != Some(&json!("typed-query-plan")) {
                    return None;
                }
                let query_plan = result_summary.get("query_plan")?.as_array()?;
                let lines = query_plan
                    .iter()
                    .filter_map(Value::as_str)
                    .map(str::trim)
                    .filter(|line| !line.is_empty())
                    .map(str::to_owned)
                    .collect::<Vec<_>>();
                if lines.is_empty() { None } else { Some(lines) }
            })
        })
}

fn is_pathologically_long_typed_hyde_line(line: &str) -> bool {
    let trimmed = line.trim();
    trimmed.len() >= 400 && trimmed.to_ascii_lowercase().starts_with("hyde:")
}

fn build_full_typed_replay_query_from_qmd_state_snapshot(
    snapshot: &QmdHarnessStateSnapshot,
) -> Option<String> {
    typed_replay_query_lines_from_qmd_state_snapshot(snapshot).and_then(|lines| {
        if lines
            .iter()
            .any(|line| is_pathologically_long_typed_hyde_line(line))
        {
            None
        } else {
            Some(lines.join("\n"))
        }
    })
}

fn build_replay_query_from_qmd_capture_and_state(
    qmd: &CommandCapture,
    snapshot: &QmdHarnessStateSnapshot,
) -> Option<(String, String)> {
    if let Some(query) = build_full_typed_replay_query_from_qmd_state_snapshot(snapshot) {
        return Some((query, "qmd-state-typed-plan".to_owned()));
    }

    build_revealed_typed_replay_query_from_qmd_capture(qmd)
        .map(|query| (query, "qmd-output-revealed-typed-query".to_owned()))
}

fn select_replay_query_lines(query: &str, prefixes: &[&str]) -> String {
    query
        .lines()
        .map(str::trim)
        .filter(|line| {
            let lower = line.to_ascii_lowercase();
            prefixes
                .iter()
                .any(|prefix| lower.starts_with(&prefix.to_ascii_lowercase()))
        })
        .collect::<Vec<_>>()
        .join("\n")
}

fn write_query_expand_side_by_side_artifact_bundle(
    label: &str,
    harness: &SplitHarnessWorkspace,
    qmd_pre_query_state: &QmdHarnessStateSnapshot,
    qmd_after_default_query_state: &QmdHarnessStateSnapshot,
    qmd_after_llm_cache_reset_before_query_state: &QmdHarnessStateSnapshot,
    qmd_after_llm_cache_reset_query_state: &QmdHarnessStateSnapshot,
    query: &str,
    revealed_typed_query: Option<&str>,
    qmd_expand_contract: Option<&Value>,
    replay_query: &str,
    replay_query_source: &str,
    smart_query: &CommandCapture,
    qmd: &CommandCapture,
    smart_query_replay: &CommandCapture,
    smart_query_replay_lex_only: &CommandCapture,
    smart_query_replay_vec_only: &CommandCapture,
    qmd_replay: &CommandCapture,
    qmd_after_llm_cache_reset: &CommandCapture,
) -> Result<PathBuf, String> {
    let timestamp = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_err(|error| error.to_string())?
        .as_nanos();
    let artifact_dir = repo_root()
        .join("target/probe-artifacts/query-expand-side-by-side")
        .join(format!("{timestamp}-{}", std::process::id()));
    fs::create_dir_all(&artifact_dir).map_err(|error| error.to_string())?;

    fs::write(artifact_dir.join("query.txt"), format!("{query}\n"))
        .map_err(|error| error.to_string())?;
    if let Some(revealed_typed_query) = revealed_typed_query {
        fs::write(
            artifact_dir.join("revealed-typed-query.txt"),
            format!("{revealed_typed_query}\n"),
        )
        .map_err(|error| error.to_string())?;
    }
    fs::write(
        artifact_dir.join("replay-query.txt"),
        format!("{replay_query}\n"),
    )
    .map_err(|error| error.to_string())?;

    fs::write(
        artifact_dir.join("harness.json"),
        serde_json::to_string_pretty(&json!({
            "smart_query": summarize_harness_workspace(&harness.smart_query),
            "qmd": summarize_harness_workspace(&harness.qmd),
        }))
        .map_err(|error| error.to_string())?,
    )
    .map_err(|error| error.to_string())?;

    write_command_capture_artifact(&artifact_dir, "smart-query", smart_query)?;
    write_command_capture_artifact(&artifact_dir, "qmd", qmd)?;
    write_command_capture_artifact(&artifact_dir, "smart-query-replay", smart_query_replay)?;
    write_command_capture_artifact(
        &artifact_dir,
        "smart-query-replay-lex-only",
        smart_query_replay_lex_only,
    )?;
    write_command_capture_artifact(
        &artifact_dir,
        "smart-query-replay-vec-only",
        smart_query_replay_vec_only,
    )?;
    write_command_capture_artifact(&artifact_dir, "qmd-replay", qmd_replay)?;
    write_command_capture_artifact(
        &artifact_dir,
        "qmd-after-llm-cache-reset",
        qmd_after_llm_cache_reset,
    )?;
    write_qmd_state_snapshot_artifact(
        &artifact_dir,
        "qmd-state-after-embed-before-query",
        qmd_pre_query_state,
    )?;
    write_qmd_state_snapshot_artifact(
        &artifact_dir,
        "qmd-state-after-default-query",
        qmd_after_default_query_state,
    )?;
    write_qmd_state_snapshot_artifact(
        &artifact_dir,
        "qmd-state-after-llm-cache-reset-before-query",
        qmd_after_llm_cache_reset_before_query_state,
    )?;
    write_qmd_state_snapshot_artifact(
        &artifact_dir,
        "qmd-state-after-llm-cache-reset-query",
        qmd_after_llm_cache_reset_query_state,
    )?;

    let qmd_expand_contract = qmd_expand_contract.cloned().or_else(|| {
        qmd.command_binary
            .as_ref()
            .and_then(|command_binary| command_binary.get("qmd_expand_contract"))
            .cloned()
    });

    let summary = json!({
        "label": label,
        "query": query,
        "revealed_typed_query": revealed_typed_query,
        "qmd_expand_contract": qmd_expand_contract,
        "replay_query": replay_query,
        "replay_query_source": replay_query_source,
        "harness": {
            "smart_query": summarize_harness_workspace(&harness.smart_query),
            "qmd": summarize_harness_workspace(&harness.qmd),
        },
        "qmd_state_snapshots": {
            "after_embed_before_query": qmd_pre_query_state.summary.clone(),
            "after_default_query": qmd_after_default_query_state.summary.clone(),
            "after_llm_cache_reset_before_query": qmd_after_llm_cache_reset_before_query_state.summary.clone(),
            "after_llm_cache_reset_query": qmd_after_llm_cache_reset_query_state.summary.clone(),
        },
        "qmd_structured_query_count": parse_qmd_structured_query_count(&qmd.raw_stderr)
            .or_else(|| parse_qmd_structured_query_count(&qmd.raw_stdout)),
        "qmd_expansion_prelude": parse_qmd_expansion_prelude(&qmd.raw_stderr),
        "smart_query_order": capture_hit_paths_json(smart_query, false),
        "qmd_order": capture_hit_paths_json(qmd, true),
        "smart_query_replay_order": capture_hit_paths_json(smart_query_replay, false),
        "smart_query_replay_lex_only_order": capture_hit_paths_json(smart_query_replay_lex_only, false),
        "smart_query_replay_vec_only_order": capture_hit_paths_json(smart_query_replay_vec_only, false),
        "qmd_replay_order": capture_hit_paths_json(qmd_replay, true),
        "qmd_after_llm_cache_reset_order": capture_hit_paths_json(qmd_after_llm_cache_reset, true),
        "qmd_vs_smart_query_replay_first_divergence":
            render_first_divergence(qmd, smart_query_replay, true, false),
        "qmd_vs_qmd_replay_first_divergence": render_first_divergence(qmd, qmd_replay, true, true),
        "qmd_vs_qmd_after_llm_cache_reset_first_divergence":
            render_first_divergence(qmd, qmd_after_llm_cache_reset, true, true),
    });
    fs::write(
        artifact_dir.join("summary.json"),
        serde_json::to_string_pretty(&summary).map_err(|error| error.to_string())?,
    )
    .map_err(|error| error.to_string())?;

    Ok(artifact_dir)
}

fn write_command_capture_artifact(
    artifact_dir: &Path,
    name: &str,
    capture: &CommandCapture,
) -> Result<(), String> {
    let capture_dir = artifact_dir.join(name);
    fs::create_dir_all(&capture_dir).map_err(|error| error.to_string())?;
    fs::write(capture_dir.join("stdout.txt"), &capture.raw_stdout)
        .map_err(|error| error.to_string())?;
    fs::write(capture_dir.join("stderr.txt"), &capture.raw_stderr)
        .map_err(|error| error.to_string())?;
    fs::write(
        capture_dir.join("summary.json"),
        serde_json::to_string_pretty(&json!({
            "success": capture.success,
            "exit_code": capture.exit_code,
            "command_argv_raw": capture.command_argv_raw,
            "command_argv_effective": capture.command_argv_effective,
            "command_argv": capture.command_argv,
            "command_binary": capture.command_binary,
            "invocation_cwd": capture.invocation_cwd,
            "runtime_env": capture.runtime_env,
            "qmd_env": capture.qmd_env,
            "trimmed_stdout": capture.stdout,
            "trimmed_stderr": capture.stderr,
        }))
        .map_err(|error| error.to_string())?,
    )
    .map_err(|error| error.to_string())?;
    Ok(())
}

fn capture_hit_paths_json(capture: &CommandCapture, qmd_style: bool) -> Value {
    match capture_hit_paths(capture, qmd_style) {
        Ok(paths) => json!(paths),
        Err(error) => json!({"parse_error": error}),
    }
}

fn render_capture_hit_paths(capture: &CommandCapture, qmd_style: bool) -> String {
    match capture_hit_paths(capture, qmd_style) {
        Ok(paths) if paths.is_empty() => "<none>".to_owned(),
        Ok(paths) => paths.join(", "),
        Err(error) => format!("<parse error: {error}>"),
    }
}

fn render_first_divergence(
    reference: &CommandCapture,
    observed: &CommandCapture,
    reference_is_qmd: bool,
    observed_is_qmd: bool,
) -> String {
    match (
        capture_hit_paths(reference, reference_is_qmd),
        capture_hit_paths(observed, observed_is_qmd),
    ) {
        (Ok(reference_paths), Ok(observed_paths)) => {
            first_path_divergence(&reference_paths, &observed_paths)
        }
        (Err(reference_error), Err(observed_error)) => {
            format!("parse errors: reference={reference_error}; observed={observed_error}")
        }
        (Err(reference_error), Ok(_)) => format!("reference parse error: {reference_error}"),
        (Ok(_), Err(observed_error)) => format!("observed parse error: {observed_error}"),
    }
}

fn capture_hit_paths(capture: &CommandCapture, qmd_style: bool) -> Result<Vec<String>, String> {
    if qmd_style {
        parse_qmd_search_hits_in_order(&capture.stdout)
            .map(|hits| hits.into_iter().map(|hit| hit.path).collect::<Vec<_>>())
    } else {
        parse_smart_query_search_hits_in_order(&capture.stdout)
            .map(|hits| hits.into_iter().map(|hit| hit.path).collect::<Vec<_>>())
    }
}

fn first_path_divergence(reference: &[String], observed: &[String]) -> String {
    for (index, (left, right)) in reference.iter().zip(observed.iter()).enumerate() {
        if left != right {
            return format!("#{}: {} != {}", index + 1, left, right);
        }
    }

    if reference.len() != observed.len() {
        return format!(
            "length: reference={} observed={}",
            reference.len(),
            observed.len()
        );
    }

    "none".to_owned()
}

fn run_qmd_capture_harness(
    harness: &HarnessWorkspace,
    args: &[&str],
) -> Result<CommandCapture, String> {
    let mut command = Command::new("qmd");
    let output = harness
        .configure_qmd_command(command.current_dir(harness.path()))
        .args(args)
        .output()
        .map_err(|error| error.to_string())?;

    let raw_stdout = String::from_utf8_lossy(&output.stdout).into_owned();
    let raw_stderr = String::from_utf8_lossy(&output.stderr).into_owned();

    let command_argv = std::iter::once("qmd".to_owned())
        .chain(args.iter().map(|arg| (*arg).to_owned()))
        .collect::<Vec<_>>();

    Ok(CommandCapture {
        success: output.status.success(),
        exit_code: output.status.code().unwrap_or_default(),
        stdout: raw_stdout.trim().to_owned(),
        stderr: raw_stderr.trim().to_owned(),
        raw_stdout,
        raw_stderr,
        command_argv_raw: command_argv.clone(),
        command_argv_effective: command_argv.clone(),
        command_argv,
        command_binary: capture_command_binary_summary("qmd"),
        invocation_cwd: harness.path().display().to_string(),
        runtime_env: summarize_output_capture_runtime_env_for_child(
            [
                ("STDIN_CONTEXT", "null"),
                ("STDOUT_CONTEXT", "pipe"),
                ("STDERR_CONTEXT", "pipe"),
            ],
            harness.path(),
            &[
                ("PWD", harness.path().as_os_str().to_os_string()),
                ("HOME", harness.qmd_env_root.as_os_str().to_os_string()),
                (
                    "XDG_CONFIG_HOME",
                    harness.qmd_env_root.join(".config").into_os_string(),
                ),
                (
                    "XDG_DATA_HOME",
                    harness.qmd_env_root.join(".local/share").into_os_string(),
                ),
                (
                    "XDG_STATE_HOME",
                    harness.qmd_env_root.join(".local/state").into_os_string(),
                ),
                ("XDG_CACHE_HOME", harness.qmd_cache_home().into_os_string()),
            ],
        ),
        qmd_env: Some(summarize_qmd_harness_env(harness)),
    })
}

fn run_smart_query_expect_failure(cwd: &Path, args: &[&str]) -> Result<String, String> {
    let output = Command::new(env!("CARGO_BIN_EXE_smart-query"))
        .current_dir(cwd)
        .args(args)
        .output()
        .map_err(|error| error.to_string())?;

    if output.status.success() {
        return Err(format!(
            "smart-query command unexpectedly succeeded: {}\nstdout:\n{}",
            args.join(" "),
            String::from_utf8_lossy(&output.stdout)
        ));
    }

    Ok(String::from_utf8_lossy(&output.stderr).trim().to_owned())
}

fn run_qmd_expect_failure(cwd: &Path, args: &[&str]) -> Result<String, String> {
    let output = run_qmd_capture(cwd, args)?;

    if output.success {
        return Err(format!(
            "qmd command unexpectedly succeeded: {}\nstdout:\n{}",
            args.join(" "),
            output.stdout
        ));
    }

    Ok(output.stderr)
}

fn run_qmd_expect_failure_harness(
    harness: &HarnessWorkspace,
    args: &[&str],
) -> Result<String, String> {
    run_qmd_expect_failure(harness.path(), args)
}

fn copy_fixture_corpus(target_root: &Path, fixture_dir: &str) -> Result<(), String> {
    let source_root = repo_root().join(fixture_dir);
    let target_corpus = target_root.join("fixtures/corpus");
    fs::create_dir_all(&target_corpus).map_err(|error| error.to_string())?;
    copy_fixture_tree(&source_root, &target_corpus)
}

fn copy_fixture_tree(source_root: &Path, target_root: &Path) -> Result<(), String> {
    for entry in fs::read_dir(source_root).map_err(|error| error.to_string())? {
        let entry = entry.map_err(|error| error.to_string())?;
        let path = entry.path();

        if path.is_dir() {
            let Some(name) = path.file_name() else {
                continue;
            };

            let target_dir = target_root.join(name);
            fs::create_dir_all(&target_dir).map_err(|error| error.to_string())?;
            copy_fixture_tree(&path, &target_dir)?;
            continue;
        }

        if !path.is_file() {
            continue;
        }

        let Some(file_name) = path.file_name() else {
            continue;
        };

        fs::copy(&path, target_root.join(file_name)).map_err(|error| error.to_string())?;
    }

    Ok(())
}

fn repo_root() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .and_then(Path::parent)
        .expect("smart-query repo root")
        .to_path_buf()
}

fn parse_markdown_sections(output: &str) -> Vec<MarkdownSection> {
    let mut sections = Vec::new();
    let mut current: Option<MarkdownSection> = None;
    let mut in_code_block = false;

    for line in output.lines() {
        if let Some(heading) = line.strip_prefix("## ") {
            if let Some(section) = current.take() {
                sections.push(section);
            }
            current = Some(MarkdownSection {
                heading: heading.trim().to_owned(),
                title: None,
                body: String::new(),
                quoted_body: None,
                truncation_lines: None,
            });
            in_code_block = false;
            continue;
        }

        let Some(section) = current.as_mut() else {
            continue;
        };

        if let Some(title) = line.trim().strip_prefix("**Title:** ") {
            section.title = Some(title.trim().to_owned());
            continue;
        }

        if let Some(truncation_lines) = parse_truncation_line(line) {
            section.truncation_lines = Some(truncation_lines);
            continue;
        }

        if let Some(quoted) = line.trim().strip_prefix('>') {
            section.quoted_body = Some(quoted.trim().to_owned());
            continue;
        }

        if line.trim_start().starts_with("```") {
            in_code_block = !in_code_block;
            continue;
        }

        if in_code_block {
            if !section.body.is_empty() {
                section.body.push('\n');
            }
            section.body.push_str(line);
        }
    }

    if let Some(section) = current.take() {
        sections.push(section);
    }

    sections
}

fn parse_truncation_line(line: &str) -> Option<usize> {
    let trimmed = line.trim();
    let prefix = "[... truncated ";
    let suffix = " more line]";
    let plural_suffix = " more lines]";

    if let Some(number) = trimmed.strip_prefix(prefix).and_then(|rest| {
        rest.strip_suffix(suffix)
            .or_else(|| rest.strip_suffix(plural_suffix))
    }) {
        return number.parse::<usize>().ok();
    }

    None
}

fn parse_qmd_status(output: &str, collection_name: &str) -> StatusContract {
    let collection_uri = format!("qmd://{collection_name}/");

    StatusContract {
        has_collection: output.lines().any(|line| line.contains(&collection_uri)),
        collection_file_count: parse_collection_file_count(output, collection_name),
        has_index: output
            .lines()
            .any(|line| line.trim_start().starts_with("Index:")),
        has_models: output.lines().any(|line| line.trim() == "Models"),
        has_device: output.lines().any(|line| line.trim() == "Device"),
    }
}

fn parse_smart_query_status(output: &str, collection_name: &str) -> StatusContract {
    let collection_uri = format!("qmd://{collection_name}/");

    StatusContract {
        has_collection: output.lines().any(|line| line.contains(&collection_uri)),
        collection_file_count: parse_collection_file_count(output, collection_name),
        has_index: output.lines().any(|line| line.trim() == "Index"),
        has_models: output.lines().any(|line| line.trim() == "Models"),
        has_device: output.lines().any(|line| line.trim() == "Device"),
    }
}

fn parse_collection_file_count(output: &str, collection_name: &str) -> Option<usize> {
    let collection_uri = format!("qmd://{collection_name}/");
    let mut in_collection_block = false;

    for line in output.lines() {
        let trimmed = line.trim();

        if trimmed.contains(&collection_uri) {
            in_collection_block = true;
            continue;
        }

        if !in_collection_block {
            continue;
        }

        if !line.starts_with("  ") && !line.starts_with("    ") {
            break;
        }

        if let Some(rest) = trimmed.strip_prefix("Files:") {
            return rest
                .split_whitespace()
                .next()
                .and_then(|value| value.parse::<usize>().ok());
        }
    }

    None
}

fn normalize_output_lines(output: &str) -> Vec<String> {
    output
        .lines()
        .map(|line| line.trim_end().to_owned())
        .collect()
}

fn normalize_markdown_section_headings_to_relative_paths(
    sections: Vec<MarkdownSection>,
) -> Vec<MarkdownSection> {
    sections
        .into_iter()
        .map(|section| MarkdownSection {
            heading: normalize_qmd_uri_heading_to_relative_path(&section.heading),
            ..section
        })
        .collect()
}

fn normalize_qmd_uri_heading_to_relative_path(heading: &str) -> String {
    heading
        .strip_prefix("qmd://")
        .and_then(|rest| rest.split_once('/').map(|(_, relative_path)| relative_path))
        .unwrap_or(heading)
        .to_owned()
}

fn parse_qmd_vsearch_runtime_query_count(output: &str) -> Option<usize> {
    let start = output.find("Searching ")? + "Searching ".len();
    let digits = output[start..]
        .chars()
        .take_while(|character| character.is_ascii_digit())
        .collect::<String>();

    if digits.is_empty() {
        return None;
    }

    digits.parse::<usize>().ok()
}

fn parse_qmd_structured_query_count(output: &str) -> Option<usize> {
    parse_digits_after_marker(output, "Structured search:")
        .or_else(|| parse_digits_after_marker(output, "Searching "))
}

fn parse_qmd_expansion_prelude(output: &str) -> Vec<String> {
    output
        .lines()
        .filter_map(|line| {
            let trimmed = line.trim_start();
            trimmed
                .strip_prefix("├─ ")
                .or_else(|| trimmed.strip_prefix("└─ "))
                .map(str::to_owned)
        })
        .collect()
}

#[test]
fn revealed_typed_replay_query_filters_qmd_expand_steps() {
    let qmd = CommandCapture {
        success: true,
        exit_code: 0,
        stdout: "[]".to_owned(),
        stderr: "Structured search: 6 queries\n├─ expand: retrieval\n├─ lex: definition of retrieval\n├─ vec: definition of retrieval and its importance\n├─ hyde: understanding retrieval\n├─ vec: definition of retrieval and its importance\n└─ intent: compare retrieval systems\n"
            .to_owned(),
        raw_stdout: "[]\n".to_owned(),
        raw_stderr: "Structured search: 6 queries\n├─ expand: retrieval\n├─ lex: definition of retrieval\n├─ vec: definition of retrieval and its importance\n├─ hyde: understanding retrieval\n├─ vec: definition of retrieval and its importance\n└─ intent: compare retrieval systems\n"
            .to_owned(),
        command_argv_raw: vec!["qmd".to_owned(), "query".to_owned()],
        command_argv_effective: vec!["qmd".to_owned(), "query".to_owned()],
        command_argv: vec!["qmd".to_owned(), "query".to_owned()],
        command_binary: None,
        invocation_cwd: "/tmp/test".to_owned(),
        runtime_env: None,
        qmd_env: None,
    };

    assert_eq!(
        build_revealed_typed_replay_query_from_qmd_capture(&qmd),
        Some(
            "lex: definition of retrieval\nvec: definition of retrieval and its importance\nintent: compare retrieval systems"
                .to_owned()
        )
    );
}

#[test]
fn full_typed_replay_query_prefers_llm_cache_typed_plan_when_available() {
    let qmd = CommandCapture {
        success: true,
        exit_code: 0,
        stdout: "[]".to_owned(),
        stderr: "Structured search: 4 queries\n├─ expand: retrieval\n├─ lex: definition of retrieval\n└─ vec: definition of retrieval and its importance\n"
            .to_owned(),
        raw_stdout: "[]\n".to_owned(),
        raw_stderr: "Structured search: 4 queries\n├─ expand: retrieval\n├─ lex: definition of retrieval\n└─ vec: definition of retrieval and its importance\n"
            .to_owned(),
        command_argv_raw: vec!["qmd".to_owned(), "query".to_owned()],
        command_argv_effective: vec!["qmd".to_owned(), "query".to_owned()],
        command_argv: vec!["qmd".to_owned(), "query".to_owned()],
        command_binary: None,
        invocation_cwd: "/tmp/test".to_owned(),
        runtime_env: None,
        qmd_env: None,
    };
    let snapshot = QmdHarnessStateSnapshot {
        summary: json!({
            "sqlite": {
                "summary": {
                    "llm_cache_rows": [
                        {
                            "result_summary": {
                                "kind": "typed-query-plan",
                                "query_plan": [
                                    "lex: definition of retrieval",
                                    "vec: definition of retrieval and its importance",
                                    "hyde: understanding retrieval is essential for modern development"
                                ]
                            }
                        }
                    ]
                }
            }
        }),
        raw_config_text: None,
        normalized_config_text: None,
        parsed_config: None,
        normalized_parsed_config: None,
        sqlite_bytes: None,
    };

    assert_eq!(
        build_replay_query_from_qmd_capture_and_state(&qmd, &snapshot),
        Some((
            "lex: definition of retrieval\nvec: definition of retrieval and its importance\nhyde: understanding retrieval is essential for modern development"
                .to_owned(),
            "qmd-state-typed-plan".to_owned(),
        ))
    );
}

#[test]
fn replay_query_falls_back_to_revealed_typed_steps_when_llm_cache_plan_is_missing() {
    let qmd = CommandCapture {
        success: true,
        exit_code: 0,
        stdout: "[]".to_owned(),
        stderr: "Structured search: 4 queries\n├─ expand: retrieval\n├─ lex: definition of retrieval\n└─ vec: definition of retrieval and its importance\n"
            .to_owned(),
        raw_stdout: "[]\n".to_owned(),
        raw_stderr: "Structured search: 4 queries\n├─ expand: retrieval\n├─ lex: definition of retrieval\n└─ vec: definition of retrieval and its importance\n"
            .to_owned(),
        command_argv_raw: vec!["qmd".to_owned(), "query".to_owned()],
        command_argv_effective: vec!["qmd".to_owned(), "query".to_owned()],
        command_argv: vec!["qmd".to_owned(), "query".to_owned()],
        command_binary: None,
        invocation_cwd: "/tmp/test".to_owned(),
        runtime_env: None,
        qmd_env: None,
    };
    let snapshot = QmdHarnessStateSnapshot {
        summary: json!({"sqlite": {"summary": {"llm_cache_rows": []}}}),
        raw_config_text: None,
        normalized_config_text: None,
        parsed_config: None,
        normalized_parsed_config: None,
        sqlite_bytes: None,
    };

    assert_eq!(
        build_replay_query_from_qmd_capture_and_state(&qmd, &snapshot),
        Some((
            "lex: definition of retrieval\nvec: definition of retrieval and its importance"
                .to_owned(),
            "qmd-output-revealed-typed-query".to_owned(),
        ))
    );
}

#[test]
fn replay_query_falls_back_to_revealed_typed_steps_when_cached_hyde_plan_is_pathologically_long() {
    let qmd = CommandCapture {
        success: true,
        exit_code: 0,
        stdout: "[]".to_owned(),
        stderr: "Structured search: 4 queries\n├─ expand: retrieval\n├─ lex: definition of retrieval\n└─ vec: definition of retrieval and its importance\n"
            .to_owned(),
        raw_stdout: "[]\n".to_owned(),
        raw_stderr: "Structured search: 4 queries\n├─ expand: retrieval\n├─ lex: definition of retrieval\n└─ vec: definition of retrieval and its importance\n"
            .to_owned(),
        command_argv_raw: vec!["qmd".to_owned(), "query".to_owned()],
        command_argv_effective: vec!["qmd".to_owned(), "query".to_owned()],
        command_argv: vec!["qmd".to_owned(), "query".to_owned()],
        command_binary: None,
        invocation_cwd: "/tmp/test".to_owned(),
        runtime_env: None,
        qmd_env: None,
    };
    let pathological_hyde = format!("hyde: {}", "recommended. ".repeat(40));
    let snapshot = QmdHarnessStateSnapshot {
        summary: json!({
            "sqlite": {
                "summary": {
                    "llm_cache_rows": [
                        {
                            "result_summary": {
                                "kind": "typed-query-plan",
                                "query_plan": [
                                    "lex: definition of retrieval",
                                    "vec: definition of retrieval and its importance",
                                    pathological_hyde
                                ]
                            }
                        }
                    ]
                }
            }
        }),
        raw_config_text: None,
        normalized_config_text: None,
        parsed_config: None,
        normalized_parsed_config: None,
        sqlite_bytes: None,
    };

    assert_eq!(
        build_replay_query_from_qmd_capture_and_state(&qmd, &snapshot),
        Some((
            "lex: definition of retrieval\nvec: definition of retrieval and its importance"
                .to_owned(),
            "qmd-output-revealed-typed-query".to_owned(),
        ))
    );
}

#[test]
fn command_capture_artifact_records_invocation_context() -> Result<(), String> {
    let artifact_dir = tempfile::tempdir().map_err(|error| error.to_string())?;
    let capture = CommandCapture {
        success: true,
        exit_code: 0,
        stdout: "[]".to_owned(),
        stderr: "Structured search: 1 queries".to_owned(),
        raw_stdout: "[]\n".to_owned(),
        raw_stderr: "Structured search: 1 queries\n".to_owned(),
        command_argv_raw: vec!["qmd".to_owned(), "query".to_owned(), "retrieval".to_owned()],
        command_argv_effective: vec!["qmd".to_owned(), "query".to_owned(), "retrieval".to_owned()],
        command_argv: vec!["qmd".to_owned(), "query".to_owned(), "retrieval".to_owned()],
        command_binary: Some(json!({
            "program": "qmd",
            "resolved_path": "/usr/local/bin/qmd",
            "sha256": "deadbeef",
        })),
        invocation_cwd: "/tmp/qmd-run".to_owned(),
        runtime_env: Some(json!({
            "PATH": "/usr/local/bin:/usr/bin",
            "PWD": "/tmp/qmd-run",
            "HOME": "/tmp/qmd-run/qmd-home",
            "XDG_CACHE_HOME": "/tmp/qmd-run/qmd-home/.cache",
            "LANG": "C.UTF-8",
            "QMD_GENERATE_MODEL": "hf:test/qmd-query-expansion.gguf",
            "STDIN_CONTEXT": "null",
            "STDOUT_CONTEXT": "pipe",
            "STDERR_CONTEXT": "pipe",
        })),
        qmd_env: Some(json!({
            "home": "/tmp/qmd-run/qmd-home",
            "shared_models_source": "/home/test/.cache/qmd/models",
            "shared_models_env": "/home/test/.cache/qmd/models",
        })),
    };

    write_command_capture_artifact(artifact_dir.path(), "qmd", &capture)?;

    let summary: Value = serde_json::from_str(
        &fs::read_to_string(artifact_dir.path().join("qmd/summary.json"))
            .map_err(|error| error.to_string())?,
    )
    .map_err(|error| error.to_string())?;

    assert_eq!(
        summary.get("command_argv").and_then(Value::as_array),
        Some(&vec![json!("qmd"), json!("query"), json!("retrieval")])
    );
    assert_eq!(
        summary.get("command_argv_raw").and_then(Value::as_array),
        Some(&vec![json!("qmd"), json!("query"), json!("retrieval")])
    );
    assert_eq!(
        summary
            .get("command_argv_effective")
            .and_then(Value::as_array),
        Some(&vec![json!("qmd"), json!("query"), json!("retrieval")])
    );
    assert_eq!(
        summary.get("invocation_cwd").and_then(Value::as_str),
        Some("/tmp/qmd-run")
    );
    assert_eq!(
        summary
            .get("command_binary")
            .and_then(Value::as_object)
            .and_then(|binary| binary.get("resolved_path"))
            .and_then(Value::as_str),
        Some("/usr/local/bin/qmd")
    );
    assert_eq!(
        summary
            .get("runtime_env")
            .and_then(Value::as_object)
            .and_then(|env| env.get("LANG"))
            .and_then(Value::as_str),
        Some("C.UTF-8")
    );
    assert_eq!(
        summary
            .get("runtime_env")
            .and_then(Value::as_object)
            .and_then(|env| env.get("PWD"))
            .and_then(Value::as_str),
        Some("/tmp/qmd-run")
    );
    assert_eq!(
        summary
            .get("runtime_env")
            .and_then(Value::as_object)
            .and_then(|env| env.get("XDG_CACHE_HOME"))
            .and_then(Value::as_str),
        Some("/tmp/qmd-run/qmd-home/.cache")
    );
    assert_eq!(
        summary
            .get("runtime_env")
            .and_then(Value::as_object)
            .and_then(|env| env.get("STDOUT_CONTEXT"))
            .and_then(Value::as_str),
        Some("pipe")
    );
    assert_eq!(
        summary
            .get("runtime_env")
            .and_then(Value::as_object)
            .and_then(|env| env.get("QMD_GENERATE_MODEL"))
            .and_then(Value::as_str),
        Some("hf:test/qmd-query-expansion.gguf")
    );
    assert_eq!(
        summary
            .get("qmd_env")
            .and_then(Value::as_object)
            .and_then(|env| env.get("shared_models_source"))
            .and_then(Value::as_str),
        Some("/home/test/.cache/qmd/models")
    );
    assert_eq!(
        summary
            .get("qmd_env")
            .and_then(Value::as_object)
            .and_then(|env| env.get("shared_models_env"))
            .and_then(Value::as_str),
        Some("/home/test/.cache/qmd/models")
    );

    Ok(())
}

#[test]
fn summarize_output_capture_runtime_env_records_stdio_context() {
    let summary = summarize_output_capture_runtime_env().expect("runtime env summary");

    assert_eq!(
        summary.get("STDIN_CONTEXT").and_then(Value::as_str),
        Some("null")
    );
    assert_eq!(
        summary.get("STDOUT_CONTEXT").and_then(Value::as_str),
        Some("pipe")
    );
    assert_eq!(
        summary.get("STDERR_CONTEXT").and_then(Value::as_str),
        Some("pipe")
    );
}

#[test]
fn summarize_output_capture_runtime_env_for_child_prefers_effective_child_overrides() {
    let child_cwd = Path::new("/tmp/child-workdir");
    let summary = summarize_output_capture_runtime_env_for_child(
        [("STDIN_CONTEXT", "null")],
        child_cwd,
        &[
            ("PWD", OsString::from("/tmp/ignored-parent-pwd")),
            ("HOME", OsString::from("/tmp/child-home")),
            ("XDG_CACHE_HOME", OsString::from("/tmp/child-home/.cache")),
        ],
    )
    .expect("runtime env summary");

    assert_eq!(
        summary.get("PWD").and_then(Value::as_str),
        Some("/tmp/ignored-parent-pwd")
    );
    assert_eq!(
        summary.get("HOME").and_then(Value::as_str),
        Some("/tmp/child-home")
    );
    assert_eq!(
        summary.get("XDG_CACHE_HOME").and_then(Value::as_str),
        Some("/tmp/child-home/.cache")
    );
    assert_eq!(
        summary.get("STDIN_CONTEXT").and_then(Value::as_str),
        Some("null")
    );
}

#[test]
fn summarize_runtime_env_with_stdio_context_records_qmd_runtime_overrides() {
    let runtime_env = BTreeMap::from([
        ("PWD", OsString::from("/tmp/qmd-workdir")),
        ("HOME", OsString::from("/tmp/qmd-home")),
        ("XDG_CONFIG_HOME", OsString::from("/tmp/qmd-home/.config")),
        (
            "XDG_DATA_HOME",
            OsString::from("/tmp/qmd-home/.local/share"),
        ),
        (
            "XDG_STATE_HOME",
            OsString::from("/tmp/qmd-home/.local/state"),
        ),
        ("XDG_CACHE_HOME", OsString::from("/tmp/qmd-home/.cache")),
        ("INDEX_PATH", OsString::from("/tmp/qmd/index.sqlite")),
        ("WSL_DISTRO_NAME", OsString::from("Ubuntu-24.04")),
        ("WSL_INTEROP", OsString::from("/run/WSL/123_interop")),
        (
            "QMD_CONFIG_DIR",
            OsString::from("/tmp/qmd-home/.config/qmd"),
        ),
        ("QMD_EXPAND_CONTEXT_SIZE", OsString::from("16384")),
        (
            "QMD_GENERATE_MODEL",
            OsString::from("hf:test/qmd-query-expansion.gguf"),
        ),
        ("QMD_LLAMA_GPU", OsString::from("off")),
    ]);
    let summary =
        summarize_runtime_env_with_stdio_context_from_lookup([("STDIN_CONTEXT", "null")], |key| {
            runtime_env.get(key).cloned()
        })
        .expect("runtime env summary");

    assert_eq!(
        summary.get("PWD").and_then(Value::as_str),
        Some("/tmp/qmd-workdir")
    );
    assert_eq!(
        summary.get("HOME").and_then(Value::as_str),
        Some("/tmp/qmd-home")
    );
    assert_eq!(
        summary.get("XDG_CONFIG_HOME").and_then(Value::as_str),
        Some("/tmp/qmd-home/.config")
    );
    assert_eq!(
        summary.get("XDG_DATA_HOME").and_then(Value::as_str),
        Some("/tmp/qmd-home/.local/share")
    );
    assert_eq!(
        summary.get("XDG_STATE_HOME").and_then(Value::as_str),
        Some("/tmp/qmd-home/.local/state")
    );
    assert_eq!(
        summary.get("XDG_CACHE_HOME").and_then(Value::as_str),
        Some("/tmp/qmd-home/.cache")
    );
    assert_eq!(
        summary.get("INDEX_PATH").and_then(Value::as_str),
        Some("/tmp/qmd/index.sqlite")
    );
    assert_eq!(
        summary.get("WSL_DISTRO_NAME").and_then(Value::as_str),
        Some("Ubuntu-24.04")
    );
    assert_eq!(
        summary.get("WSL_INTEROP").and_then(Value::as_str),
        Some("/run/WSL/123_interop")
    );
    assert_eq!(
        summary.get("QMD_CONFIG_DIR").and_then(Value::as_str),
        Some("/tmp/qmd-home/.config/qmd")
    );
    assert_eq!(
        summary
            .get("QMD_EXPAND_CONTEXT_SIZE")
            .and_then(Value::as_str),
        Some("16384")
    );
    assert_eq!(
        summary.get("QMD_GENERATE_MODEL").and_then(Value::as_str),
        Some("hf:test/qmd-query-expansion.gguf")
    );
    assert_eq!(
        summary.get("QMD_LLAMA_GPU").and_then(Value::as_str),
        Some("off")
    );
}

#[test]
fn configure_qmd_invocation_context_sets_current_dir_and_pwd() -> Result<(), String> {
    let sandbox = tempfile::tempdir().map_err(|error| error.to_string())?;
    let mut command = Command::new("qmd");

    configure_qmd_invocation_context(&mut command, sandbox.path());

    assert_eq!(command.get_current_dir(), Some(sandbox.path()));
    let pwd_value = command
        .get_envs()
        .find_map(|(key, value)| (key == OsStr::new("PWD")).then_some(value))
        .flatten()
        .ok_or_else(|| "missing PWD override".to_owned())?;
    assert_eq!(pwd_value, sandbox.path().as_os_str());

    Ok(())
}

#[test]
fn summarize_qmd_harness_env_records_pwd() -> Result<(), String> {
    let harness = HarnessWorkspace::setup()?;
    let summary = summarize_qmd_harness_env(&harness);
    let expected_pwd = harness.path().display().to_string();

    assert_eq!(
        summary.get("pwd").and_then(Value::as_str),
        Some(expected_pwd.as_str())
    );

    Ok(())
}

#[test]
fn summarize_qmd_harness_env_records_shared_models_env() -> Result<(), String> {
    let harness = HarnessWorkspace::setup()?;
    let summary = summarize_qmd_harness_env(&harness);
    let shared_models_env = summary.get("shared_models_env").and_then(Value::as_str);

    match shared_qmd_models_dir() {
        Some(path) => {
            let expected = path.display().to_string();
            assert_eq!(shared_models_env, Some(expected.as_str()));
        }
        None => assert!(shared_models_env.is_none()),
    }

    Ok(())
}

#[test]
fn configure_qmd_command_sets_shared_models_env_when_available() -> Result<(), String> {
    let harness = HarnessWorkspace::setup()?;
    let mut command = Command::new("qmd");
    harness.configure_qmd_command(&mut command);

    let shared_models_env = command
        .get_envs()
        .find_map(|(key, value)| (key == OsStr::new("SHARED_QMD_MODELS_DIR")).then_some(value))
        .flatten();

    match shared_qmd_models_dir() {
        Some(path) => assert_eq!(shared_models_env, Some(path.as_os_str())),
        None => assert!(shared_models_env.is_none()),
    }

    Ok(())
}

#[test]
fn capture_command_binary_summary_records_launcher_targets() -> Result<(), String> {
    let sandbox = tempfile::tempdir().map_err(|error| error.to_string())?;
    let node_path = sandbox.path().join("node");
    let cli_path = sandbox.path().join("qmd.js");
    let wrapper_path = sandbox.path().join("qmd-wrapper.sh");

    fs::write(&node_path, b"node-binary").map_err(|error| error.to_string())?;
    fs::write(&cli_path, b"console.log('qmd');\n").map_err(|error| error.to_string())?;
    fs::write(
        &wrapper_path,
        format!(
            "#!/bin/sh\nexec {} {} \"$@\"\n",
            node_path.display(),
            cli_path.display()
        ),
    )
    .map_err(|error| error.to_string())?;

    let summary = capture_command_binary_summary(&wrapper_path.display().to_string())
        .ok_or_else(|| "expected wrapper summary".to_owned())?;
    let launcher_targets = summary
        .get("launcher_targets")
        .and_then(Value::as_array)
        .ok_or_else(|| "missing launcher_targets".to_owned())?;
    let node_path_text = node_path.display().to_string();
    let cli_path_text = cli_path.display().to_string();

    assert!(launcher_targets.iter().any(|entry| {
        entry.get("path").and_then(Value::as_str) == Some(node_path_text.as_str())
    }));
    assert!(launcher_targets.iter().any(|entry| {
        entry.get("path").and_then(Value::as_str) == Some(cli_path_text.as_str())
            && entry.get("sha256").and_then(Value::as_str).is_some()
    }));

    Ok(())
}

#[test]
fn capture_command_binary_summary_records_launcher_target_package_roots() -> Result<(), String> {
    let sandbox = tempfile::tempdir().map_err(|error| error.to_string())?;
    let node_path = sandbox.path().join("node");
    let package_root = sandbox.path().join("node_modules/@tobilu/qmd");
    let cli_path = package_root.join("dist/cli/qmd.js");
    let llm_path = package_root.join("dist/llm.js");
    let prompt_path = package_root.join("dist/prompts/default.txt");
    let dependency_root = sandbox.path().join("node_modules/node-llama-cpp");
    let dependency_main_path = dependency_root.join("dist/index.js");
    let wrapper_path = sandbox.path().join("qmd-wrapper.sh");

    fs::create_dir_all(
        cli_path
            .parent()
            .ok_or_else(|| "missing cli parent".to_owned())?,
    )
    .map_err(|error| error.to_string())?;
    fs::create_dir_all(
        prompt_path
            .parent()
            .ok_or_else(|| "missing prompt parent".to_owned())?,
    )
    .map_err(|error| error.to_string())?;
    fs::create_dir_all(
        dependency_main_path
            .parent()
            .ok_or_else(|| "missing dependency parent".to_owned())?,
    )
    .map_err(|error| error.to_string())?;
    fs::write(&node_path, b"node-binary").map_err(|error| error.to_string())?;
    fs::write(
        package_root.join("package.json"),
        r#"{"name":"@tobilu/qmd","version":"1.2.3","dependencies":{"node-llama-cpp":"3.18.1"},"optionalDependencies":{"sqlite-vec-linux-x64":"0.1.9"}}"#,
    )
    .map_err(|error| error.to_string())?;
    fs::write(
        dependency_root.join("package.json"),
        r#"{"name":"node-llama-cpp","version":"3.18.1"}"#,
    )
    .map_err(|error| error.to_string())?;
    fs::write(&cli_path, b"console.log('qmd');\n").map_err(|error| error.to_string())?;
    fs::write(
        &llm_path,
        r#"const DEFAULT_EXPAND_CONTEXT_SIZE = 2048;
export class LlamaCpp {
    _ciMode = !!process.env.CI;
    async expandQuery(query, options = {}) {
        const prompt = intent
            ? `/no_think Expand this search query: ${query}\nQuery intent: ${intent}`
            : `/no_think Expand this search query: ${query}`;
        // Create a bounded context for expansion to prevent large default VRAM allocations.
        const result = await session.prompt(prompt, {
            maxTokens: 600,
            temperature: 0.7,
            topK: 20,
            topP: 0.8,
            repeatPenalty: {
                lastTokens: 64,
                presencePenalty: 0.5,
            },
        });
        return result;
    }
}
const envValue = process.env.QMD_EXPAND_CONTEXT_SIZE?.trim();
"#,
    )
    .map_err(|error| error.to_string())?;
    fs::write(&prompt_path, b"expand prompt").map_err(|error| error.to_string())?;
    fs::write(&dependency_main_path, b"export const llama = true;\n")
        .map_err(|error| error.to_string())?;
    fs::write(
        &wrapper_path,
        format!(
            "#!/bin/sh\nexec {} {} \"$@\"\n",
            node_path.display(),
            cli_path.display()
        ),
    )
    .map_err(|error| error.to_string())?;

    let summary = capture_command_binary_summary(&wrapper_path.display().to_string())
        .ok_or_else(|| "expected wrapper summary".to_owned())?;
    let package_roots = summary
        .get("package_roots")
        .and_then(Value::as_array)
        .ok_or_else(|| "missing package_roots".to_owned())?;
    let package_summary = package_roots
        .iter()
        .find(|entry| {
            entry.get("root_path").and_then(Value::as_str)
                == Some(package_root.display().to_string().as_str())
        })
        .ok_or_else(|| "missing qmd package root".to_owned())?;

    assert_eq!(
        package_summary.get("package_name").and_then(Value::as_str),
        Some("@tobilu/qmd")
    );
    assert_eq!(
        package_summary
            .get("package_version")
            .and_then(Value::as_str),
        Some("1.2.3")
    );
    let manifest = package_summary
        .get("manifest")
        .and_then(Value::as_array)
        .ok_or_else(|| "missing package manifest".to_owned())?;
    assert!(manifest.iter().any(|entry| {
        entry.get("path").and_then(Value::as_str) == Some("package.json")
            && entry.get("sha256").and_then(Value::as_str).is_some()
    }));
    assert!(manifest.iter().any(|entry| {
        entry.get("path").and_then(Value::as_str) == Some("dist/cli/qmd.js")
            && entry.get("sha256").and_then(Value::as_str).is_some()
    }));
    assert!(manifest.iter().any(|entry| {
        entry.get("path").and_then(Value::as_str) == Some("dist/llm.js")
            && entry.get("sha256").and_then(Value::as_str).is_some()
    }));
    assert!(manifest.iter().any(|entry| {
        entry.get("path").and_then(Value::as_str) == Some("dist/prompts/default.txt")
            && entry.get("sha256").and_then(Value::as_str).is_some()
    }));

    let qmd_expand_contract = summary
        .get("qmd_expand_contract")
        .and_then(Value::as_object)
        .ok_or_else(|| "missing qmd_expand_contract".to_owned())?;
    assert_eq!(
        qmd_expand_contract
            .get("default_expand_context_size")
            .and_then(Value::as_u64),
        Some(2048)
    );
    assert_eq!(
        qmd_expand_contract
            .get("expand_context_size_env")
            .and_then(Value::as_str),
        Some("QMD_EXPAND_CONTEXT_SIZE")
    );
    assert_eq!(
        qmd_expand_contract
            .get("ci_env_guard")
            .and_then(Value::as_str),
        Some("CI")
    );
    assert_eq!(
        qmd_expand_contract.get("path").and_then(Value::as_str),
        Some(llm_path.display().to_string().as_str())
    );
    let prompt_templates = qmd_expand_contract
        .get("prompt_templates")
        .and_then(Value::as_object)
        .ok_or_else(|| "missing prompt_templates".to_owned())?;
    assert_eq!(
        prompt_templates.get("with_intent").and_then(Value::as_str),
        Some("/no_think Expand this search query: ${query}\\nQuery intent: ${intent}")
    );
    assert_eq!(
        prompt_templates
            .get("without_intent")
            .and_then(Value::as_str),
        Some("/no_think Expand this search query: ${query}")
    );
    let sampling = qmd_expand_contract
        .get("sampling")
        .and_then(Value::as_object)
        .ok_or_else(|| "missing sampling".to_owned())?;
    assert_eq!(
        sampling.get("max_tokens").and_then(Value::as_u64),
        Some(600)
    );
    assert_eq!(sampling.get("top_k").and_then(Value::as_u64), Some(20));
    assert_eq!(
        sampling.get("temperature").and_then(Value::as_f64),
        Some(0.7)
    );
    assert_eq!(sampling.get("top_p").and_then(Value::as_f64), Some(0.8));
    assert_eq!(
        sampling
            .get("repeat_penalty_last_tokens")
            .and_then(Value::as_u64),
        Some(64)
    );
    assert_eq!(
        sampling.get("presence_penalty").and_then(Value::as_f64),
        Some(0.5)
    );
    assert_eq!(
        sampling.get("explicit_seed").and_then(Value::as_bool),
        Some(false)
    );

    let dependency_packages = package_summary
        .get("dependency_packages")
        .and_then(Value::as_array)
        .ok_or_else(|| "missing dependency_packages".to_owned())?;
    let node_llama_cpp = dependency_packages
        .iter()
        .find(|entry| {
            entry.get("dependency_name").and_then(Value::as_str) == Some("node-llama-cpp")
        })
        .ok_or_else(|| "missing node-llama-cpp dependency summary".to_owned())?;
    assert_eq!(
        node_llama_cpp
            .get("dependency_group")
            .and_then(Value::as_str),
        Some("dependencies")
    );
    assert_eq!(
        node_llama_cpp
            .get("requested_version")
            .and_then(Value::as_str),
        Some("3.18.1")
    );
    assert_eq!(
        node_llama_cpp.get("resolved").and_then(Value::as_bool),
        Some(true)
    );
    assert_eq!(
        node_llama_cpp
            .get("package_version")
            .and_then(Value::as_str),
        Some("3.18.1")
    );
    assert!(
        node_llama_cpp
            .get("manifest_preview_paths")
            .and_then(Value::as_array)
            .is_some_and(|entries| entries
                .iter()
                .any(|entry| entry.as_str() == Some("dist/index.js")))
    );

    let missing_optional = dependency_packages
        .iter()
        .find(|entry| {
            entry.get("dependency_name").and_then(Value::as_str) == Some("sqlite-vec-linux-x64")
        })
        .ok_or_else(|| "missing unresolved optional dependency summary".to_owned())?;
    assert_eq!(
        missing_optional
            .get("dependency_group")
            .and_then(Value::as_str),
        Some("optionalDependencies")
    );
    assert_eq!(
        missing_optional.get("resolved").and_then(Value::as_bool),
        Some(false)
    );

    Ok(())
}

#[test]
fn summarize_qmd_expand_contract_from_text_extracts_sampling_without_seed() {
    let summary = summarize_qmd_expand_contract_from_text(
        r#"const DEFAULT_EXPAND_CONTEXT_SIZE = 2048;
export class LlamaCpp {
    _ciMode = !!process.env.CI;
    async expandQuery(query, options = {}) {
        const prompt = intent
            ? `/no_think Expand this search query: ${query}\nQuery intent: ${intent}`
            : `/no_think Expand this search query: ${query}`;
        // Create a bounded context for expansion to prevent large default VRAM allocations.
        const result = await session.prompt(prompt, {
            maxTokens: 600,
            temperature: 0.7,
            topK: 20,
            topP: 0.8,
            repeatPenalty: {
                lastTokens: 64,
                presencePenalty: 0.5,
            },
        });
        return result;
    }
}
const envValue = process.env.QMD_EXPAND_CONTEXT_SIZE?.trim();
"#,
    )
    .expect("expand contract summary");

    assert_eq!(
        summary
            .get("default_expand_context_size")
            .and_then(Value::as_u64),
        Some(2048)
    );
    assert_eq!(
        summary
            .get("expand_context_size_env")
            .and_then(Value::as_str),
        Some("QMD_EXPAND_CONTEXT_SIZE")
    );
    assert_eq!(
        summary.get("ci_env_guard").and_then(Value::as_str),
        Some("CI")
    );
    let sampling = summary
        .get("sampling")
        .and_then(Value::as_object)
        .expect("sampling summary");
    assert_eq!(
        sampling.get("explicit_seed").and_then(Value::as_bool),
        Some(false)
    );
    assert_eq!(
        sampling.get("temperature").and_then(Value::as_f64),
        Some(0.7)
    );
}

#[test]
fn summarize_models_path_records_symlink_target_entries() -> Result<(), String> {
    let workspace_dir = tempfile::tempdir().map_err(|error| error.to_string())?;
    let qmd_home = workspace_dir.path().join("qmd-home");
    fs::create_dir_all(qmd_home.join(".cache/qmd")).map_err(|error| error.to_string())?;
    let harness = HarnessWorkspace {
        dir: workspace_dir,
        collection_name: "sq-fixtures-side-by-side-test".to_owned(),
        qmd_env_root: qmd_home,
    };

    let shared_models_dir = tempfile::tempdir().map_err(|error| error.to_string())?;
    fs::write(shared_models_dir.path().join("alpha.gguf"), "alpha")
        .map_err(|error| error.to_string())?;
    fs::create_dir_all(shared_models_dir.path().join("prompts"))
        .map_err(|error| error.to_string())?;
    fs::write(
        shared_models_dir.path().join("prompts/bootstrap.txt"),
        "bootstrap prompt",
    )
    .map_err(|error| error.to_string())?;
    fs::write(shared_models_dir.path().join("beta.gguf"), "beta")
        .map_err(|error| error.to_string())?;

    let models_path = harness.qmd_cache_home().join("qmd/models");
    create_directory_symlink(shared_models_dir.path(), &models_path)
        .map_err(|error| error.to_string())?;

    let summary = summarize_models_path(&models_path, &harness)?;

    assert_eq!(summary.get("kind").and_then(Value::as_str), Some("symlink"));
    assert_eq!(
        summary.get("entries").and_then(Value::as_array),
        Some(&vec![
            json!({
                "path": "alpha.gguf",
                "kind": "file",
                "size": 5,
                "sha256": sha256_hex(b"alpha"),
            }),
            json!({
                "path": "beta.gguf",
                "kind": "file",
                "size": 4,
                "sha256": sha256_hex(b"beta"),
            }),
            json!({
                "path": "prompts",
                "kind": "dir",
            }),
            json!({
                "path": "prompts/bootstrap.txt",
                "kind": "file",
                "size": 16,
                "sha256": sha256_hex(b"bootstrap prompt"),
            }),
        ])
    );

    Ok(())
}

fn parse_digits_after_marker(output: &str, marker: &str) -> Option<usize> {
    let start = output.find(marker)? + marker.len();
    let digits = output[start..]
        .trim_start()
        .chars()
        .take_while(|character| character.is_ascii_digit())
        .collect::<String>();

    if digits.is_empty() {
        return None;
    }

    digits.parse::<usize>().ok()
}

fn strip_qmd_vsearch_runtime_prelude(output: &str) -> String {
    let lines = output.lines().collect::<Vec<_>>();
    let Some(start_index) = lines
        .iter()
        .position(|line| line.starts_with("Searching ") && line.contains("vector quer"))
        .map(|index| index + 1)
    else {
        return output.trim().to_owned();
    };

    lines[start_index..].join("\n").trim().to_owned()
}

fn strip_qmd_json_runtime_prelude(output: &str) -> String {
    let lines = output.lines().collect::<Vec<_>>();
    let Some(start_index) = lines.iter().position(|line| {
        let trimmed = line.trim_start();
        trimmed.starts_with('[') || trimmed.starts_with('{')
    }) else {
        return output.trim().to_owned();
    };

    lines[start_index..].join("\n").trim().to_owned()
}

fn parse_search_files_output(output: &str) -> Result<Vec<SearchFilesContract>, String> {
    normalize_output_lines(output)
        .into_iter()
        .filter(|line| !line.is_empty())
        .map(|line| {
            let mut parts = line.splitn(3, ',');
            let docid = parts
                .next()
                .ok_or_else(|| format!("missing search files docid row: {line}"))?;
            let _score = parts
                .next()
                .ok_or_else(|| format!("missing search files score row: {line}"))?;
            let path = parts
                .next()
                .ok_or_else(|| format!("missing search files path row: {line}"))?;

            Ok(SearchFilesContract {
                docid: docid.to_owned(),
                path: path.to_owned(),
            })
        })
        .collect()
}

fn parse_search_csv_output(output: &str) -> Result<Vec<SearchCsvContract>, String> {
    let mut reader = csv::ReaderBuilder::new()
        .has_headers(true)
        .from_reader(output.as_bytes());

    reader
        .records()
        .map(|record| {
            let record = record.map_err(|error| error.to_string())?;
            if record.len() != 7 {
                return Err(format!(
                    "expected 7 search CSV columns, got {} in record {:?}",
                    record.len(),
                    record
                ));
            }

            let line = record[5]
                .parse::<usize>()
                .map_err(|error| format!("failed to parse CSV line `{}`: {error}", &record[5]))?;

            Ok(SearchCsvContract {
                docid: record[0].to_owned(),
                path: record[2].to_owned(),
                title: record[3].to_owned(),
                line,
                snippet: record[6].to_owned(),
            })
        })
        .collect()
}

fn parse_search_score_percents(output: &str) -> Result<Vec<u8>, String> {
    output
        .lines()
        .filter(|line| line.trim_start().starts_with("Score:"))
        .map(|line| {
            let trimmed = line.trim();
            let percent_text = trimmed
                .strip_prefix("Score:")
                .ok_or_else(|| format!("search score line is missing prefix: {trimmed}"))?
                .trim()
                .split('%')
                .next()
                .ok_or_else(|| format!("search score line is missing percent value: {trimmed}"))?
                .trim();

            percent_text.parse::<u8>().map_err(|error| {
                format!("failed to parse search score percent `{percent_text}`: {error}")
            })
        })
        .collect()
}

fn parse_search_default_output(output: &str) -> Result<Vec<SearchDefaultOutputContract>, String> {
    let lines = output.lines().collect::<Vec<_>>();
    let mut index = 0;
    let mut hits = Vec::new();

    while index < lines.len() {
        while index < lines.len() && lines[index].trim().is_empty() {
            index += 1;
        }

        if index >= lines.len() {
            break;
        }

        if !looks_like_search_default_header(&lines, index) {
            return Err(format!(
                "unexpected search default output line `{}` at index {index}",
                lines[index]
            ));
        }

        let header = lines[index].trim_end();
        index += 1;

        let (location, docid) = header
            .rsplit_once(' ')
            .ok_or_else(|| format!("search default output header missing docid: {header}"))?;

        let mut title = None;
        if index < lines.len() && lines[index].trim_start().starts_with("Title:") {
            title = Some(
                lines[index]
                    .trim()
                    .strip_prefix("Title:")
                    .ok_or_else(|| format!("search title line missing prefix: {}", lines[index]))?
                    .trim()
                    .to_owned(),
            );
            index += 1;
        }

        if index >= lines.len() || !lines[index].trim_start().starts_with("Score:") {
            return Err(format!(
                "search default output missing score line after header `{header}`"
            ));
        }
        index += 1;

        while index < lines.len() && lines[index].trim().is_empty() {
            index += 1;
        }

        if index < lines.len() && lines[index].trim_start().starts_with("@@") {
            index += 1;
        }

        while index < lines.len() && lines[index].trim().is_empty() {
            index += 1;
        }

        let snippet_start = index;
        while index < lines.len() {
            if looks_like_search_default_header(&lines, index) {
                break;
            }
            index += 1;
        }

        let mut snippet_lines = lines[snippet_start..index]
            .iter()
            .map(|line| line.to_string())
            .collect::<Vec<_>>();

        while snippet_lines
            .last()
            .is_some_and(|line| line.trim().is_empty())
        {
            snippet_lines.pop();
        }

        hits.push(SearchDefaultOutputContract {
            location: location.to_owned(),
            docid: docid.to_owned(),
            title,
            snippet: snippet_lines.join("\n"),
        });
    }

    Ok(hits)
}

fn looks_like_search_default_header(lines: &[&str], index: usize) -> bool {
    let Some(line) = lines.get(index).map(|line| line.trim_end()) else {
        return false;
    };

    if line.is_empty() {
        return false;
    }

    let Some((location, docid)) = line.rsplit_once(' ') else {
        return false;
    };

    if !docid.starts_with('#') || !location.contains(':') {
        return false;
    }

    let mut next_index = index + 1;
    while let Some(next_line) = lines.get(next_index) {
        if next_line.trim().is_empty() {
            next_index += 1;
            continue;
        }

        return next_line.trim_start().starts_with("Title:")
            || next_line.trim_start().starts_with("Score:");
    }

    false
}

fn parse_smart_query_search(output: &str) -> Result<SearchContract, String> {
    parse_smart_query_search_hits(output)?
        .into_iter()
        .next()
        .ok_or_else(|| "smart-query search returned no hits".to_owned())
        .map(|hit| SearchContract {
            docid: hit.docid,
            path: hit.path,
            title: hit.title,
            snippet: hit.snippet,
        })
}

fn parse_qmd_search(output: &str) -> Result<SearchContract, String> {
    parse_qmd_search_hits(output)?
        .into_iter()
        .next()
        .ok_or_else(|| "qmd search returned no hits".to_owned())
        .map(|hit| SearchContract {
            docid: hit.docid,
            path: hit.path,
            title: hit.title,
            snippet: hit.snippet,
        })
}

fn parse_smart_query_search_hits(output: &str) -> Result<Vec<SearchHitKeyContract>, String> {
    let mut contracts = parse_smart_query_search_hits_in_order(output)?;
    contracts.sort_by(|left, right| left.path.cmp(&right.path));
    Ok(contracts)
}

fn parse_smart_query_search_hits_in_order(
    output: &str,
) -> Result<Vec<SearchHitKeyContract>, String> {
    let value = serde_json::from_str::<Value>(output).map_err(|error| error.to_string())?;
    let hits = value
        .as_array()
        .ok_or_else(|| "smart-query search output is not a JSON array".to_owned())?;

    hits.iter()
        .map(parse_smart_query_search_hit)
        .collect::<Result<Vec<_>, _>>()
}

fn parse_qmd_search_hits(output: &str) -> Result<Vec<SearchHitKeyContract>, String> {
    let mut contracts = parse_qmd_search_hits_in_order(output)?;
    contracts.sort_by(|left, right| left.path.cmp(&right.path));
    Ok(contracts)
}

fn parse_qmd_search_hits_in_order(output: &str) -> Result<Vec<SearchHitKeyContract>, String> {
    let value = serde_json::from_str::<Value>(&strip_qmd_json_runtime_prelude(output))
        .map_err(|error| error.to_string())?;
    let hits = value
        .as_array()
        .ok_or_else(|| "qmd search output is not a JSON array".to_owned())?;

    hits.iter()
        .map(parse_qmd_search_hit)
        .collect::<Result<Vec<_>, _>>()
}

fn parse_smart_query_search_scores(output: &str) -> Result<Vec<SearchScoreContract>, String> {
    let value = serde_json::from_str::<Value>(output).map_err(|error| error.to_string())?;
    let hits = value
        .as_array()
        .ok_or_else(|| "smart-query search output is not a JSON array".to_owned())?;

    hits.iter()
        .map(|hit| {
            Ok(SearchScoreContract {
                score: hit
                    .get("score")
                    .and_then(Value::as_f64)
                    .ok_or_else(|| "smart-query search hit is missing score".to_owned())?
                    as f32,
            })
        })
        .collect()
}

fn parse_qmd_search_scores(output: &str) -> Result<Vec<SearchScoreContract>, String> {
    let value = serde_json::from_str::<Value>(&strip_qmd_json_runtime_prelude(output))
        .map_err(|error| error.to_string())?;
    let hits = value
        .as_array()
        .ok_or_else(|| "qmd search output is not a JSON array".to_owned())?;

    hits.iter()
        .map(|hit| {
            Ok(SearchScoreContract {
                score: hit
                    .get("score")
                    .and_then(Value::as_f64)
                    .ok_or_else(|| "qmd search hit is missing score".to_owned())?
                    as f32,
            })
        })
        .collect()
}

fn parse_smart_query_search_hit(hit: &Value) -> Result<SearchHitKeyContract, String> {
    let docid = hit.get("docid").and_then(Value::as_str).map(str::to_owned);
    let path = hit
        .get("file")
        .and_then(Value::as_str)
        .or_else(|| {
            hit.get("source")
                .and_then(|source| source.get("path"))
                .and_then(Value::as_str)
        })
        .ok_or_else(|| "smart-query search hit is missing file/source.path".to_owned())?
        .to_owned();
    let title = hit.get("title").and_then(Value::as_str).map(str::to_owned);
    let snippet = hit
        .get("snippet")
        .and_then(Value::as_str)
        .ok_or_else(|| "smart-query search hit is missing snippet".to_owned())?
        .to_owned();

    Ok(SearchHitKeyContract {
        docid,
        path,
        title,
        snippet,
    })
}

fn parse_qmd_search_hit(hit: &Value) -> Result<SearchHitKeyContract, String> {
    let docid = hit.get("docid").and_then(Value::as_str).map(str::to_owned);
    let path = hit
        .get("file")
        .and_then(Value::as_str)
        .ok_or_else(|| "qmd search hit is missing file".to_owned())?
        .to_owned();
    let title = hit.get("title").and_then(Value::as_str).map(str::to_owned);
    let snippet = hit
        .get("snippet")
        .and_then(Value::as_str)
        .ok_or_else(|| "qmd search hit is missing snippet".to_owned())?
        .to_owned();

    Ok(SearchHitKeyContract {
        docid,
        path,
        title,
        snippet,
    })
}

fn parse_search_full_json_output(output: &str) -> Result<Vec<SearchFullBodyContract>, String> {
    let value = serde_json::from_str::<Value>(output).map_err(|error| error.to_string())?;
    let hits = value
        .as_array()
        .ok_or_else(|| "search full JSON output is not a JSON array".to_owned())?;

    hits.iter()
        .map(|hit| {
            Ok(SearchFullBodyContract {
                docid: hit.get("docid").and_then(Value::as_str).map(str::to_owned),
                path: hit
                    .get("file")
                    .and_then(Value::as_str)
                    .ok_or_else(|| "search full JSON hit is missing file".to_owned())?
                    .to_owned(),
                title: hit.get("title").and_then(Value::as_str).map(str::to_owned),
                body: hit
                    .get("body")
                    .and_then(Value::as_str)
                    .ok_or_else(|| "search full JSON hit is missing body".to_owned())?
                    .to_owned(),
            })
        })
        .collect()
}
