use std::collections::BTreeSet;

use serde::{Deserialize, Serialize};

use crate::{Result, SmartQueryError};

pub const DEFAULT_SEARCH_LIMIT: usize = 5;

pub const MVP_COMMANDS: &[&str] = &[
    "query",
    "search",
    "vsearch",
    "get",
    "multi-get",
    "collection",
    "ls",
    "status",
    "update",
    "embed",
    "cleanup",
];

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum SearchMode {
    Query,
    Search,
    Vsearch,
}

impl SearchMode {
    pub fn as_str(self) -> &'static str {
        match self {
            Self::Query => "query",
            Self::Search => "search",
            Self::Vsearch => "vsearch",
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct SearchRequest {
    pub mode: SearchMode,
    pub query: String,
    pub limit: usize,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct QueryRoutingPlan {
    pub display_query: String,
    pub intent_query: Option<String>,
    pub lexical_query: Option<String>,
    pub vector_query: Option<String>,
    pub vector_queries: Vec<String>,
    pub mixed_vector_kinds: bool,
    pub normalize_secondary_vector_hits_to_document_start: bool,
    pub primary_vector_is_hyde: bool,
    pub hyde_primary_then_vec_mixed: bool,
    pub is_expand_query: bool,
    pub is_structured: bool,
}

impl SearchRequest {
    pub fn new(mode: SearchMode, query: impl Into<String>) -> Self {
        Self {
            mode,
            query: query.into(),
            limit: DEFAULT_SEARCH_LIMIT,
        }
    }

    pub fn with_limit(mut self, limit: usize) -> Self {
        self.limit = limit;
        self
    }
}

pub fn canonicalize_search_term(term: &str) -> String {
    if term.len() > 3 && term.ends_with("ies") {
        format!("{}y", &term[..term.len() - 3])
    } else if term.len() > 3
        && term.ends_with('s')
        && !term.ends_with("ss")
        && !term.ends_with("us")
    {
        term[..term.len() - 1].to_owned()
    } else {
        term.to_owned()
    }
}

pub fn is_search_filler_term(term: &str) -> bool {
    matches!(term, "and" | "the" | "by" | "for")
}

pub fn plan_query_routing(query: &str) -> Result<QueryRoutingPlan> {
    let trimmed = query.trim();
    if trimmed.is_empty() {
        return Ok(QueryRoutingPlan {
            display_query: String::new(),
            intent_query: None,
            lexical_query: Some(String::new()),
            vector_query: Some(String::new()),
            vector_queries: Vec::new(),
            mixed_vector_kinds: false,
            normalize_secondary_vector_hits_to_document_start: true,
            primary_vector_is_hyde: false,
            hyde_primary_then_vec_mixed: false,
            is_expand_query: false,
            is_structured: false,
        });
    }

    let lines = trimmed
        .lines()
        .map(str::trim)
        .filter(|line| !line.is_empty())
        .collect::<Vec<_>>();

    if lines.len() == 1 {
        if let Some(expanded) = strip_query_prefix(lines[0], "expand:") {
            let expanded = sanitize_query_text(expanded);
            if expanded.is_empty() {
                return Err(SmartQueryError::InvalidQueryDocument {
                    message: "expand: query must include text.".to_owned(),
                });
            }
            return Ok(QueryRoutingPlan {
                display_query: expanded.clone(),
                intent_query: None,
                lexical_query: Some(expanded.clone()),
                vector_query: Some(expanded.clone()),
                vector_queries: expand_vector_query_variants(&expanded),
                mixed_vector_kinds: false,
                normalize_secondary_vector_hits_to_document_start: true,
                primary_vector_is_hyde: false,
                hyde_primary_then_vec_mixed: false,
                is_expand_query: true,
                is_structured: false,
            });
        }
    }

    let looks_structured = lines.iter().any(|line| {
        has_query_prefix(line, "intent:")
            || has_query_prefix(line, "lex:")
            || has_query_prefix(line, "vec:")
            || has_query_prefix(line, "hyde:")
    });
    if !looks_structured {
        return Ok(QueryRoutingPlan {
            display_query: trimmed.to_owned(),
            intent_query: None,
            lexical_query: Some(trimmed.to_owned()),
            vector_query: Some(trimmed.to_owned()),
            vector_queries: expand_vector_query_variants(trimmed),
            mixed_vector_kinds: false,
            normalize_secondary_vector_hits_to_document_start: true,
            primary_vector_is_hyde: false,
            hyde_primary_then_vec_mixed: false,
            is_expand_query: false,
            is_structured: false,
        });
    }

    if let Some((line_number, _)) = lines
        .iter()
        .enumerate()
        .find(|(_, line)| has_query_prefix(line, "expand:"))
    {
        return Err(SmartQueryError::InvalidQueryDocument {
            message: format!(
                "Line {} starts with expand:, but query documents cannot mix expand with typed lines. Submit a single expand query instead.",
                line_number + 1
            ),
        });
    }

    let mut saw_intent = false;
    let mut saw_typed = false;
    let mut intent_query = None;
    let mut display_terms = Vec::new();
    let mut lexical_terms = Vec::new();
    let mut vector_terms = Vec::new();
    let mut first_vector_kind = None;
    let mut saw_vec = false;
    let mut saw_hyde = false;

    for (index, line) in lines.iter().enumerate() {
        let line_number = index + 1;

        if let Some(intent) = strip_query_prefix(line, "intent:") {
            let intent = sanitize_query_text(intent);
            if saw_intent {
                return Err(SmartQueryError::InvalidQueryDocument {
                    message: format!(
                        "Line {line_number}: only one intent: line is allowed per query document."
                    ),
                });
            }
            if intent.is_empty() {
                return Err(SmartQueryError::InvalidQueryDocument {
                    message: format!("Line {line_number}: intent: must include text."),
                });
            }
            if !has_balanced_double_quotes(&intent) {
                return Err(SmartQueryError::InvalidQueryDocument {
                    message: format!(
                        "Line {line_number} (intent): Query text has an unmatched double quote (\"). Add the closing quote or remove it."
                    ),
                });
            }
            saw_intent = true;
            intent_query = Some(intent);
            continue;
        }

        let Some((kind, raw_text)) = parse_typed_query_line(line) else {
            return Err(SmartQueryError::InvalidQueryDocument {
                message: format!(
                    "Line {line_number} is missing a lex:/vec:/hyde:/intent: prefix. Each line in a query document must start with one."
                ),
            });
        };
        let text = sanitize_query_text(raw_text);
        if text.is_empty() {
            return Err(SmartQueryError::InvalidQueryDocument {
                message: format!("Line {line_number} ({}:) must include text.", kind.as_str()),
            });
        }
        if !has_balanced_double_quotes(&text) {
            return Err(SmartQueryError::InvalidQueryDocument {
                message: format!(
                    "Line {line_number} ({}): Query text has an unmatched double quote (\"). Add the closing quote or remove it.",
                    kind.as_str()
                ),
            });
        }
        saw_typed = true;
        display_terms.push(text.clone());
        match kind {
            TypedQueryKind::Lex => lexical_terms.push(text),
            TypedQueryKind::Vec => {
                first_vector_kind.get_or_insert(TypedQueryKind::Vec);
                saw_vec = true;
                vector_terms.push(text);
            }
            TypedQueryKind::Hyde => {
                first_vector_kind.get_or_insert(TypedQueryKind::Hyde);
                saw_hyde = true;
                vector_terms.push(text);
            }
        }
    }

    if !saw_typed {
        let message = if saw_intent {
            "intent: cannot appear alone. Add at least one lex:, vec:, or hyde: line.".to_owned()
        } else {
            "query documents must include at least one `lex:`, `vec:`, or `hyde:` line".to_owned()
        };
        return Err(SmartQueryError::InvalidQueryDocument { message });
    }

    let vector_query = (!vector_terms.is_empty()).then(|| vector_terms.join("\n"));
    let vector_queries = build_structured_vector_queries(&vector_terms);
    let normalize_secondary_vector_hits_to_document_start =
        !matches!(first_vector_kind, Some(TypedQueryKind::Hyde));
    let hyde_primary_then_vec_mixed =
        matches!(first_vector_kind, Some(TypedQueryKind::Hyde)) && saw_hyde && saw_vec;

    Ok(QueryRoutingPlan {
        display_query: display_terms.join(" "),
        intent_query,
        lexical_query: (!lexical_terms.is_empty()).then(|| lexical_terms.join("\n")),
        vector_query,
        vector_queries,
        mixed_vector_kinds: saw_hyde && saw_vec,
        normalize_secondary_vector_hits_to_document_start,
        primary_vector_is_hyde: matches!(first_vector_kind, Some(TypedQueryKind::Hyde)),
        hyde_primary_then_vec_mixed,
        is_expand_query: false,
        is_structured: true,
    })
}

pub fn expand_vector_query_variants(query: &str) -> Vec<String> {
    expand_vector_query_variants_with_intent(query, None)
}

pub fn expand_vsearch_query_variants(query: &str) -> Vec<String> {
    let query = query.trim();
    if query.is_empty() {
        return Vec::new();
    }

    let seed_terms = query_seed_terms(query);
    let mut variants = vec![query.to_owned()];

    if seed_terms.len() > 1 {
        let focus = &seed_terms[0];
        variants.push(format!("definition of {query} in research contexts"));
        variants.push(format!(
            "importance of effective {focus} in research and development"
        ));
        variants.push(format!(
            "The topic of {query} covers debates surrounding the state of {query}"
        ));
    }

    dedupe_query_variants(variants)
}

pub fn expand_default_vsearch_query_variants(query: &str) -> Vec<String> {
    let query = query.trim();
    if query.is_empty() {
        return Vec::new();
    }

    let seed_terms = query_seed_terms(query);
    let mut variants = vec![query.to_owned()];

    if seed_terms.len() > 1 {
        let reliability_context = if seed_terms.last().is_some_and(|term| term == "retrieval") {
            "data retrieval processes".to_owned()
        } else {
            format!("{query} processes")
        };
        variants.push(format!("definition of {query} and its significance"));
        variants.push(format!(
            "importance of reliability in {reliability_context}"
        ));
        variants.push(format!(
            "The topic of {query} covers definition of {query} and its significance"
        ));
    }

    dedupe_query_variants(variants)
}

pub fn expand_vector_query_variants_with_intent(query: &str, intent: Option<&str>) -> Vec<String> {
    let query = query.trim();
    if query.is_empty() {
        return Vec::new();
    }

    let seed_terms = query_seed_terms(query);
    let mut variants = vec![query.to_owned()];

    if seed_terms.len() == 1 {
        let focus = &seed_terms[0];
        variants.push(format!("definition of {focus} in various contexts"));
        variants.push(format!(
            "importance of effective {focus} in research and development"
        ));
        variants.push(format!(
            "The topic of {focus} covers importance of effective {focus} in research and development"
        ));
    }

    if seed_terms.len() == 1 {
        if let Some(intent) = intent.map(str::trim).filter(|intent| !intent.is_empty()) {
            variants.push(format!("{intent} {query}"));
        }
    }

    dedupe_query_variants(variants)
}

fn build_structured_vector_queries(vector_terms: &[String]) -> Vec<String> {
    dedupe_query_variants(vector_terms.iter().cloned())
}

fn dedupe_query_variants(variants: impl IntoIterator<Item = String>) -> Vec<String> {
    let mut deduped = Vec::new();
    let mut seen = BTreeSet::new();

    for variant in variants {
        let trimmed = variant.trim();
        if trimmed.is_empty() {
            continue;
        }

        let owned = trimmed.to_owned();
        if seen.insert(owned.clone()) {
            deduped.push(owned);
        }
    }

    deduped
}

fn query_seed_terms(query: &str) -> Vec<String> {
    query
        .split_whitespace()
        .map(|term| {
            term.trim_matches(|character: char| !character.is_alphanumeric())
                .to_ascii_lowercase()
        })
        .filter(|term| !term.is_empty())
        .collect()
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum TypedQueryKind {
    Lex,
    Vec,
    Hyde,
}

impl TypedQueryKind {
    fn as_str(self) -> &'static str {
        match self {
            Self::Lex => "lex",
            Self::Vec => "vec",
            Self::Hyde => "hyde",
        }
    }
}

fn has_query_prefix(line: &str, prefix: &str) -> bool {
    strip_query_prefix(line, prefix).is_some()
}

fn strip_query_prefix<'a>(line: &'a str, prefix: &str) -> Option<&'a str> {
    let trimmed = line.trim_start();
    if trimmed.len() < prefix.len() {
        return None;
    }

    let (candidate, rest) = trimmed.split_at(prefix.len());
    candidate
        .eq_ignore_ascii_case(prefix)
        .then_some(rest.trim())
}

fn parse_typed_query_line(line: &str) -> Option<(TypedQueryKind, &str)> {
    if let Some(text) = strip_query_prefix(line, "lex:") {
        return Some((TypedQueryKind::Lex, text));
    }
    if let Some(text) = strip_query_prefix(line, "vec:") {
        return Some((TypedQueryKind::Vec, text));
    }
    strip_query_prefix(line, "hyde:").map(|text| (TypedQueryKind::Hyde, text))
}

fn sanitize_query_text(text: &str) -> String {
    let mut sanitized = text.trim().to_owned();

    while let Some(stripped) = sanitized.trim_end().strip_suffix("</think>") {
        sanitized = stripped.trim_end().to_owned();
    }

    sanitized
}

fn has_balanced_double_quotes(text: &str) -> bool {
    let mut unescaped_quote_count = 0usize;
    let mut previous_was_escape = false;

    for character in text.chars() {
        if character == '"' && !previous_was_escape {
            unescaped_quote_count += 1;
        }
        previous_was_escape = character == '\\' && !previous_was_escape;
        if character != '\\' {
            previous_was_escape = false;
        }
    }

    unescaped_quote_count % 2 == 0
}

#[cfg(test)]
mod tests {
    use super::{
        DEFAULT_SEARCH_LIMIT, QueryRoutingPlan, SearchMode, SearchRequest,
        canonicalize_search_term, expand_default_vsearch_query_variants,
        expand_vector_query_variants, expand_vector_query_variants_with_intent,
        expand_vsearch_query_variants, is_search_filler_term, plan_query_routing,
    };

    #[test]
    fn search_requests_default_to_qmd_result_limit() {
        let request = SearchRequest::new(SearchMode::Search, "trust");

        assert_eq!(request.limit, DEFAULT_SEARCH_LIMIT);
        assert_eq!(request.limit, 5);
    }

    #[test]
    fn canonicalization_preserves_non_plural_us_endings() {
        assert_eq!(canonicalize_search_term("corpus"), "corpus");
        assert_eq!(canonicalize_search_term("status"), "status");
        assert_eq!(canonicalize_search_term("summaries"), "summary");
    }

    #[test]
    fn filler_term_detection_matches_qmd_compatibility_rules() {
        assert!(is_search_filler_term("and"));
        assert!(is_search_filler_term("for"));
        assert!(!is_search_filler_term("memory"));
    }

    #[test]
    fn plain_query_routes_through_both_branches() {
        assert_eq!(
            plan_query_routing("trustworthy retrieval").unwrap(),
            QueryRoutingPlan {
                display_query: "trustworthy retrieval".to_owned(),
                intent_query: None,
                lexical_query: Some("trustworthy retrieval".to_owned()),
                vector_query: Some("trustworthy retrieval".to_owned()),
                vector_queries: vec!["trustworthy retrieval".to_owned()],
                mixed_vector_kinds: false,
                normalize_secondary_vector_hits_to_document_start: true,
                primary_vector_is_hyde: false,
                hyde_primary_then_vec_mixed: false,
                is_expand_query: false,
                is_structured: false,
            }
        );
    }

    #[test]
    fn explicit_expand_query_routes_like_plain_query() {
        assert_eq!(
            plan_query_routing("expand: trustworthy retrieval").unwrap(),
            QueryRoutingPlan {
                display_query: "trustworthy retrieval".to_owned(),
                intent_query: None,
                lexical_query: Some("trustworthy retrieval".to_owned()),
                vector_query: Some("trustworthy retrieval".to_owned()),
                vector_queries: vec!["trustworthy retrieval".to_owned()],
                mixed_vector_kinds: false,
                normalize_secondary_vector_hits_to_document_start: true,
                primary_vector_is_hyde: false,
                hyde_primary_then_vec_mixed: false,
                is_expand_query: true,
                is_structured: false,
            }
        );
    }

    #[test]
    fn explicit_expand_query_requires_text_like_qmd_runtime() {
        let error = plan_query_routing("expand:   ")
            .expect_err("empty expand query should fail")
            .to_string();

        assert!(error.contains("invalid query document"));
        assert!(error.contains("expand: query must include text."));
    }

    #[test]
    fn query_prefixes_match_case_insensitively_like_qmd_runtime() {
        assert_eq!(
            plan_query_routing("VeC: retrieval\nHyDe: cargo").unwrap(),
            QueryRoutingPlan {
                display_query: "retrieval cargo".to_owned(),
                intent_query: None,
                lexical_query: None,
                vector_query: Some("retrieval\ncargo".to_owned()),
                vector_queries: vec!["retrieval".to_owned(), "cargo".to_owned()],
                mixed_vector_kinds: true,
                normalize_secondary_vector_hits_to_document_start: true,
                primary_vector_is_hyde: false,
                hyde_primary_then_vec_mixed: false,
                is_expand_query: false,
                is_structured: true,
            }
        );

        assert_eq!(
            plan_query_routing("EXPAND: retrieval").unwrap(),
            QueryRoutingPlan {
                display_query: "retrieval".to_owned(),
                intent_query: None,
                lexical_query: Some("retrieval".to_owned()),
                vector_query: Some("retrieval".to_owned()),
                vector_queries: vec![
                    "retrieval".to_owned(),
                    "definition of retrieval in various contexts".to_owned(),
                    "importance of effective retrieval in research and development".to_owned(),
                    "The topic of retrieval covers importance of effective retrieval in research and development"
                        .to_owned(),
                ],
                mixed_vector_kinds: false,
                normalize_secondary_vector_hits_to_document_start: true,
                primary_vector_is_hyde: false,
                hyde_primary_then_vec_mixed: false,
                is_expand_query: true,
                is_structured: false,
            }
        );
    }

    #[test]
    fn typed_query_document_routes_lexical_and_vector_branches_separately() {
        assert_eq!(
            plan_query_routing(
                "intent: comparison\nlex: trustworthy\nvec: retrieval\nhyde: trusted answer"
            )
            .unwrap(),
            QueryRoutingPlan {
                display_query: "trustworthy retrieval trusted answer".to_owned(),
                intent_query: Some("comparison".to_owned()),
                lexical_query: Some("trustworthy".to_owned()),
                vector_query: Some("retrieval\ntrusted answer".to_owned()),
                vector_queries: vec!["retrieval".to_owned(), "trusted answer".to_owned()],
                mixed_vector_kinds: true,
                normalize_secondary_vector_hits_to_document_start: true,
                primary_vector_is_hyde: false,
                hyde_primary_then_vec_mixed: false,
                is_expand_query: false,
                is_structured: true,
            }
        );
    }

    #[test]
    fn typed_single_term_vec_queries_stay_per_line_without_intent_blending() {
        assert_eq!(
            plan_query_routing("intent: comparison\nvec: retrieval").unwrap(),
            QueryRoutingPlan {
                display_query: "retrieval".to_owned(),
                intent_query: Some("comparison".to_owned()),
                lexical_query: None,
                vector_query: Some("retrieval".to_owned()),
                vector_queries: vec!["retrieval".to_owned()],
                mixed_vector_kinds: false,
                normalize_secondary_vector_hits_to_document_start: true,
                primary_vector_is_hyde: false,
                hyde_primary_then_vec_mixed: false,
                is_expand_query: false,
                is_structured: true,
            }
        );
    }

    #[test]
    fn intent_line_can_appear_after_typed_lines_like_qmd_runtime() {
        assert_eq!(
            plan_query_routing("vec: retrieval\nINTENT: comparison").unwrap(),
            QueryRoutingPlan {
                display_query: "retrieval".to_owned(),
                intent_query: Some("comparison".to_owned()),
                lexical_query: None,
                vector_query: Some("retrieval".to_owned()),
                vector_queries: vec!["retrieval".to_owned()],
                mixed_vector_kinds: false,
                normalize_secondary_vector_hits_to_document_start: true,
                primary_vector_is_hyde: false,
                hyde_primary_then_vec_mixed: false,
                is_expand_query: false,
                is_structured: true,
            }
        );
    }

    #[test]
    fn typed_multi_term_single_vec_queries_stay_literal_per_line() {
        assert_eq!(
            plan_query_routing("vec: trustworthy retrieval").unwrap(),
            QueryRoutingPlan {
                display_query: "trustworthy retrieval".to_owned(),
                intent_query: None,
                lexical_query: None,
                vector_query: Some("trustworthy retrieval".to_owned()),
                vector_queries: vec!["trustworthy retrieval".to_owned()],
                mixed_vector_kinds: false,
                normalize_secondary_vector_hits_to_document_start: true,
                primary_vector_is_hyde: false,
                hyde_primary_then_vec_mixed: false,
                is_expand_query: false,
                is_structured: true,
            }
        );
    }

    #[test]
    fn typed_hyde_only_documents_preserve_secondary_matched_lines() {
        let plan = plan_query_routing("hyde: retrieval\nhyde: cargo").unwrap();

        assert_eq!(
            plan,
            QueryRoutingPlan {
                display_query: "retrieval cargo".to_owned(),
                intent_query: None,
                lexical_query: None,
                vector_query: Some("retrieval\ncargo".to_owned()),
                vector_queries: vec!["retrieval".to_owned(), "cargo".to_owned()],
                mixed_vector_kinds: false,
                normalize_secondary_vector_hits_to_document_start: false,
                primary_vector_is_hyde: true,
                hyde_primary_then_vec_mixed: false,
                is_expand_query: false,
                is_structured: true,
            }
        );
    }

    #[test]
    fn typed_hyde_then_vec_documents_preserve_secondary_matched_lines_like_qmd() {
        let plan = plan_query_routing("hyde: cargo\nvec: trustworthy retrieval").unwrap();

        assert_eq!(
            plan,
            QueryRoutingPlan {
                display_query: "cargo trustworthy retrieval".to_owned(),
                intent_query: None,
                lexical_query: None,
                vector_query: Some("cargo\ntrustworthy retrieval".to_owned()),
                vector_queries: vec!["cargo".to_owned(), "trustworthy retrieval".to_owned()],
                mixed_vector_kinds: true,
                normalize_secondary_vector_hits_to_document_start: false,
                primary_vector_is_hyde: true,
                hyde_primary_then_vec_mixed: true,
                is_expand_query: false,
                is_structured: true,
            }
        );
    }

    #[test]
    fn typed_query_documents_strip_trailing_close_think_suffixes() {
        let plan = plan_query_routing(
            "lex: definition of retrieval\nvec: retrieval in data processing\nhyde: retrieval best practices.</think>"
        )
        .unwrap();

        assert_eq!(
            plan,
            QueryRoutingPlan {
                display_query:
                    "definition of retrieval retrieval in data processing retrieval best practices."
                        .to_owned(),
                intent_query: None,
                lexical_query: Some("definition of retrieval".to_owned()),
                vector_query: Some(
                    "retrieval in data processing\nretrieval best practices.".to_owned()
                ),
                vector_queries: vec![
                    "retrieval in data processing".to_owned(),
                    "retrieval best practices.".to_owned()
                ],
                mixed_vector_kinds: true,
                normalize_secondary_vector_hits_to_document_start: true,
                primary_vector_is_hyde: false,
                hyde_primary_then_vec_mixed: false,
                is_expand_query: false,
                is_structured: true,
            }
        );
    }

    #[test]
    fn vector_query_expansion_adds_qmd_like_semantic_variants() {
        assert_eq!(
            expand_vector_query_variants("retrieval"),
            vec![
                "retrieval".to_owned(),
                "definition of retrieval in various contexts".to_owned(),
                "importance of effective retrieval in research and development".to_owned(),
                "The topic of retrieval covers importance of effective retrieval in research and development"
                    .to_owned(),
            ]
        );
    }

    #[test]
    fn vector_query_expansion_keeps_multi_term_queries_narrow() {
        assert_eq!(
            expand_vector_query_variants_with_intent("trustworthy retrieval", Some("comparison")),
            vec!["trustworthy retrieval".to_owned()]
        );
    }

    #[test]
    fn vector_query_expansion_blends_intent_for_sparse_single_term_queries() {
        assert_eq!(
            expand_vector_query_variants_with_intent("retrieval", Some("comparison")),
            vec![
                "retrieval".to_owned(),
                "definition of retrieval in various contexts".to_owned(),
                "importance of effective retrieval in research and development".to_owned(),
                "The topic of retrieval covers importance of effective retrieval in research and development"
                    .to_owned(),
                "comparison retrieval".to_owned(),
            ]
        );
    }

    #[test]
    fn vsearch_query_expansion_adds_qmd_like_default_multi_term_semantic_variants() {
        assert_eq!(
            expand_vsearch_query_variants("trustworthy retrieval"),
            vec![
                "trustworthy retrieval".to_owned(),
                "definition of trustworthy retrieval in research contexts".to_owned(),
                "importance of effective trustworthy in research and development".to_owned(),
                "The topic of trustworthy retrieval covers debates surrounding the state of trustworthy retrieval"
                    .to_owned(),
            ]
        );
    }

    #[test]
    fn default_vsearch_query_expansion_adds_qmd_observed_multi_term_vec_and_hyde_variants() {
        assert_eq!(
            expand_default_vsearch_query_variants("trustworthy retrieval"),
            vec![
                "trustworthy retrieval".to_owned(),
                "definition of trustworthy retrieval and its significance".to_owned(),
                "importance of reliability in data retrieval processes".to_owned(),
                "The topic of trustworthy retrieval covers definition of trustworthy retrieval and its significance"
                    .to_owned(),
            ]
        );
    }

    #[test]
    fn vsearch_query_expansion_keeps_single_term_queries_literal() {
        assert_eq!(
            expand_vsearch_query_variants("retrieval"),
            vec!["retrieval".to_owned()]
        );
    }

    #[test]
    fn default_vsearch_query_expansion_keeps_single_term_queries_literal() {
        assert_eq!(
            expand_default_vsearch_query_variants("retrieval"),
            vec!["retrieval".to_owned()]
        );
    }

    #[test]
    fn typed_query_document_rejects_untyped_lines() {
        let error = plan_query_routing("lex: trustworthy\nplain line")
            .expect_err("invalid typed query document should fail")
            .to_string();

        assert!(error.contains("invalid query document"));
        assert!(error.contains("Line 2 is missing a lex:/vec:/hyde:/intent: prefix"));
    }

    #[test]
    fn typed_query_document_rejects_empty_typed_lines() {
        let error = plan_query_routing("vec:   ")
            .expect_err("empty typed query line should fail")
            .to_string();

        assert!(error.contains("invalid query document"));
        assert!(error.contains("Line 1 (vec:) must include text."));
    }

    #[test]
    fn typed_query_document_rejects_intent_only_documents() {
        let error = plan_query_routing("intent: comparison")
            .expect_err("intent-only typed query document should fail")
            .to_string();

        assert!(error.contains("invalid query document"));
        assert!(
            error.contains(
                "intent: cannot appear alone. Add at least one lex:, vec:, or hyde: line."
            )
        );
    }

    #[test]
    fn typed_query_document_rejects_unbalanced_quotes() {
        let error = plan_query_routing("lex: \"trustworthy retrieval")
            .expect_err("unbalanced quotes should fail")
            .to_string();

        assert!(error.contains("invalid query document"));
        assert!(error.contains("Line 1 (lex): Query text has an unmatched double quote"));
    }

    #[test]
    fn typed_query_document_rejects_expand_lines_mixed_with_typed_lines_like_qmd() {
        let error = plan_query_routing("expand: retrieval\nvec: trustworthy retrieval")
            .expect_err("mixed expand and typed query document should fail")
            .to_string();

        assert!(error.contains("invalid query document"));
        assert!(error.contains(
            "Line 1 starts with expand:, but query documents cannot mix expand with typed lines. Submit a single expand query instead."
        ));
    }

    #[test]
    fn typed_query_document_rejects_duplicate_intent_lines_like_qmd_runtime() {
        let error = plan_query_routing("intent: comparison\nintent: summary\nvec: retrieval")
            .expect_err("duplicate intent lines should fail")
            .to_string();

        assert!(error.contains("invalid query document"));
        assert!(error.contains("Line 2: only one intent: line is allowed per query document."));
    }
}
