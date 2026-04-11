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

#[cfg(test)]
mod tests {
    use super::{DEFAULT_SEARCH_LIMIT, SearchMode, SearchRequest};

    #[test]
    fn search_requests_default_to_qmd_result_limit() {
        let request = SearchRequest::new(SearchMode::Search, "trust");

        assert_eq!(request.limit, DEFAULT_SEARCH_LIMIT);
        assert_eq!(request.limit, 5);
    }
}
