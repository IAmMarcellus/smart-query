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
    pub lexical_query: Option<String>,
    pub vector_query: Option<String>,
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
            lexical_query: Some(String::new()),
            vector_query: Some(String::new()),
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
            return Ok(QueryRoutingPlan {
                display_query: expanded.to_owned(),
                lexical_query: Some(expanded.to_owned()),
                vector_query: Some(expanded.to_owned()),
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
            lexical_query: Some(trimmed.to_owned()),
            vector_query: Some(trimmed.to_owned()),
            is_structured: false,
        });
    }

    if lines.iter().any(|line| has_query_prefix(line, "expand:")) {
        return Err(SmartQueryError::InvalidQueryDocument {
            message: "standalone `expand:` queries cannot mix with typed query-document lines"
                .to_owned(),
        });
    }

    let mut saw_intent = false;
    let mut saw_typed = false;
    let mut display_terms = Vec::new();
    let mut lexical_terms = Vec::new();
    let mut vector_terms = Vec::new();

    for (index, line) in lines.iter().enumerate() {
        let line_number = index + 1;

        if let Some(intent) = strip_query_prefix(line, "intent:") {
            if index != 0 || saw_intent || saw_typed {
                return Err(SmartQueryError::InvalidQueryDocument {
                    message: "`intent:` is only supported as a single optional leading line"
                        .to_owned(),
                });
            }
            if intent.is_empty() {
                return Err(SmartQueryError::InvalidQueryDocument {
                    message: format!("Line {line_number} (intent:) must include text."),
                });
            }
            if !has_balanced_double_quotes(intent) {
                return Err(SmartQueryError::InvalidQueryDocument {
                    message: format!(
                        "Line {line_number} (intent): Query text has an unmatched double quote (\"). Add the closing quote or remove it."
                    ),
                });
            }
            saw_intent = true;
            continue;
        }

        let Some((kind, text)) = parse_typed_query_line(line) else {
            return Err(SmartQueryError::InvalidQueryDocument {
                message: format!(
                    "Line {line_number} is missing a lex:/vec:/hyde:/intent: prefix. Each line in a query document must start with one."
                ),
            });
        };
        if text.is_empty() {
            return Err(SmartQueryError::InvalidQueryDocument {
                message: format!("Line {line_number} ({}:) must include text.", kind.as_str()),
            });
        }
        if !has_balanced_double_quotes(text) {
            return Err(SmartQueryError::InvalidQueryDocument {
                message: format!(
                    "Line {line_number} ({}): Query text has an unmatched double quote (\"). Add the closing quote or remove it.",
                    kind.as_str()
                ),
            });
        }
        saw_typed = true;
        display_terms.push(text.to_owned());
        match kind {
            TypedQueryKind::Lex => lexical_terms.push(text.to_owned()),
            TypedQueryKind::Vec | TypedQueryKind::Hyde => vector_terms.push(text.to_owned()),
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

    Ok(QueryRoutingPlan {
        display_query: display_terms.join(" "),
        lexical_query: (!lexical_terms.is_empty()).then(|| lexical_terms.join("\n")),
        vector_query: (!vector_terms.is_empty()).then(|| vector_terms.join("\n")),
        is_structured: true,
    })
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
    line.trim_start().starts_with(prefix)
}

fn strip_query_prefix<'a>(line: &'a str, prefix: &str) -> Option<&'a str> {
    line.trim_start().strip_prefix(prefix).map(str::trim)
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
        canonicalize_search_term, is_search_filler_term, plan_query_routing,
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
                lexical_query: Some("trustworthy retrieval".to_owned()),
                vector_query: Some("trustworthy retrieval".to_owned()),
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
                lexical_query: Some("trustworthy retrieval".to_owned()),
                vector_query: Some("trustworthy retrieval".to_owned()),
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
                lexical_query: Some("trustworthy".to_owned()),
                vector_query: Some("retrieval\ntrusted answer".to_owned()),
                is_structured: true,
            }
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
}
