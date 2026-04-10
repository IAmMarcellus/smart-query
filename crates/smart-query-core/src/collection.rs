use std::{
    collections::BTreeMap,
    fs, io,
    path::{Path, PathBuf},
};

use serde::{Deserialize, Serialize};

use crate::{Result, SmartQueryError};

const COLLECTIONS_STATE_PATH: &str = "state/collections.json";

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct CollectionRecord {
    pub name: String,
    pub root: PathBuf,
    pub display_root: PathBuf,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ResolvedCollection {
    pub name: String,
    pub root: PathBuf,
    pub display_root: PathBuf,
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
    ) -> Result<CollectionRecord> {
        let name = name.into();
        if self.collections.contains_key(&name) {
            return Err(SmartQueryError::CollectionAlreadyExists { name });
        }

        let root = self.ensure_directory(root.as_ref())?;
        let display_root = self.ensure_directory(display_root.as_ref())?;

        let record = CollectionRecord {
            name: name.clone(),
            root: self.store_path(&root),
            display_root: self.store_path(&display_root),
        };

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
}

#[cfg(test)]
mod tests {
    use std::{fs, path::PathBuf};

    use tempfile::tempdir;

    use super::CollectionRegistry;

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
        let record = registry.add("sq-fixtures", "fixtures/corpus", ".").unwrap();
        assert_eq!(record.root, PathBuf::from("fixtures/corpus"));
        assert_eq!(record.display_root, PathBuf::from("."));
        registry.save().unwrap();

        let registry = CollectionRegistry::load(repo.path()).unwrap();
        let resolved = registry.resolve("sq-fixtures").unwrap();
        assert_eq!(resolved.root, repo.path().join("fixtures/corpus"));
        assert_eq!(resolved.display_root, repo.path().to_path_buf());
    }

    #[test]
    fn collection_registry_supports_rename_and_remove() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();

        let mut registry = CollectionRegistry::load(repo.path()).unwrap();
        registry.add("before", "fixtures/corpus", ".").unwrap();
        registry.rename("before", "after").unwrap();
        assert!(registry.resolve("after").is_ok());

        let removed = registry.remove("after").unwrap();
        assert_eq!(removed.name, "after");
        assert!(registry.resolve("after").is_err());
    }
}
