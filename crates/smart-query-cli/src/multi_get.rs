use std::{collections::BTreeSet, path::Path};

use glob::Pattern;
use serde::Serialize;
use smart_query_core::{DocumentSlice, ParsedTargetReference, TextDocument, qmd_glob_matches};

use crate::search::{extract_markdown_title, fallback_title_from_path};

pub(crate) fn expand_multi_get_targets(target: &str) -> Vec<String> {
    let split_targets = target
        .split(',')
        .map(str::trim)
        .filter(|target| !target.is_empty())
        .collect::<Vec<_>>();

    let contains_glob_target = split_targets.iter().any(|target| {
        ParsedTargetReference::parse(target)
            .ok()
            .is_some_and(|reference| reference.is_glob())
    });

    if split_targets.len() > 1 && contains_glob_target {
        vec![target.trim().to_owned()]
    } else {
        split_targets.into_iter().map(str::to_owned).collect()
    }
}

pub(crate) fn collect_missing_multi_get_targets(targets: &[String]) -> Result<Vec<String>, String> {
    targets
        .iter()
        .map(|target| {
            let reference =
                ParsedTargetReference::parse(target).map_err(|error| error.to_string())?;
            let is_single_explicit_line_suffixed_target =
                targets.len() == 1 && reference.start_line().is_some() && !reference.is_glob();

            Ok((!is_single_explicit_line_suffixed_target
                && !reference.is_glob()
                && reference.start_line().is_some())
            .then(|| target.clone()))
        })
        .collect::<Result<Vec<_>, _>>()
        .map(|targets| targets.into_iter().flatten().collect())
}

pub(crate) fn filter_runnable_multi_get_targets(
    targets: &[String],
) -> Result<(Vec<String>, Vec<String>), String> {
    let missing_targets = collect_missing_multi_get_targets(targets)?;
    let runnable_targets = targets
        .iter()
        .filter(|target| !missing_targets.iter().any(|missing| missing == *target))
        .cloned()
        .collect::<Vec<_>>();

    Ok((runnable_targets, missing_targets))
}

#[cfg(test)]
pub(crate) fn resolve_multi_get_targets(
    documents: &[TextDocument],
    targets: &[String],
    collection_name: Option<&str>,
) -> Result<Vec<ResolvedMultiGetTarget>, String> {
    Ok(plan_multi_get_targets(documents, targets, collection_name)?.targets)
}

fn plan_multi_get_targets_with_context(
    documents: &[TextDocument],
    targets: &[String],
    collection_name: Option<&str>,
    allow_single_explicit_target_rendering: bool,
) -> Result<ResolvedMultiGetPlan, String> {
    let mut resolved = Vec::new();
    let mut missing_explicit_targets = Vec::new();
    let single_explicit_target = allow_single_explicit_target_rendering
        && matches!(
            targets,
            [target]
                if ParsedTargetReference::parse(target)
                    .ok()
                    .is_some_and(|reference| !reference.is_glob())
        );

    for target in targets {
        let reference = ParsedTargetReference::parse(target).map_err(|error| error.to_string())?;
        if !reference.is_glob() {
            if targets.len() == 1 && reference.start_line().is_some() {
                return Err(format!("No files matched pattern: {target}"));
            }

            if !explicit_target_matches_any_document(&reference, documents, collection_name) {
                missing_explicit_targets.push(target.clone());
                continue;
            }

            resolved.push(ResolvedMultiGetTarget {
                slice_target: target.clone(),
                markdown_heading: render_explicit_markdown_heading(
                    &reference,
                    target,
                    collection_name,
                    single_explicit_target,
                ),
                files_entry: render_explicit_files_entry(
                    &reference,
                    collection_name,
                    single_explicit_target,
                ),
                was_explicit: true,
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
            .filter(|document| {
                parsed_target_matches_document(&reference, document, &pattern, collection_name)
            })
            .map(|document| ResolvedMultiGetTarget {
                slice_target: render_document_target(&reference, document, collection_name),
                markdown_heading: render_markdown_heading(&reference, document, collection_name),
                files_entry: render_files_entry(&reference, document, collection_name),
                was_explicit: false,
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

    Ok(ResolvedMultiGetPlan {
        targets: resolved,
        missing_explicit_targets,
    })
}

#[cfg(test)]
pub(crate) fn plan_multi_get_targets(
    documents: &[TextDocument],
    targets: &[String],
    collection_name: Option<&str>,
) -> Result<ResolvedMultiGetPlan, String> {
    plan_multi_get_targets_with_context(documents, targets, collection_name, true)
}

pub(crate) fn plan_multi_get_targets_for_requested_targets(
    documents: &[TextDocument],
    targets: &[String],
    collection_name: Option<&str>,
    requested_target_count: usize,
) -> Result<ResolvedMultiGetPlan, String> {
    plan_multi_get_targets_with_context(
        documents,
        targets,
        collection_name,
        requested_target_count == 1,
    )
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
    pub(crate) files_entry: String,
    pub(crate) was_explicit: bool,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub(crate) struct ResolvedMultiGetPlan {
    pub(crate) targets: Vec<ResolvedMultiGetTarget>,
    pub(crate) missing_explicit_targets: Vec<String>,
}

#[cfg(test)]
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
            let body = render_multi_get_body(document, slice);

            Ok(format!(
                "## {heading}\n\n**Title:** {title}\n\n```\n{body}\n```"
            ))
        })
        .collect::<Result<Vec<_>, _>>()
        .map(finalize_multi_get_markdown)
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
    ParsedTargetReference::parse(target)
        .ok()
        .and_then(|reference| reference.collection_name().map(str::to_owned))
}

fn parsed_target_matches_document(
    reference: &ParsedTargetReference,
    document: &TextDocument,
    pattern: &Pattern,
    collection_name: Option<&str>,
) -> bool {
    if reference.collection_name().is_some() || collection_name.is_some() {
        qmd_glob_matches(pattern, document.collection_path())
    } else {
        qmd_glob_matches(pattern, document.path())
            || qmd_glob_matches(pattern, document.collection_path())
    }
}

fn explicit_target_matches_any_document(
    reference: &ParsedTargetReference,
    documents: &[TextDocument],
    collection_name: Option<&str>,
) -> bool {
    let match_path = Path::new(reference.match_path());

    documents.iter().any(|document| {
        if reference.collection_name().is_some() || collection_name.is_some() {
            document.collection_path() == match_path
        } else {
            document.path() == match_path || document.collection_path() == match_path
        }
    })
}

fn render_document_target(
    reference: &ParsedTargetReference,
    document: &TextDocument,
    collection_name: Option<&str>,
) -> String {
    let base = match reference.collection_name().or(collection_name) {
        Some(collection) if reference.collection_name().is_some() => {
            format!(
                "qmd://{collection}/{}",
                document.collection_path().display()
            )
        }
        Some(_) => document.collection_path().display().to_string(),
        None => document.path().display().to_string(),
    };

    match reference.start_line() {
        Some(start_line) => format!("{base}:{start_line}"),
        None => base,
    }
}

fn render_markdown_heading(
    reference: &ParsedTargetReference,
    document: &TextDocument,
    collection_name: Option<&str>,
) -> String {
    if reference.collection_name().is_some() || collection_name.is_some() {
        document.collection_path().display().to_string()
    } else {
        document.path().display().to_string()
    }
}

fn render_explicit_markdown_heading(
    reference: &ParsedTargetReference,
    target: &str,
    collection_name: Option<&str>,
    single_explicit_target: bool,
) -> String {
    if single_explicit_target
        && (reference.collection_name().is_some() || collection_name.is_some())
    {
        reference.match_path().to_owned()
    } else if let Some(collection) = reference.collection_name().or(collection_name) {
        format!("qmd://{collection}/{}", reference.match_path())
    } else {
        target.to_owned()
    }
}

fn render_files_entry(
    reference: &ParsedTargetReference,
    document: &TextDocument,
    collection_name: Option<&str>,
) -> String {
    if reference.collection_name().is_some() || collection_name.is_some() {
        document.collection_path().display().to_string()
    } else {
        document.path().display().to_string()
    }
}

fn render_explicit_files_entry(
    reference: &ParsedTargetReference,
    collection_name: Option<&str>,
    single_explicit_target: bool,
) -> String {
    match reference.collection_name().or(collection_name) {
        Some(_) if single_explicit_target => reference.match_path().to_owned(),
        Some(collection) => format!("qmd://{collection}/{}", reference.match_path()),
        None => reference.match_path().to_owned(),
    }
}

#[cfg(test)]
pub(crate) fn render_multi_get_files(targets: &[ResolvedMultiGetTarget]) -> String {
    targets
        .iter()
        .map(|target| target.files_entry.as_str())
        .collect::<Vec<_>>()
        .join("\n")
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub(crate) enum MultiGetRenderEntry {
    Slice {
        target: ResolvedMultiGetTarget,
        slice: DocumentSlice,
    },
    Skipped {
        target: ResolvedMultiGetTarget,
        reason: String,
    },
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
struct MultiGetJsonBodyEntry {
    file: String,
    title: String,
    body: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
struct MultiGetJsonSkippedEntry {
    file: String,
    title: String,
    skipped: bool,
    reason: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
#[serde(untagged)]
enum MultiGetJsonEntry {
    Body(MultiGetJsonBodyEntry),
    Skipped(MultiGetJsonSkippedEntry),
}

#[derive(Debug, Clone, PartialEq, Eq)]
struct MultiGetBodyEntry {
    file: String,
    title: String,
    body: String,
}

#[derive(Debug, Clone, PartialEq, Eq)]
struct MultiGetSkippedEntry {
    file: String,
    title: String,
    reason: String,
}

pub(crate) fn find_multi_get_document<'a>(
    documents: &'a [TextDocument],
    target: &ResolvedMultiGetTarget,
    collection_name: Option<&str>,
) -> Result<&'a TextDocument, String> {
    let reference =
        ParsedTargetReference::parse(&target.slice_target).map_err(|error| error.to_string())?;
    let match_path = Path::new(reference.match_path());

    documents
        .iter()
        .find(|document| {
            if reference.collection_name().is_some() || collection_name.is_some() {
                document.collection_path() == match_path
            } else {
                document.path() == match_path || document.collection_path() == match_path
            }
        })
        .ok_or_else(|| {
            format!(
                "failed to find source document for multi-get target `{}`",
                target.slice_target
            )
        })
}

pub(crate) fn render_multi_get_markdown_entries(
    entries: &[MultiGetRenderEntry],
    documents: &[TextDocument],
) -> Result<String, String> {
    entries
        .iter()
        .map(|entry| match entry {
            MultiGetRenderEntry::Slice { target, slice } => {
                let document = documents
                    .iter()
                    .find(|document| document.path().display().to_string() == slice.source.path)
                    .ok_or_else(|| {
                        format!(
                            "failed to find source document for multi-get slice `{}`",
                            slice.source.path
                        )
                    })?;
                let title = extract_markdown_title(document.text())
                    .unwrap_or_else(|| fallback_title_from_path(document.collection_path()));
                let body = render_multi_get_body(document, slice);

                Ok(format!(
                    "## {}\n\n**Title:** {title}\n\n```\n{body}\n```",
                    target.markdown_heading
                ))
            }
            MultiGetRenderEntry::Skipped { target, reason } => {
                let title = multi_get_skipped_title(target);
                let title_block = if title == target.markdown_heading {
                    String::new()
                } else {
                    format!("\n\n**Title:** {title}")
                };

                Ok(format!(
                    "## {}{title_block}\n\n> {reason}",
                    target.markdown_heading
                ))
            }
        })
        .collect::<Result<Vec<_>, _>>()
        .map(finalize_multi_get_markdown)
}

fn finalize_multi_get_markdown(sections: Vec<String>) -> String {
    if sections.is_empty() {
        String::new()
    } else {
        format!("{}\n", sections.join("\n\n"))
    }
}

fn render_multi_get_body(document: &TextDocument, slice: &DocumentSlice) -> String {
    let truncated_lines = document.line_count().saturating_sub(slice.source.end_line);
    let mut body = slice.snippet.clone();

    if truncated_lines == 0 {
        if !body.ends_with('\n') {
            body.push('\n');
        }
        return body;
    }

    if multi_get_truncation_should_preserve_blank_line(document, slice.source.end_line)
        && !body.ends_with('\n')
    {
        body.push('\n');
    }

    format!("{body}\n\n[... truncated {truncated_lines} more lines]")
}

fn multi_get_truncation_should_preserve_blank_line(
    document: &TextDocument,
    end_line: usize,
) -> bool {
    if multi_get_line_is_blank(document, end_line) {
        return multi_get_has_nonblank_line_after(document, end_line);
    }

    let next_line = end_line.saturating_add(1);
    multi_get_line_is_blank(document, next_line)
        && multi_get_has_nonblank_line_after(document, next_line)
}

fn multi_get_has_nonblank_line_after(document: &TextDocument, line_number: usize) -> bool {
    ((line_number.saturating_add(1))..=document.line_count())
        .any(|candidate| !multi_get_line_is_blank(document, candidate))
}

fn multi_get_line_is_blank(document: &TextDocument, line_number: usize) -> bool {
    if line_number == 0 || line_number > document.line_count() {
        return false;
    }

    document
        .line_text(line_number)
        .is_ok_and(|line| line.trim().is_empty())
}

pub(crate) fn render_multi_get_files_entries(entries: &[MultiGetRenderEntry]) -> String {
    entries
        .iter()
        .map(|entry| match entry {
            MultiGetRenderEntry::Slice { target, .. } => target.files_entry.clone(),
            MultiGetRenderEntry::Skipped { target, .. } => {
                format!("{},[SKIPPED]", target.files_entry)
            }
        })
        .collect::<Vec<_>>()
        .join("\n")
}

pub(crate) fn render_multi_get_json_entries(
    entries: &[MultiGetRenderEntry],
    documents: &[TextDocument],
) -> Result<String, String> {
    let json_entries = entries
        .iter()
        .map(|entry| match entry {
            MultiGetRenderEntry::Slice { .. } => {
                build_multi_get_body_entry(entry, documents).map(|body| {
                    MultiGetJsonEntry::Body(MultiGetJsonBodyEntry {
                        file: body.file,
                        title: body.title,
                        body: body.body,
                    })
                })
            }
            MultiGetRenderEntry::Skipped { .. } => {
                build_multi_get_skipped_entry(entry).map(|skipped| {
                    MultiGetJsonEntry::Skipped(MultiGetJsonSkippedEntry {
                        file: skipped.file,
                        title: skipped.title,
                        skipped: true,
                        reason: skipped.reason,
                    })
                })
            }
        })
        .collect::<Result<Vec<_>, String>>()?;

    serde_json::to_string_pretty(&json_entries).map_err(|error| error.to_string())
}

pub(crate) fn render_multi_get_csv_entries(
    entries: &[MultiGetRenderEntry],
    documents: &[TextDocument],
) -> Result<String, String> {
    let mut lines = vec!["file,title,context,skipped,body".to_owned()];

    for entry in entries {
        match entry {
            MultiGetRenderEntry::Slice { .. } => {
                let body = build_multi_get_body_entry(entry, documents)?;
                lines.push(format!(
                    "{},{},,false,{}",
                    escape_csv_field(&body.file),
                    escape_csv_field(&body.title),
                    escape_csv_field(&body.body)
                ));
            }
            MultiGetRenderEntry::Skipped { .. } => {
                let skipped = build_multi_get_skipped_entry(entry)?;
                lines.push(format!(
                    "{},{},,true,{}",
                    escape_csv_field(&skipped.file),
                    escape_csv_field(&skipped.title),
                    escape_csv_field(&skipped.reason)
                ));
            }
        }
    }

    Ok(lines.join("\n"))
}

pub(crate) fn render_multi_get_xml_entries(
    entries: &[MultiGetRenderEntry],
    documents: &[TextDocument],
) -> Result<String, String> {
    let mut sections = Vec::with_capacity(entries.len() + 2);
    sections.push("<?xml version=\"1.0\" encoding=\"UTF-8\"?>".to_owned());
    sections.push("<documents>".to_owned());

    for entry in entries {
        match entry {
            MultiGetRenderEntry::Slice { .. } => {
                let body = build_multi_get_body_entry(entry, documents)?;
                sections.push(format!(
                    "  <document>\n    <file>{}</file>\n    <title>{}</title>\n    <body>{}</body>\n  </document>",
                    escape_xml_text(&body.file),
                    escape_xml_text(&body.title),
                    escape_xml_text(&body.body)
                ));
            }
            MultiGetRenderEntry::Skipped { .. } => {
                let skipped = build_multi_get_skipped_entry(entry)?;
                sections.push(format!(
                    "  <document>\n    <file>{}</file>\n    <title>{}</title>\n    <skipped>true</skipped>\n    <reason>{}</reason>\n  </document>",
                    escape_xml_text(&skipped.file),
                    escape_xml_text(&skipped.title),
                    escape_xml_text(&skipped.reason)
                ));
            }
        }
    }

    sections.push("</documents>".to_owned());
    Ok(sections.join("\n"))
}

pub(crate) fn multi_get_skip_reason(file: &str, size_bytes: usize, max_bytes: usize) -> String {
    format!(
        "File too large ({} > {}). Use 'qmd get {file}' to retrieve.",
        qmd_max_bytes_display(size_bytes),
        qmd_max_bytes_display(max_bytes)
    )
}

fn qmd_max_bytes_display(bytes: usize) -> String {
    format!("{}KB", (bytes + 512) / 1024)
}

fn multi_get_skipped_title(target: &ResolvedMultiGetTarget) -> String {
    ParsedTargetReference::parse(&target.slice_target)
        .ok()
        .and_then(|reference| {
            Path::new(reference.match_path())
                .file_name()
                .and_then(|name| name.to_str())
                .map(str::to_owned)
        })
        .or_else(|| {
            Path::new(&target.files_entry)
                .file_name()
                .and_then(|name| name.to_str())
                .map(str::to_owned)
        })
        .unwrap_or_else(|| target.files_entry.clone())
}

fn build_multi_get_body_entry(
    entry: &MultiGetRenderEntry,
    documents: &[TextDocument],
) -> Result<MultiGetBodyEntry, String> {
    let (target, slice) = match entry {
        MultiGetRenderEntry::Slice { target, slice } => (target, slice),
        MultiGetRenderEntry::Skipped { .. } => {
            return Err("expected multi-get slice entry while building body output".to_owned());
        }
    };

    let document = documents
        .iter()
        .find(|document| document.path().display().to_string() == slice.source.path)
        .ok_or_else(|| {
            format!(
                "failed to find source document for multi-get slice `{}`",
                slice.source.path
            )
        })?;
    let title = extract_markdown_title(document.text())
        .unwrap_or_else(|| fallback_title_from_path(document.collection_path()));
    let body = render_multi_get_body(document, slice);

    Ok(MultiGetBodyEntry {
        file: target.files_entry.clone(),
        title,
        body,
    })
}

fn build_multi_get_skipped_entry(
    entry: &MultiGetRenderEntry,
) -> Result<MultiGetSkippedEntry, String> {
    let (target, reason) = match entry {
        MultiGetRenderEntry::Skipped { target, reason } => (target, reason),
        MultiGetRenderEntry::Slice { .. } => {
            return Err(
                "expected skipped multi-get entry while building skipped output".to_owned(),
            );
        }
    };

    Ok(MultiGetSkippedEntry {
        file: target.files_entry.clone(),
        title: multi_get_skipped_title(target),
        reason: reason.clone(),
    })
}

fn escape_csv_field(value: &str) -> String {
    if value.contains([',', '\n', '\r', '"']) {
        format!("\"{}\"", value.replace('"', "\"\""))
    } else {
        value.to_owned()
    }
}

fn escape_xml_text(value: &str) -> String {
    value
        .replace('&', "&amp;")
        .replace('"', "&quot;")
        .replace('\'', "&apos;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
}
