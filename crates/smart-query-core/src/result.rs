use serde::{Deserialize, Serialize};

use crate::{Result, SmartQueryError, TextDocument};

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct SourceRange {
    pub path: String,
    pub start_line: usize,
    pub end_line: usize,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum HitSource {
    Lexical,
    Vector,
    Hybrid,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum HitDisplayAnchor {
    MatchedLine,
    BodyStart,
    DocumentStart,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct DocumentSlice {
    pub source: SourceRange,
    pub snippet: String,
}

impl DocumentSlice {
    pub fn from_document(
        document: &TextDocument,
        start_line: usize,
        end_line: usize,
    ) -> Result<Self> {
        let path = document
            .path()
            .to_str()
            .ok_or_else(|| SmartQueryError::NonUtf8Path(document.path().to_path_buf()))?
            .to_owned();

        let snippet = document.slice_lines(start_line, end_line)?;

        Ok(Self {
            source: SourceRange {
                path,
                start_line,
                end_line,
            },
            snippet,
        })
    }
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct RawHit {
    pub source: SourceRange,
    pub score: f32,
    pub routing_score: Option<f32>,
    pub snippet: String,
    pub hit_source: HitSource,
    pub display_anchor: HitDisplayAnchor,
}

impl RawHit {
    pub fn from_document(
        document: &TextDocument,
        start_line: usize,
        end_line: usize,
        score: f32,
        hit_source: HitSource,
    ) -> Result<Self> {
        Self::from_document_with_anchor(
            document,
            start_line,
            end_line,
            score,
            hit_source,
            HitDisplayAnchor::MatchedLine,
        )
    }

    pub fn from_document_with_anchor(
        document: &TextDocument,
        start_line: usize,
        end_line: usize,
        score: f32,
        hit_source: HitSource,
        display_anchor: HitDisplayAnchor,
    ) -> Result<Self> {
        let path = document
            .path()
            .to_str()
            .ok_or_else(|| SmartQueryError::NonUtf8Path(document.path().to_path_buf()))?
            .to_owned();

        let snippet = document.slice_lines(start_line, end_line)?;

        Ok(Self {
            source: SourceRange {
                path,
                start_line,
                end_line,
            },
            score,
            routing_score: None,
            snippet,
            hit_source,
            display_anchor,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::{DocumentSlice, HitSource, RawHit};
    use crate::TextDocument;

    #[test]
    fn raw_hit_preserves_path_range_and_snippet_contract() {
        let document = TextDocument::new(
            "fixtures/corpus/release-checklist.md",
            "# Release\nship fixtures\nvalidate line mapping\n",
        );

        let hit = RawHit::from_document(&document, 2, 3, 0.91, HitSource::Lexical).unwrap();

        assert_eq!(hit.source.path, "fixtures/corpus/release-checklist.md");
        assert_eq!(hit.source.start_line, 2);
        assert_eq!(hit.source.end_line, 3);
        assert_eq!(hit.snippet, "ship fixtures\nvalidate line mapping");
    }

    #[test]
    fn document_slice_omits_search_specific_fields() {
        let document = TextDocument::new(
            "fixtures/corpus/memory-notes.md",
            "# Memories\ntrust the path mapping\n",
        );

        let slice = DocumentSlice::from_document(&document, 2, 2).unwrap();

        assert_eq!(slice.source.path, "fixtures/corpus/memory-notes.md");
        assert_eq!(slice.snippet, "trust the path mapping");
    }
}
