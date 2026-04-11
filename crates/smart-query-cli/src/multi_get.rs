use std::{collections::BTreeSet, path::Path};

use glob::Pattern;
use smart_query_core::{DocumentSlice, TextDocument};

use crate::search::{extract_markdown_title, fallback_title_from_path};

pub(crate) fn expand_multi_get_targets(targets: &[String]) -> Vec<String> {
    targets
        .iter()
        .flat_map(|target| target.split(','))
        .map(str::trim)
        .filter(|target| !target.is_empty())
        .map(str::to_owned)
        .collect()
}

pub(crate) fn collect_missing_multi_get_targets(targets: &[String]) -> Result<Vec<String>, String> {
    targets
        .iter()
        .map(|target| {
            let reference = ParsedTargetReference::parse(target)?;
            Ok((!reference.is_glob() && reference.start_line.is_some()).then(|| target.clone()))
        })
        .collect::<Result<Vec<_>, _>>()
        .map(|targets| targets.into_iter().flatten().collect())
}

pub(crate) fn resolve_multi_get_targets(
    documents: &[TextDocument],
    targets: &[String],
    collection_name: Option<&str>,
) -> Result<Vec<ResolvedMultiGetTarget>, String> {
    let mut resolved = Vec::new();

    for target in targets {
        let reference = ParsedTargetReference::parse(target)?;
        if !reference.is_glob() {
            resolved.push(ResolvedMultiGetTarget {
                slice_target: target.clone(),
                markdown_heading: target.clone(),
            });
            continue;
        }

        let pattern = Pattern::new(reference.match_path()).map_err(|error| {
            format!(
                "invalid multi-get glob pattern `{}`: {error}",
                reference.raw_path()
            )
        })?;

        let matches = documents
            .iter()
            .filter(|document| reference.matches_document(document, &pattern, collection_name))
            .map(|document| ResolvedMultiGetTarget {
                slice_target: reference.render_document_target(document, collection_name),
                markdown_heading: reference.render_markdown_heading(document, collection_name),
            })
            .collect::<Vec<_>>();

        let mut matches = matches;
        matches.sort_by(|left, right| {
            multi_get_glob_sort_key(left).cmp(&multi_get_glob_sort_key(right))
        });

        if matches.is_empty() {
            return Err(format!("No files matched pattern: {}", target));
        }

        resolved.extend(matches);
    }

    Ok(resolved)
}

fn multi_get_glob_sort_key(target: &ResolvedMultiGetTarget) -> (usize, &str) {
    (
        Path::new(&target.markdown_heading).components().count(),
        target.markdown_heading.as_str(),
    )
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub(crate) struct ResolvedMultiGetTarget {
    pub(crate) slice_target: String,
    pub(crate) markdown_heading: String,
}

pub(crate) fn render_multi_get_markdown(
    slices: &[DocumentSlice],
    targets: &[ResolvedMultiGetTarget],
    documents: &[TextDocument],
) -> Result<String, String> {
    if slices.len() != targets.len() {
        return Err(format!(
            "multi-get markdown rendering expected {} headings for {} slices",
            targets.len(),
            slices.len()
        ));
    }

    slices
        .iter()
        .zip(targets.iter())
        .map(|(slice, target)| {
            let document = documents
                .iter()
                .find(|document| document.path().display().to_string() == slice.source.path)
                .ok_or_else(|| {
                    format!(
                        "failed to find source document for multi-get slice `{}`",
                        slice.source.path
                    )
                })?;
            let heading = target.markdown_heading.as_str();
            let title = extract_markdown_title(document.text())
                .unwrap_or_else(|| fallback_title_from_path(document.collection_path()));
            let truncated_lines = document.line_count().saturating_sub(slice.source.end_line);
            let mut snippet = slice.snippet.clone();
            if truncated_lines == 0 && !snippet.ends_with('\n') {
                snippet.push('\n');
            }
            let truncation = if truncated_lines > 0 {
                format!("\n\n[... truncated {truncated_lines} more lines]")
            } else {
                String::new()
            };

            Ok(format!(
                "## {heading}\n\n**Title:** {title}\n\n```\n{}{truncation}\n```",
                snippet
            ))
        })
        .collect::<Result<Vec<_>, _>>()
        .map(|sections| sections.join("\n\n"))
}

pub(crate) fn collection_name_from_targets(targets: &[String]) -> Result<Option<String>, String> {
    let collections = targets
        .iter()
        .filter_map(|target| collection_name_from_target(target))
        .collect::<BTreeSet<_>>();

    if collections.len() > 1 {
        return Err(format!(
            "smart-query currently supports one collection per command, but received {}",
            collections.into_iter().collect::<Vec<_>>().join(", ")
        ));
    }

    Ok(collections.into_iter().next())
}

pub(crate) fn collection_name_from_target(target: &str) -> Option<String> {
    target
        .strip_prefix("qmd://")
        .and_then(|rest| rest.split_once('/'))
        .map(|(collection, _)| collection.to_owned())
}

#[derive(Debug)]
pub(crate) struct ParsedTargetReference {
    raw_path: String,
    match_path: String,
    start_line: Option<usize>,
    qmd_collection: Option<String>,
}

fn contains_glob_pattern(path: &str) -> bool {
    path.contains('*') || path.contains('?') || path.contains('[')
}

impl ParsedTargetReference {
    pub(crate) fn parse(target: &str) -> Result<Self, String> {
        let (raw_path, start_line) = match target.rsplit_once(':') {
            Some((path, line_text))
                if !path.is_empty()
                    && line_text.chars().all(|ch| ch.is_ascii_digit())
                    && !contains_glob_pattern(path) =>
            {
                let start_line = line_text.parse::<usize>().map_err(|error| {
                    format!("invalid multi-get line reference `{target}`: {error}")
                })?;
                (path.to_owned(), Some(start_line))
            }
            _ => (target.to_owned(), None),
        };

        let (qmd_collection, match_path) = match raw_path.strip_prefix("qmd://") {
            Some(rest) => match rest.split_once('/') {
                Some((collection, path)) => (Some(collection.to_owned()), path.to_owned()),
                None => {
                    return Err(format!(
                        "invalid qmd target `{raw_path}`; expected qmd://<collection>/<path>"
                    ));
                }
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

    fn raw_path(&self) -> &str {
        &self.raw_path
    }

    fn match_path(&self) -> &str {
        &self.match_path
    }

    fn is_glob(&self) -> bool {
        contains_glob_pattern(&self.match_path)
    }

    fn matches_document(
        &self,
        document: &TextDocument,
        pattern: &Pattern,
        collection_name: Option<&str>,
    ) -> bool {
        if self.qmd_collection.is_some() || collection_name.is_some() {
            pattern.matches_path(document.collection_path())
        } else {
            pattern.matches_path(document.path())
                || pattern.matches_path(document.collection_path())
        }
    }

    fn render_document_target(
        &self,
        document: &TextDocument,
        collection_name: Option<&str>,
    ) -> String {
        let base = match self.qmd_collection.as_deref().or(collection_name) {
            Some(collection) if self.qmd_collection.is_some() => {
                format!(
                    "qmd://{collection}/{}",
                    document.collection_path().display()
                )
            }
            Some(_) => document.collection_path().display().to_string(),
            None => document.path().display().to_string(),
        };

        match self.start_line {
            Some(start_line) => format!("{base}:{start_line}"),
            None => base,
        }
    }

    fn render_markdown_heading(
        &self,
        document: &TextDocument,
        collection_name: Option<&str>,
    ) -> String {
        if self.qmd_collection.is_some() || collection_name.is_some() {
            document.collection_path().display().to_string()
        } else {
            document.path().display().to_string()
        }
    }
}
