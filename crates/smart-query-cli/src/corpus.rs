use std::{
    env,
    path::{Path, PathBuf},
};

use glob::Pattern;
use smart_query_core::{
    CollectionRegistry, ResolvedCollection, TextDocument, load_text_documents,
    load_text_documents_matching, qmd_glob_matches,
};

use crate::cli::CorpusArgs;

pub(crate) fn resolve_record_path(repo_root: &Path, path: &Path) -> PathBuf {
    if path.is_absolute() {
        path.to_path_buf()
    } else {
        repo_root.join(path)
    }
}

pub(crate) fn load_corpus(
    args: &CorpusArgs,
    inferred_collection: Option<&str>,
) -> Result<LoadedCorpus, String> {
    let cwd = env::current_dir().map_err(|error| error.to_string())?;
    load_corpus_from(&cwd, args, inferred_collection)
}

pub(crate) fn infer_single_collection_name_for_corpus_root(
    cwd: &Path,
    args: &CorpusArgs,
) -> Result<Option<String>, String> {
    let resolved_corpus_root = resolve_record_path(cwd, &args.corpus_root);
    let matching_names = CollectionRegistry::load(cwd)
        .map_err(|error| error.to_string())?
        .list()
        .into_iter()
        .filter_map(|record| {
            (resolve_record_path(cwd, &record.root) == resolved_corpus_root).then_some(record.name)
        })
        .collect::<Vec<_>>();

    match matching_names.as_slice() {
        [name] => Ok(Some(name.clone())),
        _ => Ok(None),
    }
}

pub(crate) fn load_corpus_from(
    cwd: &Path,
    args: &CorpusArgs,
    inferred_collection: Option<&str>,
) -> Result<LoadedCorpus, String> {
    let collection_name = select_collection_name(args.collection.as_deref(), inferred_collection)?;

    let (corpus_root, display_root, collection) = match collection_name.as_deref() {
        Some(name) => {
            let resolved = CollectionRegistry::load(cwd)
                .map_err(|error| error.to_string())?
                .resolve(name)
                .map_err(|error| error.to_string())?;
            (
                resolved.root.clone(),
                resolved.display_root.clone(),
                Some(resolved),
            )
        }
        None => (cwd.join(&args.corpus_root), cwd.to_path_buf(), None),
    };

    let documents = match collection.as_ref() {
        Some(collection) => {
            let pattern = Pattern::new(&collection.glob).map_err(|error| {
                format!(
                    "invalid glob `{}` for collection `{}`: {error}",
                    collection.glob, collection.name
                )
            })?;
            load_text_documents_matching(&corpus_root, &display_root, |collection_path| {
                qmd_glob_matches(&pattern, collection_path)
            })
            .map_err(|error| error.to_string())?
        }
        None => {
            load_text_documents(&corpus_root, &display_root).map_err(|error| error.to_string())?
        }
    };

    Ok(LoadedCorpus {
        documents,
        corpus_root,
        collection,
    })
}

fn select_collection_name(
    explicit: Option<&str>,
    inferred: Option<&str>,
) -> Result<Option<String>, String> {
    match (explicit, inferred) {
        (Some(explicit), Some(inferred)) if explicit != inferred => Err(format!(
            "target collection `{inferred}` does not match --collection `{explicit}`"
        )),
        (Some(explicit), _) => Ok(Some(explicit.to_owned())),
        (None, Some(inferred)) => Ok(Some(inferred.to_owned())),
        (None, None) => Ok(None),
    }
}

pub(crate) struct LoadedCorpus {
    pub(crate) documents: Vec<TextDocument>,
    pub(crate) corpus_root: PathBuf,
    pub(crate) collection: Option<ResolvedCollection>,
}

impl LoadedCorpus {
    pub(crate) fn collection_name(&self) -> Option<&str> {
        self.collection
            .as_ref()
            .map(|collection| collection.name.as_str())
    }
}
