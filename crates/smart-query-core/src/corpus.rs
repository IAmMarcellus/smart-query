use std::{
    fs,
    path::{Path, PathBuf},
};

use crate::{Result, SmartQueryError};

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct TextDocument {
    path: PathBuf,
    collection_path: PathBuf,
    text: String,
    line_map: LineMap,
}

impl TextDocument {
    pub fn new(path: impl Into<PathBuf>, text: impl Into<String>) -> Self {
        let path = path.into();
        Self::new_with_collection_path(path.clone(), path, text)
    }

    pub fn new_with_collection_path(
        path: impl Into<PathBuf>,
        collection_path: impl Into<PathBuf>,
        text: impl Into<String>,
    ) -> Self {
        let text = text.into();
        let line_map = LineMap::new(&text);

        Self {
            path: path.into(),
            collection_path: collection_path.into(),
            text,
            line_map,
        }
    }

    pub fn path(&self) -> &Path {
        &self.path
    }

    pub fn collection_path(&self) -> &Path {
        &self.collection_path
    }

    pub fn text(&self) -> &str {
        &self.text
    }

    pub fn line_count(&self) -> usize {
        self.line_map.line_count()
    }

    pub fn line_for_offset(&self, offset: usize) -> Option<usize> {
        self.line_map.line_for_offset(offset)
    }

    pub fn line_text(&self, line_number: usize) -> Result<String> {
        self.slice_lines(line_number, line_number)
    }

    pub fn slice_lines(&self, start_line: usize, end_line: usize) -> Result<String> {
        self.line_map.validate_range(start_line, end_line)?;

        let start = self
            .line_map
            .start_offset(start_line)
            .expect("validated range");
        let end = self.line_map.end_offset(end_line).expect("validated range");

        Ok(self.text[start..end].trim_end_matches('\n').to_owned())
    }
}

pub fn load_text_documents(
    root: impl AsRef<Path>,
    display_root: impl AsRef<Path>,
) -> Result<Vec<TextDocument>> {
    load_text_documents_matching(root, display_root, |_| true)
}

pub fn load_text_documents_matching(
    root: impl AsRef<Path>,
    display_root: impl AsRef<Path>,
    include_collection_path: impl Fn(&Path) -> bool,
) -> Result<Vec<TextDocument>> {
    let root = canonicalize(root.as_ref())?;
    let display_root = canonicalize(display_root.as_ref())?;
    let mut files = Vec::new();

    collect_files(&root, &mut files)?;
    files.sort();

    files
        .into_iter()
        .map(|path| -> Result<Option<TextDocument>> {
            let collection_path = path
                .strip_prefix(&root)
                .map(Path::to_path_buf)
                .unwrap_or_else(|_| path.clone());
            if !include_collection_path(&collection_path) {
                return Ok(None);
            }

            let text = fs::read_to_string(&path).map_err(|source| SmartQueryError::Io {
                path: path.clone(),
                source,
            })?;

            let display_path = path
                .strip_prefix(&display_root)
                .map(Path::to_path_buf)
                .unwrap_or_else(|_| path.clone());

            Ok(Some(TextDocument::new_with_collection_path(
                display_path,
                collection_path,
                text,
            )))
        })
        .collect::<Result<Vec<_>>>()
        .map(|documents| documents.into_iter().flatten().collect())
}

fn collect_files(dir: &Path, files: &mut Vec<PathBuf>) -> Result<()> {
    for entry in fs::read_dir(dir).map_err(|source| SmartQueryError::Io {
        path: dir.to_path_buf(),
        source,
    })? {
        let entry = entry.map_err(|source| SmartQueryError::Io {
            path: dir.to_path_buf(),
            source,
        })?;
        let path = entry.path();

        if path.is_dir() {
            collect_files(&path, files)?;
        } else if path.is_file() {
            files.push(path);
        }
    }

    Ok(())
}

fn canonicalize(path: &Path) -> Result<PathBuf> {
    path.canonicalize().map_err(|source| SmartQueryError::Io {
        path: path.to_path_buf(),
        source,
    })
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct LineMap {
    line_start_offsets: Vec<usize>,
    text_len: usize,
}

impl LineMap {
    pub fn new(text: &str) -> Self {
        let mut line_start_offsets = vec![0];

        for (index, ch) in text.char_indices() {
            if ch == '\n' {
                let next = index + ch.len_utf8();
                if next <= text.len() {
                    line_start_offsets.push(next);
                }
            }
        }

        Self {
            line_start_offsets,
            text_len: text.len(),
        }
    }

    pub fn line_count(&self) -> usize {
        self.line_start_offsets.len()
    }

    pub fn line_for_offset(&self, offset: usize) -> Option<usize> {
        if offset > self.text_len {
            return None;
        }

        match self.line_start_offsets.binary_search(&offset) {
            Ok(index) => Some(index + 1),
            Err(index) => Some(index),
        }
    }

    pub fn start_offset(&self, line_number: usize) -> Option<usize> {
        self.line_start_offsets
            .get(line_number.checked_sub(1)?)
            .copied()
    }

    pub fn end_offset(&self, line_number: usize) -> Option<usize> {
        if line_number == 0 || line_number > self.line_count() {
            return None;
        }

        self.line_start_offsets
            .get(line_number)
            .copied()
            .or(Some(self.text_len))
    }

    pub fn validate_range(&self, start_line: usize, end_line: usize) -> Result<()> {
        if start_line == 0 || end_line == 0 || start_line > end_line || end_line > self.line_count()
        {
            return Err(SmartQueryError::InvalidLineRange {
                requested_start: start_line,
                requested_end: end_line,
                total_lines: self.line_count(),
            });
        }

        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use std::path::{Path, PathBuf};

    use tempfile::tempdir;

    use super::{LineMap, TextDocument, load_text_documents, load_text_documents_matching};

    #[test]
    fn line_map_tracks_offsets_including_trailing_newline() {
        let line_map = LineMap::new("alpha\nbeta\n");

        assert_eq!(line_map.line_count(), 3);
        assert_eq!(line_map.line_for_offset(0), Some(1));
        assert_eq!(line_map.line_for_offset(6), Some(2));
        assert_eq!(line_map.line_for_offset(11), Some(3));
    }

    #[test]
    fn line_slices_preserve_internal_newlines_without_trailing_newline_noise() {
        let document = TextDocument::new(
            "fixtures/corpus/memory-notes.md",
            "# Memories\nfirst line\nsecond line\n",
        );

        assert_eq!(document.line_count(), 4);
        assert_eq!(
            document.slice_lines(2, 3).unwrap(),
            "first line\nsecond line"
        );
    }

    #[test]
    fn invalid_ranges_are_rejected() {
        let document = TextDocument::new("notes.md", "one\ntwo\nthree");

        let error = document.slice_lines(2, 4).unwrap_err();
        assert!(error.to_string().contains("outside document"));
    }

    #[test]
    fn fixture_loader_preserves_repo_relative_paths() {
        let repo_root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..");
        let documents = load_text_documents(repo_root.join("fixtures/corpus"), &repo_root).unwrap();
        let paths: Vec<_> = documents
            .iter()
            .map(|document| document.path().display().to_string())
            .collect();
        let collection_paths: Vec<_> = documents
            .iter()
            .map(|document| document.collection_path().display().to_string())
            .collect();

        assert_eq!(
            paths,
            vec![
                "fixtures/corpus/memory-notes.md".to_owned(),
                "fixtures/corpus/release-checklist.md".to_owned(),
            ]
        );
        assert_eq!(
            collection_paths,
            vec![
                "memory-notes.md".to_owned(),
                "release-checklist.md".to_owned(),
            ]
        );
    }

    #[test]
    fn filtered_loader_skips_non_matching_non_utf8_files_before_reading() {
        let repo = tempdir().unwrap();
        let corpus_root = repo.path().join("fixtures/corpus");
        std::fs::create_dir_all(&corpus_root).unwrap();
        std::fs::write(corpus_root.join("note.md"), "# Note\nhello\n").unwrap();
        std::fs::write(corpus_root.join("blob.bin"), [0xff_u8, 0xfe, 0x00, 0x01]).unwrap();

        let documents = load_text_documents_matching(&corpus_root, repo.path(), |path| {
            path.extension().and_then(|ext| ext.to_str()) == Some("md")
        })
        .unwrap();

        assert_eq!(documents.len(), 1);
        assert_eq!(documents[0].collection_path(), Path::new("note.md"));
    }
}
