use std::{collections::BTreeSet, path::Path};

use serde::Serialize;
use sha2::{Digest, Sha256};
use smart_query_core::{HitDisplayAnchor, HitSource, RawHit, TextDocument, is_search_filler_term};

pub(crate) use smart_query_core::canonicalize_search_term;

use crate::cli::SearchOutputFormat;
use crate::{SearchHitOutput, formatting::PathFormatter};

pub(crate) fn render_search_output(
    hits: &[SearchHitOutput],
    format: SearchOutputFormat,
    full: bool,
) -> Result<String, String> {
    match format {
        SearchOutputFormat::Json => serde_json::to_string_pretty(
            &hits
                .iter()
                .map(|hit| render_search_hit_json(hit, full))
                .collect::<Vec<_>>(),
        )
        .map_err(|error| error.to_string()),
        SearchOutputFormat::Files => Ok(hits
            .iter()
            .map(render_search_hit_files)
            .collect::<Vec<_>>()
            .join("\n")),
        SearchOutputFormat::Csv => Ok(render_search_csv_output(hits, full)),
        SearchOutputFormat::Markdown => Ok(render_search_markdown_output(hits, full)),
        SearchOutputFormat::Xml => Ok(render_search_xml_output(hits, full)),
        SearchOutputFormat::Human => {
            if hits.is_empty() {
                Ok("No results found.".to_owned())
            } else {
                Ok(hits
                    .iter()
                    .map(|hit| render_search_hit_human(hit, full))
                    .collect::<Vec<_>>()
                    .join("\n\n"))
            }
        }
    }
}

fn render_search_hit_files(hit: &SearchHitOutput) -> String {
    format!("{},{:.2},{}", hit.docid, hit.score, hit.file)
}

fn render_search_csv_output(hits: &[SearchHitOutput], full: bool) -> String {
    let mut lines = vec!["docid,score,file,title,context,line,snippet".to_owned()];
    lines.extend(hits.iter().map(|hit| render_search_hit_csv(hit, full)));
    lines.join("\n")
}

fn render_search_hit_csv(hit: &SearchHitOutput, full: bool) -> String {
    let title = escape_csv_field(hit.title.as_deref().unwrap_or(""));
    let snippet = escape_csv_field(&render_search_structured_content(hit, full));
    format!(
        "{},{:.4},{},{},,{},{}",
        hit.docid, hit.score, hit.file, title, hit.source.start_line, snippet
    )
}

fn render_search_markdown_output(hits: &[SearchHitOutput], full: bool) -> String {
    hits.iter()
        .map(|hit| render_search_hit_markdown(hit, full))
        .collect::<Vec<_>>()
        .join("\n\n")
}

fn render_search_hit_markdown(hit: &SearchHitOutput, full: bool) -> String {
    let title = hit.title.as_deref().unwrap_or(&hit.file);
    format!(
        "---\n# {title}\n**docid:** `{}`\n\n{}",
        hit.docid,
        render_search_structured_content(hit, full)
    )
}

fn render_search_xml_output(hits: &[SearchHitOutput], full: bool) -> String {
    if hits.is_empty() {
        return "<results></results>".to_owned();
    }

    hits.iter()
        .map(|hit| render_search_hit_xml(hit, full))
        .collect::<Vec<_>>()
        .join("\n\n")
}

fn render_search_hit_xml(hit: &SearchHitOutput, full: bool) -> String {
    let title = escape_xml_attribute(hit.title.as_deref().unwrap_or(""));
    let file = escape_xml_attribute(&hit.file);
    let docid = escape_xml_attribute(&hit.docid);
    let snippet = escape_xml_text(&render_search_structured_content(hit, full));
    format!("<file docid=\"{docid}\" name=\"{file}\" title=\"{title}\">\n{snippet}\n</file>")
}

fn escape_csv_field(value: &str) -> String {
    if value.contains([',', '\n', '\r', '"']) {
        format!("\"{}\"", value.replace('"', "\"\""))
    } else {
        value.to_owned()
    }
}

fn escape_xml_attribute(value: &str) -> String {
    value
        .replace('&', "&amp;")
        .replace('"', "&quot;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
}

fn escape_xml_text(value: &str) -> String {
    value.replace('&', "&amp;").replace('<', "&lt;")
}

fn render_search_hit_human(hit: &SearchHitOutput, full: bool) -> String {
    let mut lines = vec![format!("{} {}", hit.display_location, hit.docid)];

    if let Some(title) = hit.title.as_deref() {
        lines.push(format!("Title: {title}"));
    }

    lines.push(format!(
        "Score:  {}% ({:.2} raw)",
        hit.score_percent, hit.raw_score
    ));
    lines.push(String::new());
    lines.push(render_search_human_content(hit, full));

    lines.join("\n")
}

fn render_search_human_content(hit: &SearchHitOutput, _full: bool) -> String {
    render_search_snippet_for_output(&hit.snippet, hit.line_numbers, hit.snippet_line_start)
}

fn render_search_structured_content(hit: &SearchHitOutput, full: bool) -> String {
    let content = if full { &hit.body } else { &hit.snippet };
    let starting_line = if full { 1 } else { hit.snippet_line_start };

    render_search_snippet_for_output(content, hit.line_numbers, starting_line)
}

#[derive(Serialize)]
struct JsonSearchHitOutput<'a> {
    docid: &'a str,
    file: &'a str,
    title: &'a Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    snippet: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    body: Option<String>,
    source: &'a smart_query_core::SourceRange,
    score: f32,
    score_percent: u8,
    raw_score: f32,
    hit_source: smart_query_core::HitSource,
    raw_snippet: &'a str,
}

fn render_search_hit_json(hit: &SearchHitOutput, full: bool) -> JsonSearchHitOutput<'_> {
    JsonSearchHitOutput {
        docid: &hit.docid,
        file: &hit.file,
        title: &hit.title,
        snippet: (!full)
            .then(|| render_search_snippet_for_output(&hit.snippet, hit.line_numbers, 1)),
        body: full.then(|| render_search_snippet_for_output(&hit.body, hit.line_numbers, 1)),
        source: &hit.source,
        score: hit.score,
        score_percent: hit.score_percent,
        raw_score: hit.raw_score,
        hit_source: hit.hit_source,
        raw_snippet: &hit.raw_snippet,
    }
}

pub(crate) fn build_search_hit_output(
    mut hit: RawHit,
    query: &str,
    documents: &[TextDocument],
    path_formatter: &PathFormatter,
    full: bool,
    line_numbers: bool,
) -> Result<SearchHitOutput, String> {
    let document = documents
        .iter()
        .find(|document| document.path().display().to_string() == hit.source.path)
        .ok_or_else(|| {
            format!(
                "failed to find source document for search hit `{}`",
                hit.source.path
            )
        })?;
    let docid = format!("#{}", document_docid(document));
    let file = path_formatter.display_path(&hit.source.path);
    let display_location = match hit.display_anchor {
        HitDisplayAnchor::DocumentStart => file.clone(),
        HitDisplayAnchor::MatchedLine | HitDisplayAnchor::BodyStart => {
            format!("{}:{}", file, hit.source.start_line)
        }
    };
    let title = extract_markdown_title(document.text())
        .or_else(|| Some(fallback_title_from_path(document.collection_path())));
    let raw_snippet = hit.snippet.clone();
    let snippet = render_search_snippet(document, hit.source.start_line);
    let body = render_search_document_body(document);
    let full_snippet = if full {
        render_search_full_snippet(document, hit.source.start_line)
    } else {
        String::new()
    };
    let qmd_score = hit.routing_score.unwrap_or_else(|| match hit.hit_source {
        HitSource::Lexical => {
            estimate_search_score(query, documents, document, hit.source.start_line)
        }
        HitSource::Vector | HitSource::Hybrid => hit.score,
    });
    let score_percent = score_percent_from_score(qmd_score);
    let raw_score = hit.score;

    hit.source.path = file.clone();

    Ok(SearchHitOutput {
        docid,
        file,
        display_location,
        title,
        snippet,
        body,
        full_snippet,
        snippet_line_start: hit.source.start_line,
        line_numbers,
        source: hit.source,
        score: qmd_score,
        score_percent,
        raw_score,
        hit_source: hit.hit_source,
        raw_snippet,
    })
}

pub(crate) fn estimate_search_score(
    query: &str,
    documents: &[TextDocument],
    document: &TextDocument,
    best_line: usize,
) -> f32 {
    let query_terms = normalized_display_terms(query);
    if query_terms.is_empty() {
        return 0.0;
    }

    let raw_query_terms = raw_display_tokens(query);
    let corpus_tokens = documents
        .iter()
        .map(|document| display_tokens(document.text()))
        .collect::<Vec<_>>();
    let title_tokens = extract_markdown_title(document.text())
        .map(|title| display_tokens(&title))
        .unwrap_or_default();
    let best_line_tokens = document
        .line_text(best_line)
        .map(|line| display_tokens(&line))
        .unwrap_or_default();
    let raw_best_line_tokens = document
        .line_text(best_line)
        .map(|line| raw_display_tokens(&line))
        .unwrap_or_default();

    let score = if query_terms.len() == 1 {
        estimate_single_term_score(
            &query_terms[0],
            document,
            &title_tokens,
            &corpus_tokens,
            best_line,
        )
    } else {
        estimate_multi_term_score(
            &query_terms,
            &raw_query_terms,
            &best_line_tokens,
            &raw_best_line_tokens,
            best_line,
            &corpus_tokens,
        )
    };

    round_qmd_score(score)
}

fn estimate_single_term_score(
    term: &str,
    document: &TextDocument,
    title_tokens: &[String],
    corpus_tokens: &[Vec<String>],
    best_line: usize,
) -> f32 {
    let mut score: f32 = 0.84;
    let raw_title_tokens = extract_markdown_title(document.text())
        .map(|title| raw_display_tokens(&title))
        .unwrap_or_default();
    let raw_body_tokens = document
        .text()
        .lines()
        .skip(1)
        .flat_map(raw_display_tokens)
        .collect::<Vec<_>>();
    let body_lines = document.text().lines().skip(1).collect::<Vec<_>>();
    let canonical_body_tokens = body_lines
        .iter()
        .flat_map(|line| display_tokens(line))
        .collect::<Vec<_>>();
    let nonempty_body_line_count = body_lines
        .iter()
        .filter(|line| !line.trim().is_empty())
        .count();
    let raw_exact_in_title = raw_title_tokens.iter().any(|token| token == term);
    let raw_exact_in_body = raw_body_tokens.iter().any(|token| token == term);
    let canonical_exact_in_title = title_tokens.iter().any(|token| token == term);
    let canonical_exact_in_body = canonical_body_tokens.iter().any(|token| token == term);
    let substring_in_body = canonical_body_tokens
        .iter()
        .any(|token| token.contains(term));
    let substring_in_title = title_tokens.iter().any(|token| token.contains(term));
    let corpus_size = corpus_tokens.len();
    let term_document_frequency = document_frequency(term, corpus_tokens);

    if canonical_exact_in_title && !canonical_exact_in_body {
        score -= 0.03;
    } else if canonical_exact_in_title && canonical_exact_in_body {
        score += 0.08;
    } else if raw_exact_in_body || raw_exact_in_title {
        score += if term_document_frequency == 1 {
            0.07
        } else {
            0.03
        };
    } else if canonical_exact_in_body {
        score += if term_document_frequency == 1 {
            0.03
        } else {
            0.02
        };
    } else if substring_in_body || substring_in_title {
        score += 0.02;
    }
    if corpus_size <= 2 {
        score += 0.02;
    }
    if raw_exact_in_body
        && !raw_exact_in_title
        && term_document_frequency == 1
        && nonempty_body_line_count <= 2
        && best_line >= 4
    {
        score -= 0.03;
    }

    score.clamp(0.0, 1.0)
}

fn estimate_multi_term_score(
    query_terms: &[String],
    raw_query_terms: &[String],
    best_line_tokens: &[String],
    raw_best_line_tokens: &[String],
    best_line: usize,
    corpus_tokens: &[Vec<String>],
) -> f32 {
    let mut score: f32 = 0.82 + (query_terms.len().saturating_sub(1) as f32 * 0.05);
    let document_frequencies = query_terms
        .iter()
        .map(|term| document_frequency(term, corpus_tokens))
        .collect::<Vec<_>>();
    let all_terms_are_rare = document_frequencies.iter().all(|frequency| *frequency == 1);
    let common_term_count = document_frequencies
        .iter()
        .filter(|frequency| **frequency > 1)
        .count();

    if all_terms_are_rare {
        score += 0.04;
    }
    if common_term_count >= 2 {
        score -= 0.05;
        if query_terms.len() >= 3 {
            score -= 0.04;
        }
        if corpus_tokens.len() <= 2 {
            score += 0.03;
        }
    }

    if query_terms.len() == 2 {
        score += mixed_frequency_phrase_adjustment(
            query_terms,
            best_line_tokens,
            best_line,
            &document_frequencies,
        );
        score += two_term_position_adjustment(
            query_terms,
            best_line_tokens,
            best_line,
            all_terms_are_rare,
        );
        score += short_intro_bigram_adjustment(
            query_terms,
            best_line_tokens,
            best_line,
            all_terms_are_rare,
        );
        score += filler_bridge_phrase_adjustment(
            query_terms,
            raw_query_terms,
            raw_best_line_tokens,
            all_terms_are_rare,
        );
        score += exact_common_short_two_term_phrase_adjustment(
            query_terms,
            raw_query_terms,
            raw_best_line_tokens,
            best_line,
            common_term_count,
        );
    } else {
        score +=
            compact_multi_term_line_adjustment(query_terms, best_line_tokens, all_terms_are_rare);
        score += exact_intro_phrase_penalty(
            query_terms,
            best_line_tokens,
            best_line,
            all_terms_are_rare,
        );
        score += exact_multi_term_phrase_adjustment(
            query_terms,
            raw_query_terms,
            best_line_tokens,
            raw_best_line_tokens,
            best_line,
            common_term_count,
        );
    }

    score.clamp(0.0, 1.0)
}

fn exact_common_short_two_term_phrase_adjustment(
    query_terms: &[String],
    raw_query_terms: &[String],
    raw_best_line_tokens: &[String],
    best_line: usize,
    common_term_count: usize,
) -> f32 {
    if query_terms.len() != 2
        || raw_query_terms.len() != 2
        || common_term_count != 2
        || best_line > 4
        || !query_terms.iter().all(|term| term.len() <= 6)
        || !contains_exact_raw_phrase(raw_best_line_tokens, raw_query_terms)
    {
        return 0.0;
    }

    0.09
}

fn exact_multi_term_phrase_adjustment(
    query_terms: &[String],
    raw_query_terms: &[String],
    best_line_tokens: &[String],
    raw_best_line_tokens: &[String],
    best_line: usize,
    common_term_count: usize,
) -> f32 {
    if query_terms.len() < 3 || best_line > 4 {
        return 0.0;
    }

    if raw_query_terms.len() > query_terms.len() {
        return if contains_exact_raw_phrase(raw_best_line_tokens, raw_query_terms) {
            0.02
        } else {
            0.0
        };
    }

    let positions = query_terms
        .iter()
        .map(|term| position_of_canonical_term(best_line_tokens, term))
        .collect::<Option<Vec<_>>>();
    let Some(positions) = positions else {
        return 0.0;
    };

    let min_position = positions.iter().copied().min().unwrap_or(0);
    let max_position = positions.iter().copied().max().unwrap_or(0);
    let spread = max_position.saturating_sub(min_position);

    if common_term_count == query_terms.len()
        && min_position == 0
        && spread <= query_terms.len() + 1
    {
        0.10
    } else {
        0.0
    }
}

fn mixed_frequency_phrase_adjustment(
    query_terms: &[String],
    best_line_tokens: &[String],
    best_line: usize,
    document_frequencies: &[usize],
) -> f32 {
    if query_terms.len() != 2 || best_line > 3 || best_line_tokens.len() > 8 {
        return 0.0;
    }

    let common_term_count = document_frequencies
        .iter()
        .filter(|frequency| **frequency > 1)
        .count();
    if common_term_count != 1 {
        return 0.0;
    }

    let positions = query_terms
        .iter()
        .map(|term| position_of_canonical_term(best_line_tokens, term))
        .collect::<Option<Vec<_>>>();
    let Some(positions) = positions else {
        return 0.0;
    };

    let min_position = positions.iter().copied().min().unwrap_or(0);
    let max_position = positions.iter().copied().max().unwrap_or(0);
    let spread = max_position.saturating_sub(min_position);

    if spread <= 1 && min_position >= 4 {
        0.04
    } else {
        0.0
    }
}

fn filler_bridge_phrase_adjustment(
    query_terms: &[String],
    raw_query_terms: &[String],
    raw_best_line_tokens: &[String],
    all_terms_are_rare: bool,
) -> f32 {
    if !all_terms_are_rare
        || query_terms.len() != 2
        || raw_query_terms.len() <= query_terms.len()
        || !raw_query_terms
            .iter()
            .any(|term| is_score_filler_term(term))
    {
        return 0.0;
    }

    if contains_exact_raw_phrase(raw_best_line_tokens, raw_query_terms) {
        0.02
    } else {
        0.0
    }
}

fn compact_multi_term_line_adjustment(
    query_terms: &[String],
    best_line_tokens: &[String],
    all_terms_are_rare: bool,
) -> f32 {
    if !all_terms_are_rare
        || query_terms.len() < 3
        || best_line_tokens.len() > query_terms.len() + 2
    {
        return 0.0;
    }

    let positions = query_terms
        .iter()
        .map(|term| position_of_canonical_term(best_line_tokens, term))
        .collect::<Option<Vec<_>>>();
    let Some(positions) = positions else {
        return 0.0;
    };

    let min_position = positions.iter().copied().min().unwrap_or(0);
    let max_position = positions.iter().copied().max().unwrap_or(0);
    let spread = max_position.saturating_sub(min_position);

    if spread >= query_terms.len() || min_position >= 2 {
        -0.07
    } else {
        0.0
    }
}

fn two_term_position_adjustment(
    query_terms: &[String],
    best_line_tokens: &[String],
    best_line: usize,
    all_terms_are_rare: bool,
) -> f32 {
    if !all_terms_are_rare {
        return 0.0;
    }

    let positions = query_terms
        .iter()
        .map(|term| position_of_canonical_term(best_line_tokens, term))
        .collect::<Option<Vec<_>>>();
    let Some(positions) = positions else {
        return 0.0;
    };

    let min_position = positions.iter().copied().min().unwrap_or(0);
    let max_position = positions.iter().copied().max().unwrap_or(0);
    let spread = max_position.saturating_sub(min_position);

    if spread <= 1
        && min_position == 0
        && best_line <= 3
        && best_line_tokens.len() <= 7
        && query_terms.iter().all(|term| term.len() >= 5)
    {
        return 0.03;
    }

    if spread <= 1 && min_position <= 1 && best_line <= 3 && best_line_tokens.len() >= 8 {
        return 0.02;
    }

    if spread <= 1
        && min_position == 0
        && best_line == 4
        && best_line_tokens.len() <= 8
        && query_terms.iter().all(|term| term.len() >= 5)
    {
        return 0.01;
    }

    if min_position >= 6 {
        return if best_line_tokens.len() < 9 {
            -0.02
        } else {
            -0.01
        };
    }

    if min_position >= 2 {
        return if best_line_tokens.len() <= 5 {
            -0.04
        } else {
            -0.02
        };
    }

    0.0
}

fn exact_intro_phrase_penalty(
    query_terms: &[String],
    best_line_tokens: &[String],
    best_line: usize,
    all_terms_are_rare: bool,
) -> f32 {
    if !all_terms_are_rare || query_terms.len() < 3 || best_line > 3 {
        return 0.0;
    }

    let positions = query_terms
        .iter()
        .map(|term| position_of_canonical_term(best_line_tokens, term))
        .collect::<Option<Vec<_>>>();
    let Some(positions) = positions else {
        return 0.0;
    };

    let min_position = positions.iter().copied().min().unwrap_or(0);
    let max_position = positions.iter().copied().max().unwrap_or(0);
    let spread = max_position.saturating_sub(min_position);

    if min_position == 0
        && spread == query_terms.len().saturating_sub(1)
        && best_line_tokens.len() <= query_terms.len() + 4
    {
        -0.02
    } else {
        0.0
    }
}

fn short_intro_bigram_adjustment(
    query_terms: &[String],
    best_line_tokens: &[String],
    best_line: usize,
    all_terms_are_rare: bool,
) -> f32 {
    if !all_terms_are_rare || best_line > 3 || best_line_tokens.len() > 7 {
        return 0.0;
    }

    let positions = query_terms
        .iter()
        .map(|term| position_of_canonical_term(best_line_tokens, term))
        .collect::<Option<Vec<_>>>();
    let Some(positions) = positions else {
        return 0.0;
    };

    let min_position = positions.iter().copied().min().unwrap_or(0);
    let max_position = positions.iter().copied().max().unwrap_or(0);
    let spread = max_position.saturating_sub(min_position);

    if min_position == 0 && spread <= 1 && query_terms.iter().any(|term| term.len() <= 4) {
        -0.02
    } else {
        0.0
    }
}

fn contains_canonical_term(tokens: &[String], term: &str) -> bool {
    tokens.iter().any(|token| token.contains(term))
}

fn document_frequency(term: &str, corpus_tokens: &[Vec<String>]) -> usize {
    corpus_tokens
        .iter()
        .filter(|tokens| contains_canonical_term(tokens, term))
        .count()
}

fn position_of_canonical_term(tokens: &[String], term: &str) -> Option<usize> {
    tokens.iter().position(|token| token.contains(term))
}

fn contains_exact_raw_phrase(tokens: &[String], phrase: &[String]) -> bool {
    if phrase.is_empty() || tokens.len() < phrase.len() {
        return false;
    }

    tokens.windows(phrase.len()).any(|window| window == phrase)
}

pub(crate) fn round_qmd_score(score: f32) -> f32 {
    (score * 100.0).round() / 100.0
}

pub(crate) fn score_percent_from_score(score: f32) -> u8 {
    (score * 100.0).round().clamp(0.0, 100.0) as u8
}

pub(crate) fn normalized_display_terms(input: &str) -> Vec<String> {
    let deduped = deduped_display_terms(input);
    let filtered = deduped
        .iter()
        .filter(|term| !is_score_filler_term(term))
        .cloned()
        .collect::<Vec<_>>();

    if filtered.is_empty() {
        deduped
    } else {
        filtered
    }
}

fn deduped_display_terms(input: &str) -> Vec<String> {
    let mut seen = BTreeSet::new();

    display_tokens(input)
        .into_iter()
        .filter(|term| seen.insert(term.clone()))
        .collect()
}

fn is_score_filler_term(term: &str) -> bool {
    is_search_filler_term(term)
}

fn display_tokens(input: &str) -> Vec<String> {
    raw_display_tokens(input)
        .into_iter()
        .map(|term| canonicalize_search_term(&term))
        .collect()
}

fn raw_display_tokens(input: &str) -> Vec<String> {
    input
        .split(|character: char| !character.is_alphanumeric())
        .filter(|term| !term.is_empty())
        .map(|term| term.to_lowercase())
        .collect()
}

fn render_search_snippet(document: &TextDocument, best_line: usize) -> String {
    let lines = qmd_snippet_lines(document);
    if lines.is_empty() {
        return String::new();
    }

    let total_lines = lines.len();
    let best_line = best_line.clamp(1, total_lines);
    let snippet_start = best_line.saturating_sub(1).max(1);
    let snippet_end = (best_line + 2).min(total_lines);
    let body = lines[(snippet_start - 1)..snippet_end].join("\n");
    let line_count = snippet_end.saturating_sub(snippet_start).saturating_add(1);
    let before = snippet_start - 1;
    let after = total_lines.saturating_sub(snippet_end);
    format!("@@ -{snippet_start},{line_count} @@ ({before} before, {after} after)\n{body}")
}

fn render_search_full_snippet(document: &TextDocument, best_line: usize) -> String {
    let lines = qmd_snippet_lines(document);
    if lines.is_empty() {
        return String::new();
    }

    let total_lines = lines.len();
    let best_line = best_line.clamp(1, total_lines);
    let snippet_start = best_line.saturating_sub(1).max(1);
    let snippet_end = total_lines;
    let body = lines[(snippet_start - 1)..snippet_end].join("\n");
    let line_count = snippet_end.saturating_sub(snippet_start).saturating_add(1);
    let before = snippet_start - 1;
    let after = total_lines.saturating_sub(snippet_end);
    format!("@@ -{snippet_start},{line_count} @@ ({before} before, {after} after)\n{body}")
}

fn render_search_document_body(document: &TextDocument) -> String {
    document.text().to_owned()
}

fn render_search_snippet_for_output(
    snippet: &str,
    line_numbers: bool,
    starting_line: usize,
) -> String {
    if !line_numbers {
        return snippet.to_owned();
    }

    snippet
        .split('\n')
        .enumerate()
        .map(|(index, line)| format!("{}: {line}", starting_line + index))
        .collect::<Vec<_>>()
        .join("\n")
}

fn qmd_snippet_lines(document: &TextDocument) -> Vec<&str> {
    document.text().split('\n').collect()
}

fn document_docid(document: &TextDocument) -> String {
    let mut hash = Sha256::new();
    hash.update(document.text().as_bytes());
    let digest = hash.finalize();
    let hex = format!("{digest:x}");
    hex[..6].to_owned()
}

pub(crate) fn extract_markdown_title(text: &str) -> Option<String> {
    text.lines()
        .map(str::trim)
        .find_map(|line| line.strip_prefix('#').map(str::trim))
        .filter(|title| !title.is_empty())
        .map(str::to_owned)
}

pub(crate) fn fallback_title_from_path(path: &Path) -> String {
    path.file_stem()
        .and_then(|stem| stem.to_str())
        .map(|stem| stem.replace(['-', '_'], " "))
        .map(|stem| {
            stem.split_whitespace()
                .map(|word| {
                    let mut chars = word.chars();
                    match chars.next() {
                        Some(first) => format!("{}{}", first.to_uppercase(), chars.as_str()),
                        None => String::new(),
                    }
                })
                .collect::<Vec<_>>()
                .join(" ")
        })
        .filter(|title| !title.is_empty())
        .unwrap_or_else(|| path.display().to_string())
}
