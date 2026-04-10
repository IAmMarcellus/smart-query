use std::path::{Path, PathBuf};

use crate::{Result, SmartQueryError};

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct TextDocument {
    path: PathBuf,
    text: String,
    line_map: LineMap,
}

impl TextDocument {
    pub fn new(path: impl Into<PathBuf>, text: impl Into<String>) -> Self {
        let text = text.into();
        let line_map = LineMap::new(&text);

        Self {
            path: path.into(),
            text,
            line_map,
        }
    }

    pub fn path(&self) -> &Path {
        &self.path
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

    pub fn slice_lines(&self, start_line: usize, end_line: usize) -> Result<String> {
        self.line_map.validate_range(start_line, end_line)?;

        let start = self.line_map.start_offset(start_line).expect("validated range");
        let end = self
            .line_map
            .end_offset(end_line)
            .expect("validated range");

        Ok(self.text[start..end].trim_end_matches('\n').to_owned())
    }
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
        self.line_start_offsets.get(line_number.checked_sub(1)?).copied()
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
        if start_line == 0 || end_line == 0 || start_line > end_line || end_line > self.line_count() {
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
    use super::{LineMap, TextDocument};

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
        assert_eq!(document.slice_lines(2, 3).unwrap(), "first line\nsecond line");
    }

    #[test]
    fn invalid_ranges_are_rejected() {
        let document = TextDocument::new("notes.md", "one\ntwo\nthree");

        let error = document.slice_lines(2, 4).unwrap_err();
        assert!(error.to_string().contains("outside document"));
    }
}
