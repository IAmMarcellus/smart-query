use serde::{Deserialize, Serialize};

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

#[cfg(test)]
mod tests {
    use super::{
        DEFAULT_SEARCH_LIMIT, SearchMode, SearchRequest, canonicalize_search_term,
        is_search_filler_term,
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
}
