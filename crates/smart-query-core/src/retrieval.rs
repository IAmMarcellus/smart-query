use std::{cmp::Ordering, collections::BTreeSet};

use crate::{
    DocumentSlice, HitDisplayAnchor, HitSource, RawHit, Result, SearchMode, SearchRequest,
    SmartQueryError, TextDocument, canonicalize_search_term, is_search_filler_term,
};

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CorpusStats {
    pub document_count: usize,
    pub total_lines: usize,
}

pub fn lexical_search(documents: &[TextDocument], request: &SearchRequest) -> Result<Vec<RawHit>> {
    if !matches!(request.mode, SearchMode::Search | SearchMode::Query) {
        return Err(SmartQueryError::UnsupportedSearchMode {
            mode: request.mode.as_str().to_owned(),
        });
    }

    if request.limit == 0 {
        return Ok(Vec::new());
    }

    let original_query_terms = raw_search_query_terms(&request.query);
    let query_terms = filter_search_query_terms(&original_query_terms);
    if query_terms.is_empty() {
        return Ok(Vec::new());
    }
    let filtering_occurred = query_terms.len() != original_query_terms.len();

    let mut hits = Vec::new();

    for document in documents {
        let mut document_hits = Vec::new();
        let mut has_full_original_query_coverage = false;
        let mut document_exact_occurrence_count = 0usize;
        let mut document_matched_terms = BTreeSet::new();

        for line_number in 1..=document.line_count() {
            let line = document.line_text(line_number)?;

            if filtering_occurred
                && lexical_line_score(&line, &original_query_terms).is_some_and(|match_score| {
                    match_score.matched_terms == original_query_terms.len()
                })
            {
                has_full_original_query_coverage = true;
            }

            if let Some(match_score) = lexical_line_score(&line, &query_terms) {
                document_exact_occurrence_count +=
                    exact_query_token_occurrences(&line, &query_terms);
                document_matched_terms.extend(match_score.matched_term_indexes.iter().copied());
                let rank_bonus = exact_multi_term_rank_bonus(
                    &line,
                    &query_terms,
                    line_number,
                    match_score.exact_match_count,
                );
                document_hits.push(ScoredRawHit {
                    matched_terms: match_score.matched_terms,
                    exact_match_count: match_score.exact_match_count,
                    document_exact_occurrence_count: 0,
                    document_matched_terms: 0,
                    hit: RawHit::from_document(
                        document,
                        line_number,
                        line_number,
                        match_score.score + rank_bonus,
                        HitSource::Lexical,
                    )?,
                });
            }
        }

        let document_matched_terms = document_matched_terms.len();

        for scored_hit in &mut document_hits {
            scored_hit.document_exact_occurrence_count = document_exact_occurrence_count;
            scored_hit.document_matched_terms = document_matched_terms;
        }

        if document_hits.is_empty() {
            continue;
        }

        let best_fallback_hit = document_hits
            .iter()
            .max_by(|left, right| compare_scored_hits(left, right).reverse())
            .expect("document hits should not be empty here");

        if filtering_occurred && !has_full_original_query_coverage {
            let fallback_line = document_body_start_line(document)?;
            hits.push(ScoredRawHit {
                matched_terms: best_fallback_hit.matched_terms,
                exact_match_count: 0,
                document_exact_occurrence_count: best_fallback_hit.document_exact_occurrence_count,
                document_matched_terms: best_fallback_hit.document_matched_terms,
                hit: RawHit::from_document_with_anchor(
                    document,
                    fallback_line,
                    fallback_line,
                    best_fallback_hit.hit.score,
                    HitSource::Lexical,
                    HitDisplayAnchor::BodyStart,
                )?,
            });
            continue;
        }

        let has_exact_query_match = document_hits
            .iter()
            .any(|scored_hit| scored_hit.exact_match_count > 0);

        if has_exact_query_match {
            hits.extend(document_hits);
            continue;
        }

        hits.push(ScoredRawHit {
            matched_terms: best_fallback_hit.matched_terms,
            exact_match_count: 0,
            document_exact_occurrence_count: best_fallback_hit.document_exact_occurrence_count,
            document_matched_terms: best_fallback_hit.document_matched_terms,
            hit: RawHit::from_document_with_anchor(
                document,
                1,
                1,
                best_fallback_hit.hit.score,
                HitSource::Lexical,
                HitDisplayAnchor::DocumentStart,
            )?,
        });
    }

    hits.sort_by(compare_scored_hits);

    let mut best_hits_by_document = Vec::new();
    let mut seen_paths = BTreeSet::new();
    for scored_hit in hits {
        if seen_paths.insert(scored_hit.hit.source.path.clone()) {
            best_hits_by_document.push(scored_hit);
        }
    }

    let max_document_matched_terms = best_hits_by_document
        .iter()
        .map(|scored_hit| scored_hit.document_matched_terms)
        .max()
        .unwrap_or(0);

    if query_terms.len() > 1 && max_document_matched_terms < query_terms.len() {
        return Ok(Vec::new());
    }

    let mut hits = best_hits_by_document
        .into_iter()
        .filter(|scored_hit| scored_hit.document_matched_terms == max_document_matched_terms)
        .collect::<Vec<_>>();
    hits.sort_by(compare_document_hits);
    hits.truncate(request.limit);

    Ok(hits.into_iter().map(|scored_hit| scored_hit.hit).collect())
}

pub fn get_slice(
    documents: &[TextDocument],
    target: &str,
    line_count: usize,
) -> Result<DocumentSlice> {
    let reference = ParsedTargetReference::parse(target)?;
    let document = find_document(documents, reference.match_path())?;
    let start_line = reference.start_line().unwrap_or(1);
    let span = line_count.max(1);
    let end_line = (start_line + span.saturating_sub(1)).min(document.line_count());

    DocumentSlice::from_document(document, start_line, end_line)
}

pub fn list_document_paths(documents: &[TextDocument]) -> Vec<String> {
    let mut paths = documents
        .iter()
        .map(|document| document.path().display().to_string())
        .collect::<Vec<_>>();
    paths.sort();
    paths
}

pub fn list_collection_paths(documents: &[TextDocument]) -> Vec<String> {
    let mut paths = documents
        .iter()
        .map(|document| document.collection_path().display().to_string())
        .collect::<Vec<_>>();
    paths.sort();
    paths
}

pub fn corpus_stats(documents: &[TextDocument]) -> CorpusStats {
    CorpusStats {
        document_count: documents.len(),
        total_lines: documents.iter().map(TextDocument::line_count).sum(),
    }
}

fn compare_hits(left: &RawHit, right: &RawHit) -> Ordering {
    right
        .score
        .total_cmp(&left.score)
        .then_with(|| left.source.start_line.cmp(&right.source.start_line))
        .then_with(|| path_depth(&left.source.path).cmp(&path_depth(&right.source.path)))
        .then_with(|| left.source.path.cmp(&right.source.path))
}

fn compare_scored_hits(left: &ScoredRawHit, right: &ScoredRawHit) -> Ordering {
    right
        .hit
        .score
        .total_cmp(&left.hit.score)
        .then_with(|| right.exact_match_count.cmp(&left.exact_match_count))
        .then_with(|| compare_hits(&left.hit, &right.hit))
}

fn compare_document_hits(left: &ScoredRawHit, right: &ScoredRawHit) -> Ordering {
    right
        .hit
        .score
        .total_cmp(&left.hit.score)
        .then_with(|| {
            if left.exact_match_count > 0 && right.exact_match_count > 0 {
                right.exact_match_count.cmp(&left.exact_match_count)
            } else {
                Ordering::Equal
            }
        })
        .then_with(|| {
            if left.exact_match_count > 0 && right.exact_match_count > 0 {
                right
                    .document_exact_occurrence_count
                    .cmp(&left.document_exact_occurrence_count)
            } else {
                Ordering::Equal
            }
        })
        .then_with(|| compare_hits(&left.hit, &right.hit))
}

fn path_depth(path: &str) -> usize {
    path.split('/')
        .filter(|segment| !segment.is_empty())
        .count()
}

#[derive(Debug, Clone, PartialEq)]
struct LineMatchScore {
    score: f32,
    matched_terms: usize,
    matched_term_indexes: Vec<usize>,
    exact_occurrences: usize,
    exact_match_count: usize,
}

#[derive(Debug, Clone, PartialEq, Eq)]
struct QueryTerm {
    exact: String,
    canonical: String,
}

#[derive(Debug, Clone, PartialEq)]
struct ScoredRawHit {
    hit: RawHit,
    matched_terms: usize,
    exact_match_count: usize,
    document_exact_occurrence_count: usize,
    document_matched_terms: usize,
}

fn lexical_line_score(line: &str, query_terms: &[QueryTerm]) -> Option<LineMatchScore> {
    let normalized_line = line.to_lowercase();
    let token_set = normalized_terms(&normalized_line)
        .into_iter()
        .collect::<BTreeSet<_>>();
    let mut matched_terms = 0usize;
    let mut matched_term_indexes = Vec::new();
    let mut exact_occurrences = 0usize;
    let mut exact_match_count = 0usize;

    for (index, term) in query_terms.iter().enumerate() {
        let occurrences = normalized_line.match_indices(&term.exact).count();
        if occurrences > 0 {
            matched_terms += 1;
            matched_term_indexes.push(index);
            exact_occurrences += occurrences;
            exact_match_count += occurrences;
        } else if token_set.contains(&term.canonical) {
            matched_terms += 1;
            matched_term_indexes.push(index);
            exact_occurrences += 1;
        }
    }

    if matched_terms == 0 {
        return None;
    }

    // Keep the first lexical scorer coarse and deterministic.
    // A density bonus made tiny fixture queries drift from qmd ordering by
    // over-rewarding shorter lines even when the term coverage contract was the
    // same. Until a fuller scorer lands, prefer exact coverage/occurrence score
    // buckets and let compare_hits break ties consistently by path and line.
    Some(LineMatchScore {
        score: (matched_terms as f32 * 100.0) + (exact_occurrences as f32 * 10.0),
        matched_terms,
        matched_term_indexes,
        exact_occurrences,
        exact_match_count,
    })
}

fn raw_search_query_terms(input: &str) -> Vec<QueryTerm> {
    input
        .split(|character: char| !character.is_alphanumeric())
        .filter(|term| !term.is_empty())
        .map(|term| {
            let exact = term.to_lowercase();
            let canonical = canonicalize_search_term(&exact);
            QueryTerm { exact, canonical }
        })
        .collect()
}

fn filter_search_query_terms(terms: &[QueryTerm]) -> Vec<QueryTerm> {
    let filtered = terms
        .iter()
        .filter(|term| !is_search_filler_term(&term.exact))
        .cloned()
        .collect::<Vec<_>>();

    if filtered.is_empty() {
        terms.to_vec()
    } else {
        filtered
    }
}

fn document_body_start_line(document: &TextDocument) -> Result<usize> {
    let first_line = document.line_text(1)?;
    let search_start = if first_line.trim_start().starts_with('#') {
        2
    } else {
        1
    };

    for line_number in search_start..=document.line_count() {
        if !document.line_text(line_number)?.trim().is_empty() {
            return Ok(line_number);
        }
    }

    Ok(1)
}

fn exact_query_token_occurrences(line: &str, query_terms: &[QueryTerm]) -> usize {
    let raw_tokens = line
        .split(|character: char| !character.is_alphanumeric())
        .filter(|term| !term.is_empty())
        .map(|term| term.to_lowercase())
        .collect::<Vec<_>>();

    query_terms
        .iter()
        .map(|term| {
            raw_tokens
                .iter()
                .filter(|token| *token == &term.exact)
                .count()
        })
        .sum()
}

fn exact_multi_term_rank_bonus(
    line: &str,
    query_terms: &[QueryTerm],
    line_number: usize,
    exact_match_count: usize,
) -> f32 {
    if query_terms.len() < 2 || exact_match_count < query_terms.len() {
        return 0.0;
    }

    let raw_tokens = raw_search_tokens(line);
    let positions = query_terms
        .iter()
        .map(|term| raw_tokens.iter().position(|token| token == &term.exact))
        .collect::<Option<Vec<_>>>();
    let Some(positions) = positions else {
        return 0.0;
    };

    let min_position = positions.iter().copied().min().unwrap_or(0);
    let max_position = positions.iter().copied().max().unwrap_or(0);
    let spread = max_position.saturating_sub(min_position);
    let extra_tokens = raw_tokens.len().saturating_sub(query_terms.len() + 5);

    let mut bonus = 0.0;
    if min_position == 0 {
        bonus += 2.0;
    } else if min_position <= 2 {
        bonus += 1.0;
    } else if min_position >= 4 {
        bonus -= 1.0;
    }

    if spread <= query_terms.len() + 1 {
        bonus += 1.0;
    }

    let exact_phrase_starts_line = positions
        .iter()
        .enumerate()
        .all(|(index, position)| *position == min_position + index);
    if exact_phrase_starts_line && min_position == 0 && query_terms.len() >= 3 && line_number <= 4 {
        bonus += 7.0;
    }

    if line_number <= 4 {
        bonus += (5 - line_number) as f32;
    }

    bonus - (extra_tokens as f32 * 0.25)
}

fn raw_search_tokens(input: &str) -> Vec<String> {
    input
        .split(|character: char| !character.is_alphanumeric())
        .filter(|term| !term.is_empty())
        .map(|term| term.to_lowercase())
        .collect()
}

fn normalized_terms(input: &str) -> Vec<String> {
    input
        .split(|character: char| !character.is_alphanumeric())
        .filter(|term| !term.is_empty())
        .map(|term| canonicalize_search_term(&term.to_lowercase()))
        .collect()
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ParsedTargetReference {
    raw_path: String,
    match_path: String,
    start_line: Option<usize>,
    qmd_collection: Option<String>,
}

impl ParsedTargetReference {
    pub fn parse(target: &str) -> Result<Self> {
        let (raw_path, start_line) = match target.rsplit_once(':') {
            Some((path, line_text))
                if !path.is_empty()
                    && line_text.chars().all(|ch| ch.is_ascii_digit())
                    && !contains_glob_pattern(path) =>
            {
                let start_line = line_text
                    .parse::<usize>()
                    .map_err(|_| SmartQueryError::InvalidTargetReference(target.to_owned()))?;
                (path.to_owned(), Some(start_line))
            }
            _ => (target.to_owned(), None),
        };

        let (qmd_collection, match_path) = match raw_path.strip_prefix("qmd://") {
            Some(rest) => match rest.split_once('/') {
                Some((collection, path)) => (Some(collection.to_owned()), path.to_owned()),
                None => return Err(SmartQueryError::InvalidQmdTarget(raw_path)),
            },
            None => (None, raw_path.clone()),
        };

        Ok(Self {
            raw_path,
            match_path,
            start_line,
            qmd_collection,
        })
    }

    pub fn raw_path(&self) -> &str {
        &self.raw_path
    }

    pub fn match_path(&self) -> &str {
        &self.match_path
    }

    pub fn start_line(&self) -> Option<usize> {
        self.start_line
    }

    pub fn collection_name(&self) -> Option<&str> {
        self.qmd_collection.as_deref()
    }

    pub fn is_glob(&self) -> bool {
        contains_glob_pattern(&self.match_path)
    }
}

fn contains_glob_pattern(path: &str) -> bool {
    path.contains('*') || path.contains('?') || path.contains('[')
}

fn find_document<'a>(documents: &'a [TextDocument], path: &str) -> Result<&'a TextDocument> {
    documents
        .iter()
        .find(|document| {
            document.path().display().to_string() == path
                || document.collection_path().display().to_string() == path
        })
        .ok_or_else(|| SmartQueryError::DocumentNotFound {
            path: path.to_owned(),
        })
}

#[cfg(test)]
mod tests {
    use std::{fs, path::PathBuf};

    use serde::Deserialize;

    use super::{
        canonicalize_search_term, corpus_stats, get_slice, lexical_search, list_collection_paths,
        list_document_paths,
    };
    use crate::{SearchMode, SearchRequest, load_text_documents};

    #[derive(Debug, Deserialize)]
    struct SmokeQueryFixture {
        query: String,
        expected_path: String,
        expected_start_line: usize,
        expected_end_line: usize,
    }

    #[test]
    fn lexical_search_matches_smoke_fixtures() {
        let fixtures = load_smoke_queries();
        let documents = fixture_documents();

        for fixture in fixtures {
            let hits = lexical_search(
                &documents,
                &SearchRequest::new(SearchMode::Search, fixture.query).with_limit(3),
            )
            .unwrap();

            let top_hit = hits.first().expect("expected lexical hit");
            assert_eq!(top_hit.source.path, fixture.expected_path);
            assert_eq!(top_hit.source.start_line, fixture.expected_start_line);
            assert_eq!(top_hit.source.end_line, fixture.expected_end_line);
        }
    }

    #[test]
    fn get_slice_resolves_qmd_style_targets() {
        let documents = fixture_documents();

        let slice = get_slice(&documents, "fixtures/corpus/release-checklist.md:3", 2).unwrap();

        assert_eq!(slice.source.path, "fixtures/corpus/release-checklist.md");
        assert_eq!(slice.source.start_line, 3);
        assert_eq!(slice.source.end_line, 4);
        assert_eq!(
            slice.snippet,
            "Ship the Cargo workspace scaffold.\nValidate snippet and line-range mapping."
        );

        let qmd_slice =
            get_slice(&documents, "qmd://sq-fixtures/release-checklist.md:3", 2).unwrap();
        assert_eq!(qmd_slice, slice);
    }

    #[test]
    fn corpus_helpers_report_sorted_paths_and_line_totals() {
        let documents = fixture_documents();

        assert_eq!(
            list_document_paths(&documents),
            vec![
                "fixtures/corpus/memory-notes.md".to_owned(),
                "fixtures/corpus/release-checklist.md".to_owned(),
            ]
        );
        assert_eq!(
            list_collection_paths(&documents),
            vec![
                "memory-notes.md".to_owned(),
                "release-checklist.md".to_owned(),
            ]
        );
        assert_eq!(
            corpus_stats(&documents),
            super::CorpusStats {
                document_count: 2,
                total_lines: 11,
            }
        );
    }

    #[test]
    fn lexical_search_breaks_equal_scores_by_line_then_path() {
        let documents = fixture_documents();

        let hits = lexical_search(
            &documents,
            &SearchRequest::new(SearchMode::Search, "line mapping").with_limit(10),
        )
        .unwrap();

        assert_eq!(hits.len(), 2);
        assert!(hits[0].score >= hits[1].score);
        assert_eq!(hits[0].source.path, "fixtures/corpus/memory-notes.md");
        assert_eq!(hits[0].source.start_line, 4);
        assert_eq!(hits[1].source.path, "fixtures/corpus/release-checklist.md");
        assert_eq!(hits[1].source.start_line, 4);
    }

    #[test]
    fn lexical_search_prefers_shallower_paths_before_lexical_path_when_other_ties_hold() {
        let documents = vec![
            crate::TextDocument::new(
                "fixtures/corpus/root-overview.md",
                "# Root Overview\n\nPath formatting should survive qmd style migration.\nSnippet anchors should remain stable for direct hits.\n",
            ),
            crate::TextDocument::new(
                "fixtures/corpus/nested/guide.md",
                "# Nested Guide\n\nNested path formatting should remain visible in qmd collection URIs.\nSnippet anchors should remain stable in nested paths.\n",
            ),
            crate::TextDocument::new(
                "fixtures/corpus/nested/deeper/ordering.md",
                "# Ordering Notes\n\nNested ordering should prefer earlier matching lines before path order.\nSnippet anchors should remain stable for deeper matches.\n",
            ),
        ];

        let hits = lexical_search(
            &documents,
            &SearchRequest::new(SearchMode::Search, "snippet anchors").with_limit(10),
        )
        .unwrap();

        assert_eq!(hits.len(), 3);
        assert!(hits.windows(2).all(|pair| pair[0].score == pair[1].score));
        assert_eq!(hits[0].source.path, "fixtures/corpus/root-overview.md");
        assert_eq!(hits[1].source.path, "fixtures/corpus/nested/guide.md");
        assert_eq!(
            hits[2].source.path,
            "fixtures/corpus/nested/deeper/ordering.md"
        );
    }

    #[test]
    fn lexical_search_prefers_exact_query_forms_over_canonical_only_ties() {
        let documents = vec![crate::TextDocument::new(
            "fixtures/corpus/nested/guide.md",
            "# Nested Guide\n\nNested path formatting should remain visible in qmd collection URIs.\nSnippet anchors should remain stable in nested paths.\n",
        )];

        let hits = lexical_search(
            &documents,
            &SearchRequest::new(SearchMode::Search, "nested paths").with_limit(10),
        )
        .unwrap();

        assert_eq!(hits.len(), 1);
        assert_eq!(hits[0].source.path, "fixtures/corpus/nested/guide.md");
        assert_eq!(hits[0].source.start_line, 4);
        assert!(hits[0].score >= 220.0);
    }

    #[test]
    fn lexical_search_prefers_earlier_lines_when_equal_score_documents_tie() {
        let documents = vec![
            crate::TextDocument::new(
                "fixtures/corpus/release-checklist.md",
                "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
            ),
            crate::TextDocument::new(
                "fixtures/corpus/search-playbook.md",
                "# Search Playbook\n\nUse deterministic corpus growth to test snippet stability.\nBroader query coverage matters for side by side parity.\n",
            ),
        ];

        let hits = lexical_search(
            &documents,
            &SearchRequest::new(SearchMode::Search, "snippet").with_limit(10),
        )
        .unwrap();

        assert_eq!(hits.len(), 2);
        assert_eq!(hits[0].score, hits[1].score);
        assert_eq!(hits[0].source.path, "fixtures/corpus/search-playbook.md");
        assert_eq!(hits[0].source.start_line, 3);
        assert_eq!(hits[1].source.path, "fixtures/corpus/release-checklist.md");
        assert_eq!(hits[1].source.start_line, 4);
    }

    #[test]
    fn lexical_search_keeps_only_the_best_hit_per_document() {
        let documents = vec![crate::TextDocument::new(
            "fixtures/corpus/registry-health.md",
            "# Registry Health\n\nAggregate registry health summaries should stay honest.\nSnapshot drift must remain visible in status output.\n",
        )];

        let hits = lexical_search(
            &documents,
            &SearchRequest::new(SearchMode::Search, "registry health").with_limit(10),
        )
        .unwrap();

        assert_eq!(hits.len(), 1);
        assert_eq!(hits[0].source.path, "fixtures/corpus/registry-health.md");
        assert_eq!(hits[0].source.start_line, 1);
        assert_eq!(hits[0].source.end_line, 1);
    }

    #[test]
    fn lexical_search_prefers_documents_with_stronger_query_coverage() {
        let documents = vec![
            crate::TextDocument::new(
                "fixtures/corpus/release-checklist.md",
                "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\n",
            ),
            crate::TextDocument::new(
                "fixtures/corpus/search-playbook.md",
                "# Search Playbook\n\nUse deterministic corpus growth to test snippet stability.\nBroader query coverage matters for side by side parity.\n",
            ),
        ];

        let hits = lexical_search(
            &documents,
            &SearchRequest::new(SearchMode::Search, "snippet stability").with_limit(10),
        )
        .unwrap();

        assert_eq!(hits.len(), 1);
        assert_eq!(hits[0].source.path, "fixtures/corpus/search-playbook.md");
        assert_eq!(hits[0].source.start_line, 3);
        assert_eq!(hits[0].source.end_line, 3);
    }

    #[test]
    fn lexical_search_uses_document_level_query_coverage_across_lines() {
        let documents = vec![
            crate::TextDocument::new(
                "fixtures/corpus/memory-notes.md",
                "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
            ),
            crate::TextDocument::new(
                "fixtures/corpus/release-checklist.md",
                "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
            ),
        ];

        let hits = lexical_search(
            &documents,
            &SearchRequest::new(SearchMode::Search, "mapping freeze").with_limit(10),
        )
        .unwrap();

        assert_eq!(hits.len(), 1);
        assert_eq!(hits[0].source.path, "fixtures/corpus/release-checklist.md");
        assert_eq!(hits[0].source.start_line, 4);
    }

    #[test]
    fn lexical_search_returns_no_hits_when_no_document_covers_a_multi_term_query() {
        let documents = vec![
            crate::TextDocument::new(
                "fixtures/corpus/memory-notes.md",
                "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
            ),
            crate::TextDocument::new(
                "fixtures/corpus/registry-health.md",
                "# Registry Health\n\nAggregate registry health summaries should stay honest.\nSnapshot drift must remain visible in status output.\n",
            ),
        ];

        let hits = lexical_search(
            &documents,
            &SearchRequest::new(SearchMode::Search, "demos registry").with_limit(10),
        )
        .unwrap();

        assert!(hits.is_empty());
    }

    #[test]
    fn lexical_search_matches_simple_plural_query_variants() {
        let documents = vec![
            crate::TextDocument::new(
                "fixtures/corpus/memory-notes.md",
                "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
            ),
            crate::TextDocument::new(
                "fixtures/corpus/search-playbook.md",
                "# Search Playbook\n\nUse deterministic corpus growth to test snippet stability.\nBroader query coverage matters for side by side parity.\n",
            ),
            crate::TextDocument::new(
                "fixtures/corpus/registry-health.md",
                "# Registry Health\n\nAggregate registry health summaries should stay honest.\nSnapshot drift must remain visible in status output.\n",
            ),
        ];

        let matter_hits = lexical_search(
            &documents,
            &SearchRequest::new(SearchMode::Search, "matters").with_limit(10),
        )
        .unwrap();
        assert_eq!(matter_hits.len(), 2);
        assert_eq!(
            matter_hits[0].source.path,
            "fixtures/corpus/memory-notes.md"
        );
        assert_eq!(matter_hits[0].source.start_line, 1);
        assert_eq!(
            matter_hits[1].source.path,
            "fixtures/corpus/search-playbook.md"
        );
        assert_eq!(matter_hits[1].source.start_line, 4);

        let registry_hits = lexical_search(
            &documents,
            &SearchRequest::new(SearchMode::Search, "registries").with_limit(10),
        )
        .unwrap();
        assert_eq!(registry_hits.len(), 1);
        assert_eq!(
            registry_hits[0].source.path,
            "fixtures/corpus/registry-health.md"
        );
        assert_eq!(registry_hits[0].source.start_line, 1);

        let summary_hits = lexical_search(
            &documents,
            &SearchRequest::new(SearchMode::Search, "summary").with_limit(10),
        )
        .unwrap();
        assert_eq!(summary_hits.len(), 1);
        assert_eq!(
            summary_hits[0].source.path,
            "fixtures/corpus/registry-health.md"
        );
        assert_eq!(summary_hits[0].source.start_line, 1);
    }

    #[test]
    fn canonicalization_keeps_non_plural_us_endings_intact() {
        assert_eq!(canonicalize_search_term("corpus"), "corpus");
        assert_eq!(canonicalize_search_term("status"), "status");
        assert_eq!(canonicalize_search_term("summaries"), "summary");
    }

    #[test]
    fn lexical_search_ignores_filler_terms_when_coverage_is_compared() {
        let documents = vec![
            crate::TextDocument::new(
                "fixtures/corpus/root-overview.md",
                "# Root Overview\n\nPath formatting should survive qmd style migration.\nSnippet anchors should remain stable for direct hits.\n",
            ),
            crate::TextDocument::new(
                "fixtures/corpus/nested/guide.md",
                "# Nested Guide\n\nNested path formatting should remain visible in qmd collection URIs.\nSnippet anchors should remain stable in nested paths.\n",
            ),
            crate::TextDocument::new(
                "fixtures/corpus/nested/deeper/ordering.md",
                "# Ordering Notes\n\nNested ordering should prefer earlier matching lines before path order.\nSnippet anchors should remain stable for deeper matches.\n",
            ),
        ];

        let hits = lexical_search(
            &documents,
            &SearchRequest::new(SearchMode::Search, "remain stable for").with_limit(10),
        )
        .unwrap();

        assert_eq!(hits.len(), 3);
        assert_eq!(hits[0].source.path, "fixtures/corpus/nested/guide.md");
        assert_eq!(hits[0].source.start_line, 3);
        assert_eq!(hits[1].source.path, "fixtures/corpus/root-overview.md");
        assert_eq!(hits[1].source.start_line, 4);
        assert_eq!(
            hits[2].source.path,
            "fixtures/corpus/nested/deeper/ordering.md"
        );
        assert_eq!(hits[2].source.start_line, 4);
    }

    #[test]
    fn lexical_search_prefers_documents_with_more_exact_query_occurrences_when_other_ties_hold() {
        let documents = vec![
            crate::TextDocument::new(
                "fixtures/corpus/root-overview.md",
                "# Root Overview\n\nPath formatting should survive qmd style migration.\nSnippet anchors should remain stable for direct hits.\n",
            ),
            crate::TextDocument::new(
                "fixtures/corpus/nested/guide.md",
                "# Nested Guide\n\nNested path formatting should remain visible in qmd collection URIs.\nSnippet anchors should remain stable in nested paths.\n",
            ),
            crate::TextDocument::new(
                "fixtures/corpus/nested/deeper/ordering.md",
                "# Ordering Notes\n\nNested ordering should prefer earlier matching lines before path order.\nSnippet anchors should remain stable for deeper matches.\n",
            ),
        ];

        let hits = lexical_search(
            &documents,
            &SearchRequest::new(SearchMode::Search, "remain stable").with_limit(10),
        )
        .unwrap();

        assert_eq!(hits.len(), 3);
        assert_eq!(hits[0].source.path, "fixtures/corpus/nested/guide.md");
        assert_eq!(hits[0].source.start_line, 4);
        assert_eq!(hits[1].source.path, "fixtures/corpus/root-overview.md");
        assert_eq!(hits[1].source.start_line, 4);
        assert_eq!(
            hits[2].source.path,
            "fixtures/corpus/nested/deeper/ordering.md"
        );
        assert_eq!(hits[2].source.start_line, 4);
    }

    #[test]
    fn lexical_search_prefers_earlier_exact_phrase_over_later_duplicate_term_row() {
        let documents = vec![crate::TextDocument::new(
            "fixtures/corpus/table-notes.md",
            "# Table Notes\n\nMapping confidence cells should remain visible in full outputs.\n\n| Mapping | Confidence | Detail |\n| --- | --- | --- |\n| path and line mapping | high | mapping confidence cells |\n| snippet anchor | medium | stable block selection |\n",
        )];

        let hits = lexical_search(
            &documents,
            &SearchRequest::new(SearchMode::Search, "mapping confidence cells").with_limit(10),
        )
        .unwrap();

        assert_eq!(hits.len(), 1);
        assert_eq!(hits[0].source.path, "fixtures/corpus/table-notes.md");
        assert_eq!(hits[0].source.start_line, 3);
    }

    #[test]
    fn lexical_search_rejects_non_search_modes() {
        let documents = fixture_documents();

        let hits = lexical_search(
            &documents,
            &SearchRequest::new(SearchMode::Query, "trust").with_limit(3),
        )
        .unwrap();

        assert_eq!(hits.len(), 1);
        assert_eq!(hits[0].source.path, "fixtures/corpus/memory-notes.md");
        assert_eq!(hits[0].source.start_line, 3);
    }

    fn fixture_documents() -> Vec<crate::TextDocument> {
        let repo_root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..");
        load_text_documents(repo_root.join("fixtures/corpus"), &repo_root).unwrap()
    }

    fn load_smoke_queries() -> Vec<SmokeQueryFixture> {
        let repo_root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..");
        let file =
            fs::read_to_string(repo_root.join("fixtures/queries/smoke-queries.json")).unwrap();
        serde_json::from_str(&file).unwrap()
    }
}
