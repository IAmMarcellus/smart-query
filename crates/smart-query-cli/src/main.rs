use std::{
    collections::{BTreeMap, BTreeSet},
    env, fs,
    path::{Path, PathBuf},
    process::ExitCode,
    time::SystemTime,
};

use clap::{Args, Parser, Subcommand};
use glob::Pattern;
use serde::Serialize;
use sha2::{Digest, Sha256};
use smart_query_core::{
    CollectionFileFreshnessState, CollectionFileSummary, CollectionFreshnessReport,
    CollectionRecord, CollectionRegistry, CollectionScanSummary, DocumentSlice, MVP_COMMANDS,
    RawHit, ResolvedCollection, SearchMode, SearchRequest, TextDocument,
    compare_collection_snapshot_to_live, corpus_stats, get_slice, lexical_search,
    load_text_documents, load_text_documents_matching,
};
use time::macros::format_description;
use time::{OffsetDateTime, UtcOffset};

#[derive(Debug, Parser)]
#[command(
    name = "smart-query",
    version,
    about = "Compatibility-first retrieval engine scaffold for the smart-query project"
)]
struct Cli {
    #[command(subcommand)]
    command: Commands,
}

#[derive(Debug, Subcommand)]
enum Commands {
    Query(SearchArgs),
    Search(SearchArgs),
    Vsearch(SearchArgs),
    Get(GetArgs),
    MultiGet(MultiGetArgs),
    Collection {
        #[command(subcommand)]
        command: CollectionCommands,
    },
    Ls(LsArgs),
    Status(StatusArgs),
    Update(UpdateArgs),
    Embed,
    Cleanup,
}

#[derive(Debug, Args)]
struct CorpusArgs {
    #[arg(long, default_value = "fixtures/corpus")]
    corpus_root: PathBuf,
    #[arg(long)]
    collection: Option<String>,
}

#[derive(Debug, Args)]
struct SearchArgs {
    query: String,
    #[arg(short, long, default_value_t = 10)]
    limit: usize,
    #[arg(
        long,
        help = "Emit structured JSON search output instead of the default human-readable result blocks."
    )]
    json: bool,
    #[command(flatten)]
    corpus: CorpusArgs,
}

#[derive(Debug, Args)]
struct GetArgs {
    target: String,
    #[arg(short = 'l', long = "lines", default_value_t = 20)]
    lines: usize,
    #[arg(long)]
    json: bool,
    #[command(flatten)]
    corpus: CorpusArgs,
}

#[derive(Debug, Args)]
struct MultiGetArgs {
    targets: Vec<String>,
    #[arg(short = 'l', long = "lines", default_value_t = 20)]
    lines: usize,
    #[arg(long)]
    md: bool,
    #[command(flatten)]
    corpus: CorpusArgs,
}

#[derive(Debug, Args)]
struct LsArgs {
    #[arg(long)]
    json: bool,
    #[command(flatten)]
    corpus: CorpusArgs,
}

#[derive(Debug, Args)]
struct StatusArgs {
    #[arg(long)]
    json: bool,
    #[command(flatten)]
    corpus: CorpusArgs,
}

#[derive(Debug, Args)]
struct UpdateArgs {
    collection: Option<String>,
}

#[derive(Debug, Subcommand)]
enum CollectionCommands {
    Add {
        name: String,
        path: String,
        #[arg(long, default_value = "**/*")]
        glob: String,
    },
    Remove {
        name: String,
    },
    Rename {
        from: String,
        to: String,
    },
    Show {
        name: String,
    },
    List,
}

fn main() -> ExitCode {
    let cli = Cli::parse();

    match run(cli.command) {
        Ok(()) => ExitCode::SUCCESS,
        Err(message) => {
            eprintln!("{message}");
            ExitCode::from(2)
        }
    }
}

fn run(command: Commands) -> Result<(), String> {
    match command {
        Commands::Search(args) => run_search(args),
        Commands::Get(args) => run_get(args),
        Commands::MultiGet(args) => run_multi_get(args),
        Commands::Ls(args) => run_ls(args),
        Commands::Status(args) => run_status(args),
        Commands::Query(_) => unimplemented_command("query"),
        Commands::Vsearch(_) => unimplemented_command("vsearch"),
        Commands::Collection { command } => run_collection(command),
        Commands::Update(args) => run_update(args),
        Commands::Embed => unimplemented_command("embed"),
        Commands::Cleanup => unimplemented_command("cleanup"),
    }
}

fn run_search(args: SearchArgs) -> Result<(), String> {
    let loaded = load_corpus(&args.corpus, None)?;
    let path_formatter = PathFormatter::new(&loaded.documents, loaded.collection_name());
    let query = args.query.clone();
    let hits = lexical_search(
        &loaded.documents,
        &SearchRequest::new(SearchMode::Search, query.clone()).with_limit(args.limit),
    )
    .map_err(|error| error.to_string())?;
    let hits = hits
        .into_iter()
        .map(|hit| build_search_hit_output(hit, &query, &loaded.documents, &path_formatter))
        .collect::<Result<Vec<_>, _>>()?;

    println!("{}", render_search_output(&hits, args.json)?);
    Ok(())
}

fn render_search_output(hits: &[SearchHitOutput], json: bool) -> Result<String, String> {
    if json {
        serde_json::to_string_pretty(hits).map_err(|error| error.to_string())
    } else {
        Ok(hits
            .iter()
            .map(render_search_hit_human)
            .collect::<Vec<_>>()
            .join("\n\n"))
    }
}

fn render_search_hit_human(hit: &SearchHitOutput) -> String {
    let mut lines = vec![format!(
        "{}:{} {}",
        hit.file, hit.source.start_line, hit.docid
    )];

    if let Some(title) = hit.title.as_deref() {
        lines.push(format!("Title: {title}"));
    }

    lines.push(format!(
        "Score:  {}% ({:.2} raw)",
        hit.score_percent, hit.raw_score
    ));
    lines.push(String::new());
    lines.push(hit.snippet.clone());

    lines.join("\n")
}

fn run_get(args: GetArgs) -> Result<(), String> {
    let loaded = load_corpus(
        &args.corpus,
        collection_name_from_target(&args.target).as_deref(),
    )?;
    let path_formatter = PathFormatter::new(&loaded.documents, loaded.collection_name());
    let slice = get_slice(&loaded.documents, &args.target, args.lines)
        .map_err(|error| error.to_string())?;
    let slice = path_formatter.rewrite_slice(slice);

    println!("{}", render_get_output(&slice, args.json)?);
    Ok(())
}

fn render_get_output(slice: &DocumentSlice, json: bool) -> Result<String, String> {
    if json {
        serde_json::to_string_pretty(slice).map_err(|error| error.to_string())
    } else {
        Ok(slice.snippet.clone())
    }
}

fn run_multi_get(args: MultiGetArgs) -> Result<(), String> {
    let requested_targets = expand_multi_get_targets(&args.targets);
    let missing_targets = collect_missing_multi_get_targets(&requested_targets)?;

    if !missing_targets.is_empty() {
        for target in missing_targets {
            eprintln!("File not found: {target}");
        }
        return Ok(());
    }

    let loaded = load_corpus(
        &args.corpus,
        collection_name_from_targets(&requested_targets)?.as_deref(),
    )?;
    let targets = resolve_multi_get_targets(
        &loaded.documents,
        &requested_targets,
        loaded.collection_name(),
    )?;
    let path_formatter = PathFormatter::new(&loaded.documents, loaded.collection_name());
    let raw_slices = targets
        .iter()
        .map(|target| get_slice(&loaded.documents, &target.slice_target, args.lines))
        .collect::<smart_query_core::Result<Vec<_>>>()
        .map_err(|error| error.to_string())?;

    if args.md {
        println!(
            "{}",
            render_multi_get_markdown(&raw_slices, &targets, &loaded.documents)?
        );
    } else {
        let slices = raw_slices
            .into_iter()
            .map(|slice| path_formatter.rewrite_slice(slice))
            .collect::<Vec<_>>();

        println!(
            "{}",
            serde_json::to_string_pretty(&slices).map_err(|error| error.to_string())?
        );
    }

    Ok(())
}

fn expand_multi_get_targets(targets: &[String]) -> Vec<String> {
    targets
        .iter()
        .flat_map(|target| target.split(','))
        .map(str::trim)
        .filter(|target| !target.is_empty())
        .map(str::to_owned)
        .collect()
}

fn collect_missing_multi_get_targets(targets: &[String]) -> Result<Vec<String>, String> {
    targets
        .iter()
        .map(|target| {
            let reference = ParsedTargetReference::parse(target)?;
            Ok((!reference.is_glob() && reference.start_line.is_some()).then(|| target.clone()))
        })
        .collect::<Result<Vec<_>, _>>()
        .map(|targets| targets.into_iter().flatten().collect())
}

fn resolve_multi_get_targets(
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
struct ResolvedMultiGetTarget {
    slice_target: String,
    markdown_heading: String,
}

fn render_multi_get_markdown(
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

fn build_search_hit_output(
    mut hit: RawHit,
    query: &str,
    documents: &[TextDocument],
    path_formatter: &PathFormatter,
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
    let title = extract_markdown_title(document.text())
        .or_else(|| Some(fallback_title_from_path(document.collection_path())));
    let raw_snippet = hit.snippet.clone();
    let snippet = render_search_snippet(document, hit.source.start_line);
    let qmd_score = estimate_search_score(query, documents, document, hit.source.start_line);
    let score_percent = score_percent_from_score(qmd_score);
    let raw_score = hit.score;

    hit.source.path = file.clone();

    Ok(SearchHitOutput {
        docid,
        file,
        title,
        snippet,
        source: hit.source,
        score: qmd_score,
        score_percent,
        raw_score,
        hit_source: hit.hit_source,
        raw_snippet,
    })
}

fn estimate_search_score(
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
            0.02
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
    if raw_exact_in_body && !raw_exact_in_title && nonempty_body_line_count <= 2 && best_line >= 4 {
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
    } else {
        score +=
            compact_multi_term_line_adjustment(query_terms, best_line_tokens, all_terms_are_rare);
    }

    score.clamp(0.0, 1.0)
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
        -0.05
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

fn round_qmd_score(score: f32) -> f32 {
    (score * 100.0).round() / 100.0
}

fn score_percent_from_score(score: f32) -> u8 {
    (score * 100.0).round().clamp(0.0, 100.0) as u8
}

fn normalized_display_terms(input: &str) -> Vec<String> {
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
    matches!(term, "and" | "the" | "by")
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

fn canonicalize_search_term(term: &str) -> String {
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

fn extract_markdown_title(text: &str) -> Option<String> {
    text.lines()
        .map(str::trim)
        .find_map(|line| line.strip_prefix('#').map(str::trim))
        .filter(|title| !title.is_empty())
        .map(str::to_owned)
}

fn fallback_title_from_path(path: &Path) -> String {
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

fn run_ls(args: LsArgs) -> Result<(), String> {
    let loaded = load_corpus(&args.corpus, None)?;
    let path_formatter = PathFormatter::new(&loaded.documents, loaded.collection_name());
    let cwd = env::current_dir().map_err(|error| error.to_string())?;
    let selected_collection_record = match loaded.collection_name() {
        Some(name) => Some(
            CollectionRegistry::load(&cwd)
                .map_err(|error| error.to_string())?
                .show(name)
                .map_err(|error| error.to_string())?,
        ),
        None => None,
    };
    let selected_collection_freshness = selected_collection_record
        .as_ref()
        .and_then(|record| record.scan.as_ref().map(|_| record))
        .map(|record| {
            compare_collection_snapshot_to_live(&cwd, record).map_err(|error| error.to_string())
        })
        .transpose()?
        .flatten();
    let entries = build_ls_entries(
        &loaded,
        &path_formatter,
        selected_collection_record.as_ref(),
        selected_collection_freshness.as_ref(),
    )?;

    println!("{}", render_ls_output(&entries, args.json)?);
    Ok(())
}

fn build_ls_entries(
    loaded: &LoadedCorpus,
    path_formatter: &PathFormatter,
    selected_collection_record: Option<&CollectionRecord>,
    selected_collection_freshness: Option<&CollectionFreshnessReport>,
) -> Result<Vec<LsEntry>, String> {
    if let Some(entries) = selected_collection_record.and_then(|record| {
        ls_entries_from_scan(
            record,
            loaded.collection_name(),
            selected_collection_freshness,
        )
    }) {
        return Ok(entries);
    }

    let mut entries = loaded
        .documents
        .iter()
        .map(|document| -> Result<LsEntry, String> {
            let file_path = loaded.corpus_root.join(document.collection_path());
            let metadata = fs::metadata(&file_path).map_err(|error| {
                format!("failed to read file metadata for {:?}: {error}", file_path)
            })?;
            let modified_at = metadata.modified().map_err(|error| {
                format!("failed to read modified time for {:?}: {error}", file_path)
            })?;

            Ok(LsEntry {
                path: path_formatter.display_document_path(document),
                size_bytes: metadata.len(),
                modified_at: format_timestamp_iso(modified_at)?,
                modified_display: format_timestamp_for_ls(modified_at)?,
                metadata_source: "live filesystem metadata".to_owned(),
                collection_glob: selected_collection_record.map(|record| record.glob.clone()),
                last_scanned_at: None,
                freshness_state: None,
                snapshot_size_bytes: None,
                snapshot_modified_at: None,
                snapshot_modified_display: None,
            })
        })
        .collect::<Result<Vec<_>, _>>()?;

    entries.sort_by(|left, right| left.path.cmp(&right.path));
    Ok(entries)
}

fn ls_entries_from_scan(
    record: &CollectionRecord,
    collection_name: Option<&str>,
    freshness: Option<&CollectionFreshnessReport>,
) -> Option<Vec<LsEntry>> {
    let collection_name = collection_name?;
    let scan = record.scan.as_ref()?;
    if scan.files.is_empty() && freshness.is_none_or(|report| report.files.is_empty()) {
        return None;
    }

    let mut entries = match freshness {
        Some(report) => report
            .files
            .iter()
            .map(|file| {
                let effective = match file.state {
                    CollectionFileFreshnessState::Deleted => file.snapshot.as_ref(),
                    CollectionFileFreshnessState::InSync
                    | CollectionFileFreshnessState::Modified
                    | CollectionFileFreshnessState::Added => {
                        file.live.as_ref().or(file.snapshot.as_ref())
                    }
                }?;
                let snapshot_modified_at = file
                    .snapshot
                    .as_ref()
                    .map(|snapshot| format_unix_seconds_iso(snapshot.modified_unix_seconds))
                    .transpose()
                    .unwrap_or_else(|_| Some("unknown".to_owned()));
                let snapshot_modified_display = file
                    .snapshot
                    .as_ref()
                    .map(|snapshot| format_unix_seconds_for_ls(snapshot.modified_unix_seconds))
                    .transpose()
                    .unwrap_or_else(|_| Some("unknown".to_owned()));

                Some(LsEntry {
                    path: format!("qmd://{collection_name}/{}", file.path.display()),
                    size_bytes: effective.size_bytes,
                    modified_at: format_unix_seconds_iso(effective.modified_unix_seconds)
                        .unwrap_or_else(|_| "unknown".to_owned()),
                    modified_display: format_unix_seconds_for_ls(effective.modified_unix_seconds)
                        .unwrap_or_else(|_| "unknown".to_owned()),
                    metadata_source: match file.state {
                        CollectionFileFreshnessState::InSync => {
                            "registry snapshot + live freshness check".to_owned()
                        }
                        CollectionFileFreshnessState::Modified
                        | CollectionFileFreshnessState::Added => {
                            "live filesystem metadata + snapshot freshness check".to_owned()
                        }
                        CollectionFileFreshnessState::Deleted => {
                            "registry snapshot (missing on disk)".to_owned()
                        }
                    },
                    collection_glob: Some(record.glob.clone()),
                    last_scanned_at: Some(
                        format_unix_seconds_iso(scan.last_scanned_unix_seconds)
                            .unwrap_or_else(|_| "unknown".to_owned()),
                    ),
                    freshness_state: Some(describe_file_freshness_state(file.state).to_owned()),
                    snapshot_size_bytes: file.snapshot.as_ref().map(|snapshot| snapshot.size_bytes),
                    snapshot_modified_at,
                    snapshot_modified_display,
                })
            })
            .collect::<Option<Vec<_>>>()?,
        None => scan
            .files
            .iter()
            .map(|file| LsEntry {
                path: format!("qmd://{collection_name}/{}", file.path.display()),
                size_bytes: file.size_bytes,
                modified_at: format_unix_seconds_iso(file.modified_unix_seconds)
                    .unwrap_or_else(|_| "unknown".to_owned()),
                modified_display: format_unix_seconds_for_ls(file.modified_unix_seconds)
                    .unwrap_or_else(|_| "unknown".to_owned()),
                metadata_source: "registry snapshot".to_owned(),
                collection_glob: Some(record.glob.clone()),
                last_scanned_at: Some(
                    format_unix_seconds_iso(scan.last_scanned_unix_seconds)
                        .unwrap_or_else(|_| "unknown".to_owned()),
                ),
                freshness_state: None,
                snapshot_size_bytes: None,
                snapshot_modified_at: None,
                snapshot_modified_display: None,
            })
            .collect(),
    };
    entries.sort_by(|left, right| left.path.cmp(&right.path));

    Some(entries)
}

fn render_ls_output(entries: &[LsEntry], json: bool) -> Result<String, String> {
    if json {
        serde_json::to_string_pretty(entries).map_err(|error| error.to_string())
    } else {
        Ok(entries
            .iter()
            .map(|entry| {
                format!(
                    "{}  {}  {}",
                    human_size(entry.size_bytes),
                    entry.modified_display,
                    entry.path
                )
            })
            .collect::<Vec<_>>()
            .join("\n"))
    }
}

fn human_size(size_bytes: u64) -> String {
    const UNITS: &[(&str, u64)] = &[("GB", 1_073_741_824), ("MB", 1_048_576), ("KB", 1024)];

    for (unit, divisor) in UNITS {
        if size_bytes >= *divisor {
            let value = size_bytes as f64 / *divisor as f64;
            return format!("{value:.1} {unit}");
        }
    }

    format!("{size_bytes} B")
}

fn format_timestamp_iso(timestamp: SystemTime) -> Result<String, String> {
    let timestamp = OffsetDateTime::from(timestamp).to_offset(UtcOffset::UTC);
    let format = format_description!(
        "[year]-[month repr:numerical padding:zero]-[day padding:zero]T[hour]:[minute]:[second]Z"
    );

    timestamp
        .format(&format)
        .map_err(|error| format!("failed to format timestamp: {error}"))
}

fn format_timestamp_for_ls(timestamp: SystemTime) -> Result<String, String> {
    let format = format_description!("[month repr:short] [day padding:space] [hour]:[minute]");
    let local_offset = UtcOffset::current_local_offset().unwrap_or(UtcOffset::UTC);
    let timestamp = OffsetDateTime::from(timestamp).to_offset(local_offset);

    timestamp
        .format(&format)
        .map_err(|error| format!("failed to format timestamp: {error}"))
}

fn format_timestamp_for_status(timestamp: SystemTime) -> Result<String, String> {
    let format = format_description!(
        "[year]-[month repr:numerical padding:zero]-[day padding:zero] [hour]:[minute] UTC"
    );
    let timestamp = OffsetDateTime::from(timestamp).to_offset(UtcOffset::UTC);

    timestamp
        .format(&format)
        .map_err(|error| format!("failed to format timestamp: {error}"))
}

fn system_time_from_unix_seconds(timestamp: u64) -> Result<SystemTime, String> {
    let timestamp = i64::try_from(timestamp)
        .map_err(|_| format!("timestamp `{timestamp}` is too large to format"))?;
    let timestamp = OffsetDateTime::from_unix_timestamp(timestamp)
        .map_err(|error| format!("failed to parse timestamp `{timestamp}`: {error}"))?;

    Ok(SystemTime::from(timestamp))
}

fn format_unix_seconds_iso(timestamp: u64) -> Result<String, String> {
    format_timestamp_iso(system_time_from_unix_seconds(timestamp)?)
}

fn format_unix_seconds_for_ls(timestamp: u64) -> Result<String, String> {
    format_timestamp_for_ls(system_time_from_unix_seconds(timestamp)?)
}

fn format_unix_seconds_for_status(timestamp: u64) -> Result<String, String> {
    format_timestamp_for_status(system_time_from_unix_seconds(timestamp)?)
}

fn run_status(args: StatusArgs) -> Result<(), String> {
    let cwd = env::current_dir().map_err(|error| error.to_string())?;
    let loaded = load_corpus_from(&cwd, &args.corpus, None)?;
    let stats = corpus_stats(&loaded.documents);
    let collection_name = loaded.collection_name().map(str::to_owned);
    let qmd_uri_prefix = collection_name
        .as_ref()
        .map(|collection| format!("qmd://{collection}/"));
    let collection_root = loaded
        .collection
        .as_ref()
        .map(|collection| collection.root.clone());
    let display_root = loaded
        .collection
        .as_ref()
        .map(|collection| collection.display_root.clone());
    let latest_modified = latest_modified_timestamp(&loaded)?;
    let registry = CollectionRegistry::load(&cwd).map_err(|error| error.to_string())?;
    let active_collection_record = collection_name
        .as_deref()
        .map(|name| registry.show(name).map_err(|error| error.to_string()))
        .transpose()?;
    let active_collection_freshness = active_collection_record
        .as_ref()
        .and_then(|record| collection_freshness_status(&cwd, record));
    let mut registered_collections = registry
        .list()
        .into_iter()
        .filter(|record| {
            collection_name
                .as_deref()
                .map(|name| record.name == name)
                .unwrap_or(true)
        })
        .map(|record| {
            let owned_freshness = if collection_name.as_deref() == Some(record.name.as_str()) {
                active_collection_freshness.clone()
            } else if collection_name.is_none() {
                collection_freshness_status(&cwd, &record)
            } else {
                None
            };
            build_status_collection(&cwd, &record, owned_freshness.as_ref())
        })
        .collect::<Result<Vec<_>, _>>()?;
    if let Some(record) = active_collection_record
        .as_ref()
        .filter(|record| record.scan.is_none())
    {
        registered_collections = vec![build_live_status_collection(
            record,
            &loaded,
            latest_modified,
        )?];
    }
    let registry = build_status_registry(&registered_collections);
    let index = if let Some(record) = active_collection_record.as_ref() {
        match record.scan.as_ref() {
            Some(scan) => StatusIndex {
                state: describe_collection_snapshot(scan, active_collection_freshness.as_ref()).1,
                storage: "registry metadata in state/collections.json".to_owned(),
                size_display: format!(
                    "{} files / {} lines / {} tracked",
                    scan.document_count,
                    scan.total_lines,
                    human_size(scan.total_size_bytes)
                ),
            },
            None => StatusIndex {
                state: "registered but never updated".to_owned(),
                storage: "registry metadata in state/collections.json".to_owned(),
                size_display: "metadata only (run `smart-query update`)".to_owned(),
            },
        }
    } else {
        StatusIndex {
            state: "direct scan only (no registry snapshot selected)".to_owned(),
            storage: "ephemeral filesystem walk per command".to_owned(),
            size_display: "not built".to_owned(),
        }
    };

    let status = StatusOutput {
        corpus_root: loaded.corpus_root,
        collection: collection_name,
        collection_root,
        display_root,
        qmd_uri_prefix,
        document_count: stats.document_count,
        total_lines: stats.total_lines,
        latest_modified_at: latest_modified.map(format_timestamp_iso).transpose()?,
        latest_modified_display: latest_modified
            .map(format_timestamp_for_status)
            .transpose()?,
        registry,
        indexing_mode: "direct-scan registry-backed collection snapshots".to_owned(),
        index,
        models: StatusModels {
            embedding: "not configured".to_owned(),
            reranking: "not configured".to_owned(),
            generation: "n/a (retrieval-only engine)".to_owned(),
        },
        device: StatusDevice {
            gpu: "not probed".to_owned(),
            devices: vec!["host default".to_owned()],
            vram: "n/a".to_owned(),
            cpu: "host default".to_owned(),
            notes:
                "current runnable slice is a direct lexical scan with no accelerator integration"
                    .to_owned(),
        },
        implemented_commands: vec![
            "search",
            "get",
            "multi-get",
            "collection",
            "ls",
            "status",
            "update",
        ],
        scaffold_commands: vec!["query", "vsearch", "embed", "cleanup"],
        registered_collections,
    };

    println!("{}", render_status_output(&status, args.json)?);
    Ok(())
}

fn latest_modified_timestamp(loaded: &LoadedCorpus) -> Result<Option<SystemTime>, String> {
    loaded
        .documents
        .iter()
        .map(|document| {
            let path = loaded.corpus_root.join(document.collection_path());
            fs::metadata(&path)
                .map_err(|error| format!("failed to read file metadata for {:?}: {error}", path))?
                .modified()
                .map_err(|error| format!("failed to read modified time for {:?}: {error}", path))
        })
        .collect::<Result<Vec<_>, _>>()
        .map(|timestamps| timestamps.into_iter().max())
}

fn build_status_collection(
    repo_root: &Path,
    record: &CollectionRecord,
    freshness: Option<&CollectionFreshnessStatus>,
) -> Result<StatusCollection, String> {
    let root = resolve_record_path(repo_root, &record.root);
    let display_root = resolve_record_path(repo_root, &record.display_root);
    let scan = record.scan.as_ref();
    let latest_modified_at = scan
        .and_then(|scan| scan.latest_modified_unix_seconds)
        .map(format_unix_seconds_iso)
        .transpose()?;
    let latest_modified_display = scan
        .and_then(|scan| scan.latest_modified_unix_seconds)
        .map(format_unix_seconds_for_status)
        .transpose()?;
    let last_scanned_at = scan
        .map(|scan| format_unix_seconds_iso(scan.last_scanned_unix_seconds))
        .transpose()?;
    let last_scanned_display = scan
        .map(|scan| format_unix_seconds_for_status(scan.last_scanned_unix_seconds))
        .transpose()?;
    let lifecycle_state = match scan {
        Some(scan) => format!(
            "last updated {}{}",
            format_unix_seconds_for_status(scan.last_scanned_unix_seconds)?,
            freshness
                .map(|status| format!(" ({})", describe_collection_freshness_status(status)))
                .unwrap_or_default()
        ),
        None => "registered (never updated)".to_owned(),
    };
    let (health, index_state) = match scan {
        Some(scan) => describe_collection_snapshot(scan, freshness),
        None => ("update required".to_owned(), "not built".to_owned()),
    };
    let freshness_error = freshness.and_then(|status| match status {
        CollectionFreshnessStatus::Report(_) => None,
        CollectionFreshnessStatus::Error(error) => Some(error.clone()),
    });

    Ok(StatusCollection {
        name: record.name.clone(),
        root,
        display_root,
        glob: record.glob.clone(),
        qmd_uri_prefix: format!("qmd://{}/", record.name),
        document_count: scan.map(|scan| scan.document_count).unwrap_or(0),
        total_lines: scan.map(|scan| scan.total_lines).unwrap_or(0),
        total_size_bytes: scan.map(|scan| scan.total_size_bytes).unwrap_or(0),
        latest_modified_at,
        latest_modified_display,
        last_scanned_at,
        last_scanned_display,
        health,
        index_state,
        lifecycle_state,
        update_command: format!("smart-query update {}", record.name),
        metadata_source: if let Some(status) = freshness {
            match status {
                CollectionFreshnessStatus::Report(_) => {
                    "registry snapshot + live freshness check".to_owned()
                }
                CollectionFreshnessStatus::Error(_) => {
                    "registry snapshot (live freshness check failed)".to_owned()
                }
            }
        } else if scan.is_some() {
            "registry snapshot".to_owned()
        } else {
            "registry metadata only".to_owned()
        },
        freshness: freshness.and_then(|status| match status {
            CollectionFreshnessStatus::Report(report) => {
                Some(build_status_collection_freshness(report))
            }
            CollectionFreshnessStatus::Error(_) => None,
        }),
        freshness_error,
        files: scan
            .map(|scan| build_status_collection_files(&scan.files, &record.name))
            .transpose()?
            .unwrap_or_default(),
    })
}

fn build_live_status_collection(
    record: &CollectionRecord,
    loaded: &LoadedCorpus,
    latest_modified: Option<SystemTime>,
) -> Result<StatusCollection, String> {
    let stats = corpus_stats(&loaded.documents);
    let live_file_summaries = build_live_collection_file_summaries(loaded)?;
    let scanned_at = SystemTime::now();

    Ok(StatusCollection {
        name: record.name.clone(),
        root: loaded.corpus_root.clone(),
        display_root: loaded
            .collection
            .as_ref()
            .map(|collection| collection.display_root.clone())
            .unwrap_or_else(|| PathBuf::from(".")),
        glob: record.glob.clone(),
        qmd_uri_prefix: format!("qmd://{}/", record.name),
        document_count: stats.document_count,
        total_lines: stats.total_lines,
        total_size_bytes: live_file_summaries.iter().map(|file| file.size_bytes).sum(),
        latest_modified_at: latest_modified.map(format_timestamp_iso).transpose()?,
        latest_modified_display: latest_modified
            .map(format_timestamp_for_status)
            .transpose()?,
        last_scanned_at: Some(format_timestamp_iso(scanned_at)?),
        last_scanned_display: Some(format_timestamp_for_status(scanned_at)?),
        health: "live scan only".to_owned(),
        index_state: "metadata snapshot not saved yet".to_owned(),
        lifecycle_state:
            "loaded from collection root for this run (run `smart-query update` to persist)"
                .to_owned(),
        update_command: format!("smart-query update {}", record.name),
        metadata_source: "live filesystem scan".to_owned(),
        freshness: None,
        freshness_error: None,
        files: build_status_collection_files(&live_file_summaries, &record.name)?,
    })
}

fn describe_collection_snapshot(
    scan: &CollectionScanSummary,
    freshness: Option<&CollectionFreshnessStatus>,
) -> (String, String) {
    if scan.document_count == 0 {
        (
            "empty snapshot".to_owned(),
            "metadata snapshot only".to_owned(),
        )
    } else if scan.files.len() != scan.document_count {
        (
            format!(
                "snapshot incomplete ({} of {} file records)",
                scan.files.len(),
                scan.document_count
            ),
            "metadata snapshot incomplete".to_owned(),
        )
    } else if let Some(status) = freshness {
        match status {
            CollectionFreshnessStatus::Report(report) => {
                if report.is_in_sync() {
                    (
                        "snapshot ready".to_owned(),
                        "metadata snapshot current".to_owned(),
                    )
                } else {
                    (
                        format!(
                            "snapshot drift detected ({})",
                            format_collection_drift_counts(report)
                        ),
                        "metadata snapshot stale".to_owned(),
                    )
                }
            }
            CollectionFreshnessStatus::Error(error) => (
                format!("snapshot live check failed ({error})"),
                "metadata snapshot unchecked".to_owned(),
            ),
        }
    } else {
        (
            "snapshot ready".to_owned(),
            "metadata snapshot only".to_owned(),
        )
    }
}

fn build_status_collection_freshness(
    report: &CollectionFreshnessReport,
) -> StatusCollectionFreshness {
    StatusCollectionFreshness {
        state: describe_collection_freshness_state(report),
        unchanged_files: report.unchanged_files,
        modified_files: report.modified_files,
        added_files: report.added_files,
        deleted_files: report.deleted_files,
    }
}

fn describe_collection_freshness_state(report: &CollectionFreshnessReport) -> String {
    if report.is_in_sync() {
        "snapshot matches live filesystem".to_owned()
    } else {
        format!(
            "drift detected ({})",
            format_collection_drift_counts(report)
        )
    }
}

fn describe_collection_freshness_status(status: &CollectionFreshnessStatus) -> String {
    match status {
        CollectionFreshnessStatus::Report(report) => describe_collection_freshness_state(report),
        CollectionFreshnessStatus::Error(error) => {
            format!("live freshness check failed: {error}")
        }
    }
}

fn collection_freshness_status(
    repo_root: &Path,
    record: &CollectionRecord,
) -> Option<CollectionFreshnessStatus> {
    record.scan.as_ref()?;

    Some(
        match compare_collection_snapshot_to_live(repo_root, record) {
            Ok(Some(report)) => CollectionFreshnessStatus::Report(report),
            Ok(None) => return None,
            Err(error) => CollectionFreshnessStatus::Error(error.to_string()),
        },
    )
}

fn format_collection_drift_counts(report: &CollectionFreshnessReport) -> String {
    let mut parts = Vec::new();

    if report.modified_files > 0 {
        parts.push(format!("{} modified", report.modified_files));
    }
    if report.added_files > 0 {
        parts.push(format!("{} added", report.added_files));
    }
    if report.deleted_files > 0 {
        parts.push(format!("{} deleted", report.deleted_files));
    }

    if parts.is_empty() {
        format!("{} unchanged", report.unchanged_files)
    } else {
        parts.join(", ")
    }
}

fn describe_file_freshness_state(state: CollectionFileFreshnessState) -> &'static str {
    match state {
        CollectionFileFreshnessState::InSync => "in sync with snapshot",
        CollectionFileFreshnessState::Modified => "modified since snapshot",
        CollectionFileFreshnessState::Added => "added since snapshot",
        CollectionFileFreshnessState::Deleted => "missing since snapshot",
    }
}

fn build_status_collection_files(
    files: &[CollectionFileSummary],
    collection_name: &str,
) -> Result<Vec<StatusCollectionFile>, String> {
    files
        .iter()
        .map(|file| {
            Ok(StatusCollectionFile {
                path: format!("qmd://{collection_name}/{}", file.path.display()),
                size_bytes: file.size_bytes,
                line_count: file.line_count,
                modified_at: format_unix_seconds_iso(file.modified_unix_seconds)?,
                modified_display: format_unix_seconds_for_status(file.modified_unix_seconds)?,
                title: file.title.clone(),
            })
        })
        .collect()
}

fn build_live_collection_file_summaries(
    loaded: &LoadedCorpus,
) -> Result<Vec<CollectionFileSummary>, String> {
    let mut files = loaded
        .documents
        .iter()
        .map(|document| {
            let path = loaded.corpus_root.join(document.collection_path());
            let metadata = fs::metadata(&path)
                .map_err(|error| format!("failed to read file metadata for {:?}: {error}", path))?;
            let modified = metadata
                .modified()
                .map_err(|error| format!("failed to read modified time for {:?}: {error}", path))?;

            Ok(CollectionFileSummary {
                path: document.collection_path().to_path_buf(),
                size_bytes: metadata.len(),
                line_count: document.line_count(),
                modified_unix_seconds: modified
                    .duration_since(std::time::UNIX_EPOCH)
                    .map_err(|error| {
                        format!("failed to convert modified time for {:?}: {error}", path)
                    })?
                    .as_secs(),
                title: extract_markdown_title(document.text()),
            })
        })
        .collect::<Result<Vec<_>, String>>()?;
    files.sort_by(|left, right| left.path.cmp(&right.path));
    Ok(files)
}

fn build_status_registry(registered_collections: &[StatusCollection]) -> StatusRegistry {
    let mut registry = StatusRegistry {
        state: String::new(),
        registered_collections: registered_collections.len(),
        snapshot_backed_collections: 0,
        metadata_only_collections: 0,
        live_scan_only_collections: 0,
        tracked_files: 0,
        tracked_lines: 0,
        tracked_size_bytes: 0,
        health: StatusRegistryHealth {
            current_snapshots: 0,
            stale_snapshots: 0,
            unchecked_snapshots: 0,
            incomplete_snapshots: 0,
            snapshot_only_collections: 0,
            unchanged_files: 0,
            modified_files: 0,
            added_files: 0,
            deleted_files: 0,
        },
    };

    for collection in registered_collections {
        registry.tracked_files += collection.files.len();
        registry.tracked_lines += collection.total_lines;
        registry.tracked_size_bytes += collection.total_size_bytes;

        match collection.metadata_source.as_str() {
            "registry metadata only" => registry.metadata_only_collections += 1,
            "live filesystem scan" => registry.live_scan_only_collections += 1,
            source if source.starts_with("registry snapshot") => {
                registry.snapshot_backed_collections += 1
            }
            _ => {}
        }

        if let Some(freshness) = collection.freshness.as_ref() {
            if freshness.modified_files == 0
                && freshness.added_files == 0
                && freshness.deleted_files == 0
            {
                registry.health.current_snapshots += 1;
            } else {
                registry.health.stale_snapshots += 1;
            }
            registry.health.unchanged_files += freshness.unchanged_files;
            registry.health.modified_files += freshness.modified_files;
            registry.health.added_files += freshness.added_files;
            registry.health.deleted_files += freshness.deleted_files;
            continue;
        }

        if collection.freshness_error.is_some() {
            registry.health.unchecked_snapshots += 1;
            continue;
        }

        match collection.index_state.as_str() {
            "metadata snapshot current" => registry.health.current_snapshots += 1,
            "metadata snapshot stale" => registry.health.stale_snapshots += 1,
            "metadata snapshot unchecked" => registry.health.unchecked_snapshots += 1,
            "metadata snapshot incomplete" => registry.health.incomplete_snapshots += 1,
            "metadata snapshot only" => registry.health.snapshot_only_collections += 1,
            _ => {}
        }
    }

    registry.state = describe_status_registry_state(&registry);
    registry
}

fn describe_status_registry_state(registry: &StatusRegistry) -> String {
    if registry.registered_collections == 0 {
        "no registered collections".to_owned()
    } else if registry.health.unchecked_snapshots > 0 || registry.health.incomplete_snapshots > 0 {
        "attention required".to_owned()
    } else if registry.health.stale_snapshots > 0 {
        "drift detected".to_owned()
    } else if registry.snapshot_backed_collections == 0 && registry.metadata_only_collections > 0 {
        "update required".to_owned()
    } else if registry.metadata_only_collections > 0
        || registry.live_scan_only_collections > 0
        || registry.health.snapshot_only_collections > 0
    {
        "partial snapshot coverage".to_owned()
    } else {
        "healthy".to_owned()
    }
}

fn render_status_output(status: &StatusOutput, json: bool) -> Result<String, String> {
    if json {
        serde_json::to_string_pretty(status).map_err(|error| error.to_string())
    } else {
        let registry_coverage = [
            format!("{} registered", status.registry.registered_collections),
            format!(
                "{} snapshot-backed",
                status.registry.snapshot_backed_collections
            ),
            format!(
                "{} metadata-only",
                status.registry.metadata_only_collections
            ),
            format!(
                "{} live-scan-only",
                status.registry.live_scan_only_collections
            ),
        ]
        .join(", ");
        let registry_snapshots = [
            format!("{} current", status.registry.health.current_snapshots),
            format!("{} stale", status.registry.health.stale_snapshots),
            format!("{} unchecked", status.registry.health.unchecked_snapshots),
            format!("{} incomplete", status.registry.health.incomplete_snapshots),
            format!(
                "{} snapshot-only",
                status.registry.health.snapshot_only_collections
            ),
        ]
        .join(", ");
        let registry_drift = [
            format!("{} unchanged", status.registry.health.unchanged_files),
            format!("{} modified", status.registry.health.modified_files),
            format!("{} added", status.registry.health.added_files),
            format!("{} deleted", status.registry.health.deleted_files),
        ]
        .join(", ");
        let collection_section = if status.registered_collections.is_empty() {
            "Collections\n  None registered".to_owned()
        } else {
            let lines = status
                .registered_collections
                .iter()
                .flat_map(|collection| {
                    let mut lines = vec![
                        format!("  {} ({})", collection.name, collection.qmd_uri_prefix),
                        format!("    Root:     {}", collection.root.display()),
                        format!("    Display:  {}", collection.display_root.display()),
                        format!("    Pattern:  {}", collection.glob),
                        format!("    Files:    {}", collection.document_count),
                        format!("    Lines:    {}", collection.total_lines),
                        format!("    Bytes:    {}", human_size(collection.total_size_bytes)),
                        format!(
                            "    Updated:  {}",
                            collection
                                .latest_modified_display
                                .as_deref()
                                .unwrap_or("unknown")
                        ),
                        format!(
                            "    Scanned:  {}",
                            collection
                                .last_scanned_display
                                .as_deref()
                                .unwrap_or("unknown")
                        ),
                        format!("    Health:   {}", collection.health),
                        format!("    Index:    {}", collection.index_state),
                        format!("    State:    {}", collection.lifecycle_state),
                    ];
                    if let Some(freshness) = collection.freshness.as_ref() {
                        lines.push(format!("    Freshness: {}", freshness.state));
                    }
                    if let Some(freshness_error) = collection.freshness_error.as_deref() {
                        lines.push(format!(
                            "    Freshness: live check failed ({freshness_error})"
                        ));
                    }
                    lines.extend([
                        format!("    Refresh:  {}", collection.update_command),
                        format!("    Source:   {}", collection.metadata_source),
                        format!("    Metadata: {} file snapshot(s)", collection.files.len()),
                    ]);
                    lines
                })
                .collect::<Vec<_>>()
                .join("\n");

            format!("Collections\n{lines}")
        };

        Ok([
            "smart-query status".to_owned(),
            String::new(),
            "Corpus".to_owned(),
            format!("  Root:      {}", status.corpus_root.display()),
            format!("  Indexing:  {}", status.indexing_mode),
            format!(
                "  Updated:   {}",
                status
                    .latest_modified_display
                    .as_deref()
                    .unwrap_or("unknown")
            ),
            String::new(),
            "Index".to_owned(),
            format!("  State:     {}", status.index.state),
            format!("  Storage:   {}", status.index.storage),
            format!("  Size:      {}", status.index.size_display),
            String::new(),
            "Documents".to_owned(),
            format!("  Total:     {} files loaded", status.document_count),
            format!("  Lines:     {} total lines", status.total_lines),
            String::new(),
            "Registry".to_owned(),
            format!("  State:     {}", status.registry.state),
            format!("  Coverage:  {registry_coverage}"),
            format!("  Snapshots: {registry_snapshots}"),
            format!("  Drift:     {registry_drift}"),
            format!(
                "  Tracked:   {} files / {} lines / {}",
                status.registry.tracked_files,
                status.registry.tracked_lines,
                human_size(status.registry.tracked_size_bytes)
            ),
            String::new(),
            collection_section,
            String::new(),
            "Models".to_owned(),
            format!("  Embedding:   {}", status.models.embedding),
            format!("  Reranking:   {}", status.models.reranking),
            format!("  Generation:  {}", status.models.generation),
            String::new(),
            "Device".to_owned(),
            format!("  GPU:      {}", status.device.gpu),
            format!("  Devices:  {}", status.device.devices.join(", ")),
            format!("  VRAM:     {}", status.device.vram),
            format!("  CPU:      {}", status.device.cpu),
            format!("  Notes:    {}", status.device.notes),
            String::new(),
            "Commands".to_owned(),
            format!("  Implemented: {}", status.implemented_commands.join(", ")),
            format!("  Scaffold:    {}", status.scaffold_commands.join(", ")),
        ]
        .join("\n"))
    }
}

fn run_update(args: UpdateArgs) -> Result<(), String> {
    let cwd = env::current_dir().map_err(|error| error.to_string())?;
    let mut registry = CollectionRegistry::load(&cwd).map_err(|error| error.to_string())?;
    let records = match args.collection.as_deref() {
        Some(name) => vec![registry.refresh(name).map_err(|error| error.to_string())?],
        None => registry.refresh_all().map_err(|error| error.to_string())?,
    };
    registry.save().map_err(|error| error.to_string())?;

    let scope = match args.collection.as_deref() {
        Some(name) => format!("Updated collection `{name}`."),
        None => format!("Updated {} collection(s).", records.len()),
    };
    let details = records
        .iter()
        .map(|record| {
            let scan = record
                .scan
                .as_ref()
                .ok_or_else(|| format!("missing scan summary for collection `{}`", record.name))?;
            let updated = format_unix_seconds_for_status(scan.last_scanned_unix_seconds)?;
            Ok(format!(
                "- {} (qmd://{}/): {} files, {} lines, {}, scanned {}",
                record.name,
                record.name,
                scan.document_count,
                scan.total_lines,
                human_size(scan.total_size_bytes),
                updated
            ))
        })
        .collect::<Result<Vec<_>, String>>()?
        .join("\n");

    println!("{scope}\n{details}");
    Ok(())
}

fn run_collection(command: CollectionCommands) -> Result<(), String> {
    let cwd = env::current_dir().map_err(|error| error.to_string())?;
    let mut registry = CollectionRegistry::load(&cwd).map_err(|error| error.to_string())?;

    match command {
        CollectionCommands::Add { name, path, glob } => {
            let record = registry
                .add(name, PathBuf::from(path), PathBuf::from("."), glob)
                .map_err(|error| error.to_string())?;
            registry.save().map_err(|error| error.to_string())?;
            print_collection_record(&cwd, &record)?;
        }
        CollectionCommands::Remove { name } => {
            let record = registry.remove(&name).map_err(|error| error.to_string())?;
            registry.save().map_err(|error| error.to_string())?;
            print_collection_record(&cwd, &record)?;
        }
        CollectionCommands::Rename { from, to } => {
            let record = registry
                .rename(&from, to)
                .map_err(|error| error.to_string())?;
            registry.save().map_err(|error| error.to_string())?;
            print_collection_record(&cwd, &record)?;
        }
        CollectionCommands::Show { name } => {
            let record = registry.show(&name).map_err(|error| error.to_string())?;
            print_collection_record(&cwd, &record)?;
        }
        CollectionCommands::List => {
            let payload = registry
                .list()
                .iter()
                .map(|record| collection_record_json(&cwd, record))
                .collect::<Vec<_>>();
            println!(
                "{}",
                serde_json::to_string_pretty(&payload).map_err(|error| error.to_string())?
            );
        }
    }

    Ok(())
}

fn print_collection_record(repo_root: &Path, record: &CollectionRecord) -> Result<(), String> {
    println!(
        "{}",
        serde_json::to_string_pretty(&collection_record_json(repo_root, record))
            .map_err(|error| error.to_string())?
    );

    Ok(())
}

fn collection_record_json(repo_root: &Path, record: &CollectionRecord) -> serde_json::Value {
    let resolved_root = resolve_record_path(repo_root, &record.root);
    let resolved_display_root = resolve_record_path(repo_root, &record.display_root);

    serde_json::json!({
        "name": record.name,
        "root": record.root,
        "display_root": record.display_root,
        "glob": record.glob,
        "scan": record.scan,
        "resolved_root": resolved_root,
        "resolved_display_root": resolved_display_root,
        "qmd_uri_prefix": format!("qmd://{}/", record.name),
        "update_command": format!("smart-query update {}", record.name),
    })
}

fn resolve_record_path(repo_root: &Path, path: &Path) -> PathBuf {
    if path.is_absolute() {
        path.to_path_buf()
    } else {
        repo_root.join(path)
    }
}

fn load_corpus(
    args: &CorpusArgs,
    inferred_collection: Option<&str>,
) -> Result<LoadedCorpus, String> {
    let cwd = env::current_dir().map_err(|error| error.to_string())?;
    load_corpus_from(&cwd, args, inferred_collection)
}

fn load_corpus_from(
    cwd: &Path,
    args: &CorpusArgs,
    inferred_collection: Option<&str>,
) -> Result<LoadedCorpus, String> {
    let collection_name = select_collection_name(args.collection.as_deref(), inferred_collection)?;

    let (corpus_root, display_root, collection) = match collection_name.as_deref() {
        Some(name) => {
            let resolved = CollectionRegistry::load(cwd)
                .map_err(|error| error.to_string())?
                .resolve(name)
                .map_err(|error| error.to_string())?;
            (
                resolved.root.clone(),
                resolved.display_root.clone(),
                Some(resolved),
            )
        }
        None => (cwd.join(&args.corpus_root), cwd.to_path_buf(), None),
    };

    let documents = match collection.as_ref() {
        Some(collection) => {
            let pattern = Pattern::new(&collection.glob).map_err(|error| {
                format!(
                    "invalid glob `{}` for collection `{}`: {error}",
                    collection.glob, collection.name
                )
            })?;
            load_text_documents_matching(&corpus_root, &display_root, |collection_path| {
                pattern.matches_path(collection_path)
            })
            .map_err(|error| error.to_string())?
        }
        None => {
            load_text_documents(&corpus_root, &display_root).map_err(|error| error.to_string())?
        }
    };

    Ok(LoadedCorpus {
        documents,
        corpus_root,
        collection,
    })
}

fn select_collection_name(
    explicit: Option<&str>,
    inferred: Option<&str>,
) -> Result<Option<String>, String> {
    match (explicit, inferred) {
        (Some(explicit), Some(inferred)) if explicit != inferred => Err(format!(
            "target collection `{inferred}` does not match --collection `{explicit}`"
        )),
        (Some(explicit), _) => Ok(Some(explicit.to_owned())),
        (None, Some(inferred)) => Ok(Some(inferred.to_owned())),
        (None, None) => Ok(None),
    }
}

fn collection_name_from_targets(targets: &[String]) -> Result<Option<String>, String> {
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

fn collection_name_from_target(target: &str) -> Option<String> {
    target
        .strip_prefix("qmd://")
        .and_then(|rest| rest.split_once('/'))
        .map(|(collection, _)| collection.to_owned())
}

#[derive(Debug)]
struct ParsedTargetReference {
    raw_path: String,
    match_path: String,
    start_line: Option<usize>,
    qmd_collection: Option<String>,
}

fn contains_glob_pattern(path: &str) -> bool {
    path.contains('*') || path.contains('?') || path.contains('[')
}

impl ParsedTargetReference {
    fn parse(target: &str) -> Result<Self, String> {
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

struct LoadedCorpus {
    documents: Vec<smart_query_core::TextDocument>,
    corpus_root: PathBuf,
    collection: Option<ResolvedCollection>,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
struct SearchHitOutput {
    docid: String,
    file: String,
    title: Option<String>,
    snippet: String,
    source: smart_query_core::SourceRange,
    score: f32,
    score_percent: u8,
    raw_score: f32,
    hit_source: smart_query_core::HitSource,
    raw_snippet: String,
}

impl LoadedCorpus {
    fn collection_name(&self) -> Option<&str> {
        self.collection
            .as_ref()
            .map(|collection| collection.name.as_str())
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
struct LsEntry {
    path: String,
    size_bytes: u64,
    modified_at: String,
    modified_display: String,
    metadata_source: String,
    collection_glob: Option<String>,
    last_scanned_at: Option<String>,
    freshness_state: Option<String>,
    snapshot_size_bytes: Option<u64>,
    snapshot_modified_at: Option<String>,
    snapshot_modified_display: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
struct StatusCollection {
    name: String,
    root: PathBuf,
    display_root: PathBuf,
    glob: String,
    qmd_uri_prefix: String,
    document_count: usize,
    total_lines: usize,
    total_size_bytes: u64,
    latest_modified_at: Option<String>,
    latest_modified_display: Option<String>,
    last_scanned_at: Option<String>,
    last_scanned_display: Option<String>,
    health: String,
    index_state: String,
    lifecycle_state: String,
    update_command: String,
    metadata_source: String,
    freshness: Option<StatusCollectionFreshness>,
    freshness_error: Option<String>,
    files: Vec<StatusCollectionFile>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
struct StatusCollectionFreshness {
    state: String,
    unchanged_files: usize,
    modified_files: usize,
    added_files: usize,
    deleted_files: usize,
}

#[derive(Debug, Clone, PartialEq, Eq)]
enum CollectionFreshnessStatus {
    Report(CollectionFreshnessReport),
    Error(String),
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
struct StatusCollectionFile {
    path: String,
    size_bytes: u64,
    line_count: usize,
    modified_at: String,
    modified_display: String,
    title: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
struct StatusIndex {
    state: String,
    storage: String,
    size_display: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
struct StatusModels {
    embedding: String,
    reranking: String,
    generation: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
struct StatusDevice {
    gpu: String,
    devices: Vec<String>,
    vram: String,
    cpu: String,
    notes: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
struct StatusRegistry {
    state: String,
    registered_collections: usize,
    snapshot_backed_collections: usize,
    metadata_only_collections: usize,
    live_scan_only_collections: usize,
    tracked_files: usize,
    tracked_lines: usize,
    tracked_size_bytes: u64,
    health: StatusRegistryHealth,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
struct StatusRegistryHealth {
    current_snapshots: usize,
    stale_snapshots: usize,
    unchecked_snapshots: usize,
    incomplete_snapshots: usize,
    snapshot_only_collections: usize,
    unchanged_files: usize,
    modified_files: usize,
    added_files: usize,
    deleted_files: usize,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
struct StatusOutput {
    corpus_root: PathBuf,
    collection: Option<String>,
    collection_root: Option<PathBuf>,
    display_root: Option<PathBuf>,
    qmd_uri_prefix: Option<String>,
    document_count: usize,
    total_lines: usize,
    latest_modified_at: Option<String>,
    latest_modified_display: Option<String>,
    registry: StatusRegistry,
    indexing_mode: String,
    index: StatusIndex,
    models: StatusModels,
    device: StatusDevice,
    implemented_commands: Vec<&'static str>,
    scaffold_commands: Vec<&'static str>,
    registered_collections: Vec<StatusCollection>,
}

struct PathFormatter {
    collection_name: Option<String>,
    collection_paths_by_repo: BTreeMap<String, String>,
}

impl PathFormatter {
    fn new(documents: &[TextDocument], collection_name: Option<&str>) -> Self {
        let collection_paths_by_repo = documents
            .iter()
            .filter_map(|document| {
                Some((
                    document.path().to_str()?.to_owned(),
                    document.collection_path().to_str()?.to_owned(),
                ))
            })
            .collect();

        Self {
            collection_name: collection_name.map(str::to_owned),
            collection_paths_by_repo,
        }
    }

    fn display_document_path(&self, document: &TextDocument) -> String {
        match (
            self.collection_name.as_deref(),
            document.collection_path().to_str(),
            document.path().to_str(),
        ) {
            (Some(collection), Some(collection_path), _) => {
                format!("qmd://{collection}/{collection_path}")
            }
            (None, _, Some(path)) => path.to_owned(),
            _ => document.path().display().to_string(),
        }
    }

    fn display_path(&self, repo_path: &str) -> String {
        match (
            self.collection_name.as_deref(),
            self.collection_paths_by_repo.get(repo_path),
        ) {
            (Some(collection), Some(collection_path)) => {
                format!("qmd://{collection}/{collection_path}")
            }
            _ => repo_path.to_owned(),
        }
    }

    fn rewrite_slice(
        &self,
        mut slice: smart_query_core::DocumentSlice,
    ) -> smart_query_core::DocumentSlice {
        slice.source.path = self.display_path(&slice.source.path);
        slice
    }
}

fn unimplemented_command(command_name: &str) -> Result<(), String> {
    Err(format!(
        "smart-query scaffold created, but `{command_name}` is not implemented yet. Frozen MVP surface: {}",
        MVP_COMMANDS.join(", ")
    ))
}

#[cfg(test)]
mod tests {
    use std::{fs, path::Path};

    use tempfile::tempdir;

    use smart_query_core::{
        CollectionFileFreshness, CollectionFileFreshnessState, CollectionFileSummary,
        CollectionFreshnessReport, CollectionRecord, DocumentSlice, HitSource, RawHit, SourceRange,
        TextDocument,
    };

    use super::{
        CollectionFreshnessStatus, CorpusArgs, LsEntry, ParsedTargetReference, PathFormatter,
        ResolvedMultiGetTarget, SearchHitOutput, StatusCollection, StatusCollectionFile,
        StatusCollectionFreshness, StatusDevice, StatusIndex, StatusModels, StatusOutput,
        StatusRegistry, StatusRegistryHealth, build_search_hit_output, build_status_collection,
        build_status_registry, collect_missing_multi_get_targets, collection_freshness_status,
        collection_name_from_target, collection_name_from_targets, estimate_search_score,
        expand_multi_get_targets, human_size, load_corpus_from, ls_entries_from_scan,
        render_get_output, render_ls_output, render_multi_get_markdown, render_search_output,
        render_status_output, resolve_multi_get_targets, round_qmd_score, score_percent_from_score,
    };

    #[test]
    fn multi_get_accepts_repeated_and_comma_separated_targets() {
        let targets = vec![
            "fixtures/corpus/memory-notes.md, fixtures/corpus/release-checklist.md".to_owned(),
            "fixtures/corpus/memory-notes.md:3".to_owned(),
        ];

        assert_eq!(
            expand_multi_get_targets(&targets),
            vec![
                "fixtures/corpus/memory-notes.md".to_owned(),
                "fixtures/corpus/release-checklist.md".to_owned(),
                "fixtures/corpus/memory-notes.md:3".to_owned(),
            ]
        );
    }

    #[test]
    fn path_formatter_emits_qmd_uris_when_collection_is_configured() {
        let documents = vec![TextDocument::new_with_collection_path(
            "fixtures/corpus/memory-notes.md",
            "memory-notes.md",
            "# Memory Notes\n",
        )];
        let formatter = PathFormatter::new(&documents, Some("sq-fixtures"));

        assert_eq!(
            formatter.display_document_path(&documents[0]),
            "qmd://sq-fixtures/memory-notes.md"
        );
        assert_eq!(
            formatter.display_path("fixtures/corpus/memory-notes.md"),
            "qmd://sq-fixtures/memory-notes.md"
        );
    }

    #[test]
    fn qmd_targets_infer_collection_name() {
        assert_eq!(
            collection_name_from_target("qmd://sq-fixtures/memory-notes.md:3"),
            Some("sq-fixtures".to_owned())
        );
        assert_eq!(
            collection_name_from_target("fixtures/corpus/memory-notes.md"),
            None
        );
    }

    #[test]
    fn multi_get_rejects_mixed_qmd_collections() {
        let targets = vec![
            "qmd://alpha/one.md".to_owned(),
            "qmd://beta/two.md".to_owned(),
        ];

        let error = collection_name_from_targets(&targets).unwrap_err();
        assert!(error.contains("one collection per command"));
    }

    #[test]
    fn registered_collection_overrides_corpus_root_loading() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
        fs::write(
            repo.path().join("fixtures/corpus/memory-notes.md"),
            "# Memory\ntrust\n",
        )
        .unwrap();
        fs::create_dir_all(repo.path().join("state")).unwrap();
        fs::write(
            repo.path().join("state/collections.json"),
            r#"{
  "collections": [
    {
      "name": "sq-fixtures",
      "root": "fixtures/corpus",
      "display_root": "."
    }
  ]
}
"#,
        )
        .unwrap();

        let loaded = load_corpus_from(
            repo.path(),
            &CorpusArgs {
                corpus_root: Path::new("does/not/matter").to_path_buf(),
                collection: Some("sq-fixtures".to_owned()),
            },
            None,
        )
        .unwrap();

        assert_eq!(loaded.collection_name(), Some("sq-fixtures"));
        assert_eq!(loaded.documents.len(), 1);
        assert_eq!(
            loaded.documents[0].path().display().to_string(),
            "fixtures/corpus/memory-notes.md"
        );
    }

    #[test]
    fn registered_collection_glob_filters_loaded_documents() {
        let repo = tempdir().unwrap();
        fs::create_dir_all(repo.path().join("fixtures/corpus")).unwrap();
        fs::write(
            repo.path().join("fixtures/corpus/memory-notes.md"),
            "# Memory\ntrust\n",
        )
        .unwrap();
        fs::write(
            repo.path().join("fixtures/corpus/ignore.txt"),
            "this should not load\n",
        )
        .unwrap();
        fs::create_dir_all(repo.path().join("state")).unwrap();
        fs::write(
            repo.path().join("state/collections.json"),
            r#"{
  "collections": [
    {
      "name": "sq-fixtures",
      "root": "fixtures/corpus",
      "display_root": ".",
      "glob": "*.md"
    }
  ]
}
"#,
        )
        .unwrap();

        let loaded = load_corpus_from(
            repo.path(),
            &CorpusArgs {
                corpus_root: Path::new("does/not/matter").to_path_buf(),
                collection: Some("sq-fixtures".to_owned()),
            },
            None,
        )
        .unwrap();

        assert_eq!(loaded.documents.len(), 1);
        assert_eq!(
            loaded.documents[0].collection_path(),
            Path::new("memory-notes.md")
        );
    }

    #[test]
    fn multi_get_expands_plain_glob_targets_for_registered_collections() {
        let documents = vec![
            TextDocument::new_with_collection_path(
                "fixtures/corpus/memory-notes.md",
                "memory-notes.md",
                "# Memory Notes\ntrust\n",
            ),
            TextDocument::new_with_collection_path(
                "fixtures/corpus/release-checklist.md",
                "release-checklist.md",
                "# Release Checklist\nship\n",
            ),
        ];

        let targets = resolve_multi_get_targets(
            &documents,
            &["qmd://sq-fixtures/*.md".to_owned()],
            Some("sq-fixtures"),
        )
        .unwrap();

        assert_eq!(
            targets,
            vec![
                ResolvedMultiGetTarget {
                    slice_target: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                    markdown_heading: "memory-notes.md".to_owned(),
                },
                ResolvedMultiGetTarget {
                    slice_target: "qmd://sq-fixtures/release-checklist.md".to_owned(),
                    markdown_heading: "release-checklist.md".to_owned(),
                },
            ]
        );
    }

    #[test]
    fn multi_get_rejects_line_suffixed_glob_targets_for_registered_collections() {
        let documents = vec![
            TextDocument::new_with_collection_path(
                "fixtures/corpus/memory-notes.md",
                "memory-notes.md",
                "# Memory Notes\ntrust\n",
            ),
            TextDocument::new_with_collection_path(
                "fixtures/corpus/release-checklist.md",
                "release-checklist.md",
                "# Release Checklist\nship\n",
            ),
        ];

        let error = resolve_multi_get_targets(
            &documents,
            &["qmd://sq-fixtures/*.md:2".to_owned()],
            Some("sq-fixtures"),
        )
        .unwrap_err();

        assert!(error.contains("No files matched pattern: qmd://sq-fixtures/*.md:2"));
    }

    #[test]
    fn multi_get_recursive_globs_prefer_shallower_paths_before_lexical_order() {
        let documents = vec![
            TextDocument::new_with_collection_path(
                "fixtures/corpus/nested/deeper/grandchild.md",
                "nested/deeper/grandchild.md",
                "# Grandchild\ngrandchild line\n",
            ),
            TextDocument::new_with_collection_path(
                "fixtures/corpus/nested/child.md",
                "nested/child.md",
                "# Child\nchild line\n",
            ),
            TextDocument::new_with_collection_path(
                "fixtures/corpus/root.md",
                "root.md",
                "# Root\nroot line\n",
            ),
        ];

        let targets = resolve_multi_get_targets(
            &documents,
            &["qmd://sq-fixtures/**/*.md".to_owned()],
            Some("sq-fixtures"),
        )
        .unwrap();

        assert_eq!(
            targets,
            vec![
                ResolvedMultiGetTarget {
                    slice_target: "qmd://sq-fixtures/root.md".to_owned(),
                    markdown_heading: "root.md".to_owned(),
                },
                ResolvedMultiGetTarget {
                    slice_target: "qmd://sq-fixtures/nested/child.md".to_owned(),
                    markdown_heading: "nested/child.md".to_owned(),
                },
                ResolvedMultiGetTarget {
                    slice_target: "qmd://sq-fixtures/nested/deeper/grandchild.md".to_owned(),
                    markdown_heading: "nested/deeper/grandchild.md".to_owned(),
                },
            ]
        );
    }

    #[test]
    fn multi_get_reports_explicit_line_targets_as_missing_files() {
        let missing = collect_missing_multi_get_targets(&[
            "qmd://sq-fixtures/memory-notes.md:2".to_owned(),
            "qmd://sq-fixtures/registry-health.md:2".to_owned(),
        ])
        .unwrap();

        assert_eq!(
            missing,
            vec![
                "qmd://sq-fixtures/memory-notes.md:2".to_owned(),
                "qmd://sq-fixtures/registry-health.md:2".to_owned(),
            ]
        );
    }

    #[test]
    fn parsed_target_reference_rejects_invalid_qmd_globs() {
        let error = ParsedTargetReference::parse("qmd://sq-fixtures").unwrap_err();
        assert!(error.contains("expected qmd://<collection>/<path>"));
    }

    #[test]
    fn get_output_defaults_to_plain_text() {
        let slice = smart_query_core::DocumentSlice {
            source: SourceRange {
                path: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                start_line: 2,
                end_line: 3,
            },
            snippet: "trust the path mapping\nkeep raw retrieval visible".to_owned(),
        };

        assert_eq!(
            render_get_output(&slice, false).unwrap(),
            "trust the path mapping\nkeep raw retrieval visible"
        );
    }

    #[test]
    fn get_output_supports_explicit_json() {
        let slice = smart_query_core::DocumentSlice {
            source: SourceRange {
                path: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                start_line: 2,
                end_line: 3,
            },
            snippet: "trust the path mapping\nkeep raw retrieval visible".to_owned(),
        };

        let output = render_get_output(&slice, true).unwrap();

        assert!(output.contains("\"path\": \"qmd://sq-fixtures/memory-notes.md\""));
        assert!(output.contains("\"start_line\": 2"));
        assert!(
            output.contains("\"snippet\": \"trust the path mapping\\nkeep raw retrieval visible\"")
        );
    }

    #[test]
    fn search_output_includes_qmd_style_docid_title_and_snippet_contract() {
        let document = TextDocument::new_with_collection_path(
            "fixtures/corpus/memory-notes.md",
            "memory-notes.md",
            "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
        );
        let other_document = TextDocument::new_with_collection_path(
            "fixtures/corpus/release-checklist.md",
            "release-checklist.md",
            "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
        );
        let documents = vec![document.clone(), other_document];
        let formatter = PathFormatter::new(&documents, Some("sq-fixtures"));
        let output = build_search_hit_output(
            RawHit {
                source: SourceRange {
                    path: "fixtures/corpus/memory-notes.md".to_owned(),
                    start_line: 3,
                    end_line: 3,
                },
                score: 110.14286,
                snippet: "Cell wants trustworthy retrieval over vague synthesis.".to_owned(),
                hit_source: HitSource::Lexical,
            },
            "trust",
            &documents,
            &formatter,
        )
        .unwrap();

        assert_eq!(output.docid, "#b77865");
        assert_eq!(output.file, "qmd://sq-fixtures/memory-notes.md");
        assert_eq!(output.title.as_deref(), Some("Memory Notes"));
        assert_eq!(
            output.snippet,
            "@@ -2,4 @@ (1 before, 0 after)\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n"
        );
        assert_eq!(
            output.raw_snippet,
            "Cell wants trustworthy retrieval over vague synthesis."
        );
        assert_eq!(output.source.path, "qmd://sq-fixtures/memory-notes.md");
        assert_eq!(output.source.start_line, 3);
        assert_eq!(output.source.end_line, 3);
        assert!((output.score - 0.88).abs() < f32::EPSILON);
        assert_eq!(output.score_percent, 88);
        assert!((output.raw_score - 110.14286).abs() < 0.0001);
    }

    #[test]
    fn score_heuristic_tracks_current_fixture_queries() {
        let documents = vec![
            TextDocument::new_with_collection_path(
                "fixtures/corpus/memory-notes.md",
                "memory-notes.md",
                "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
            ),
            TextDocument::new_with_collection_path(
                "fixtures/corpus/release-checklist.md",
                "release-checklist.md",
                "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
            ),
        ];

        assert_eq!(
            estimate_search_score("trust", &documents, &documents[0], 3),
            0.88
        );
        assert_eq!(
            estimate_search_score("line mapping", &documents, &documents[0], 4),
            0.85
        );
        assert_eq!(
            estimate_search_score("line mapping", &documents, &documents[1], 4),
            0.85
        );
        assert_eq!(
            estimate_search_score("trustworthy retrieval", &documents, &documents[0], 3),
            0.89
        );
        assert_eq!(score_percent_from_score(0.88), 88);
        assert_eq!(score_percent_from_score(0.85), 85);
        assert_eq!(score_percent_from_score(0.89), 89);
    }

    #[test]
    fn score_heuristic_tracks_expanded_corpus_drift_cases() {
        let documents = vec![
            TextDocument::new_with_collection_path(
                "fixtures/corpus-expanded/memory-notes.md",
                "memory-notes.md",
                "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
            ),
            TextDocument::new_with_collection_path(
                "fixtures/corpus-expanded/release-checklist.md",
                "release-checklist.md",
                "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
            ),
            TextDocument::new_with_collection_path(
                "fixtures/corpus-expanded/search-playbook.md",
                "search-playbook.md",
                "# Search Playbook\n\nUse deterministic corpus growth to test snippet stability.\nBroader query coverage matters for side by side parity.\n",
            ),
            TextDocument::new_with_collection_path(
                "fixtures/corpus-expanded/registry-health.md",
                "registry-health.md",
                "# Registry Health\n\nAggregate registry health summaries should stay honest.\nSnapshot drift must remain visible in status output.\n",
            ),
        ];

        assert_eq!(
            estimate_search_score("line mapping", &documents, &documents[0], 4),
            0.82
        );
        assert_eq!(
            estimate_search_score("trust", &documents, &documents[0], 3),
            0.86
        );
        assert_eq!(
            estimate_search_score("cargo workspace", &documents, &documents[1], 3),
            0.87
        );
        assert_eq!(
            estimate_search_score("qmd evidence", &documents, &documents[1], 5),
            0.89
        );
        assert_eq!(
            estimate_search_score("snippet stability", &documents, &documents[2], 3),
            0.91
        );
        assert_eq!(
            estimate_search_score("path and line mapping", &documents, &documents[0], 4),
            0.83
        );
        assert_eq!(
            estimate_search_score("ship cargo workspace", &documents, &documents[1], 3),
            0.89
        );
        assert_eq!(
            estimate_search_score("cargo workspace scaffold", &documents, &documents[1], 3),
            0.89
        );
        assert_eq!(
            estimate_search_score("aggregate registry health", &documents, &documents[3], 3),
            0.96
        );
        assert_eq!(
            estimate_search_score("aggregate registry", &documents, &documents[3], 3),
            0.94
        );
        assert_eq!(
            estimate_search_score("snapshot", &documents, &documents[3], 4),
            0.88
        );
        assert_eq!(
            estimate_search_score("deterministic corpus", &documents, &documents[2], 3),
            0.93
        );
        assert_eq!(
            estimate_search_score("cell wants", &documents, &documents[0], 3),
            0.86
        );
        assert_eq!(
            estimate_search_score("corpus", &documents, &documents[2], 3),
            0.91
        );
        assert_eq!(
            estimate_search_score("memory", &documents, &documents[0], 1),
            0.81
        );
        assert_eq!(
            estimate_search_score("summary", &documents, &documents[3], 3),
            0.87
        );
        assert_eq!(
            estimate_search_score("side by side parity", &documents, &documents[2], 4),
            0.91
        );
    }

    #[test]
    fn normalized_display_terms_drop_filler_terms_when_real_terms_exist() {
        assert_eq!(
            super::normalized_display_terms("path and line mapping"),
            vec!["path", "line", "mapping"]
        );
        assert_eq!(
            super::normalized_display_terms("by and the"),
            vec!["by", "and", "the"]
        );
    }

    #[test]
    fn canonicalization_keeps_non_plural_us_endings_intact() {
        assert_eq!(super::canonicalize_search_term("corpus"), "corpus");
        assert_eq!(super::canonicalize_search_term("status"), "status");
        assert_eq!(super::canonicalize_search_term("summaries"), "summary");
    }

    #[test]
    fn score_heuristic_matches_simple_plural_query_variants() {
        let documents = vec![
            TextDocument::new_with_collection_path(
                "fixtures/corpus/memory-notes.md",
                "memory-notes.md",
                "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
            ),
            TextDocument::new_with_collection_path(
                "fixtures/corpus/search-playbook.md",
                "search-playbook.md",
                "# Search Playbook\n\nUse deterministic corpus growth to test snippet stability.\nBroader query coverage matters for side by side parity.\n",
            ),
            TextDocument::new_with_collection_path(
                "fixtures/corpus/registry-health.md",
                "registry-health.md",
                "# Registry Health\n\nAggregate registry health summaries should stay honest.\nSnapshot drift must remain visible in status output.\n",
            ),
        ];

        assert_eq!(
            estimate_search_score("matter", &documents, &documents[0], 4),
            estimate_search_score("matters", &documents, &documents[0], 4)
        );
        assert_eq!(
            estimate_search_score("matter", &documents, &documents[1], 4),
            estimate_search_score("matters", &documents, &documents[1], 4)
        );
        assert_eq!(
            estimate_search_score("registry", &documents, &documents[2], 1),
            estimate_search_score("registries", &documents, &documents[2], 1)
        );
        assert_eq!(
            estimate_search_score("summary", &documents, &documents[2], 3),
            estimate_search_score("summaries", &documents, &documents[2], 3)
        );
    }

    #[test]
    fn qmd_like_score_is_rounded_to_two_decimals() {
        assert_eq!(round_qmd_score(0.8751), 0.88);
        assert_eq!(round_qmd_score(0.8449), 0.84);
        assert_eq!(round_qmd_score(0.0), 0.0);
    }

    #[test]
    fn search_human_output_uses_raw_score_but_json_uses_qmd_like_score() {
        let hit = SearchHitOutput {
            docid: "#b77865".to_owned(),
            file: "qmd://sq-fixtures/memory-notes.md".to_owned(),
            title: Some("Memory Notes".to_owned()),
            snippet: "@@ -3,3 @@ (2 before, 0 after)\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n".to_owned(),
            source: SourceRange {
                path: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                start_line: 4,
                end_line: 4,
            },
            score: 0.88,
            score_percent: 88,
            raw_score: 110.0,
            hit_source: HitSource::Lexical,
            raw_snippet: "Path and line mapping matter more than glossy demos.".to_owned(),
        };

        let json = render_search_output(std::slice::from_ref(&hit), true).unwrap();
        let human = render_search_output(&[hit], false).unwrap();

        assert!(json.contains("\"score\": 0.88"));
        assert!(json.contains("\"raw_score\": 110.0"));
        assert!(human.contains("Score:  88% (110.00 raw)"));
    }

    #[test]
    fn search_output_defaults_to_human_result_blocks() {
        let output = render_search_output(
            &[SearchHitOutput {
                docid: "#b77865".to_owned(),
                file: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                title: Some("Memory Notes".to_owned()),
                snippet: "@@ -3,3 @@ (2 before, 0 after)\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n".to_owned(),
                source: SourceRange {
                    path: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                    start_line: 4,
                    end_line: 4,
                },
                score: 0.84,
                score_percent: 84,
                raw_score: 220.0,
                hit_source: HitSource::Lexical,
                raw_snippet: "Path and line mapping matter more than glossy demos.".to_owned(),
            }],
            false,
        )
        .unwrap();

        assert!(output.contains("qmd://sq-fixtures/memory-notes.md:4 #b77865"));
        assert!(output.contains("Title: Memory Notes"));
        assert!(output.contains("Score:  84% (220.00 raw)"));
        assert!(output.contains("@@ -3,3 @@ (2 before, 0 after)"));
    }

    #[test]
    fn search_output_supports_explicit_json() {
        let output = render_search_output(
            &[SearchHitOutput {
                docid: "#b77865".to_owned(),
                file: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                title: Some("Memory Notes".to_owned()),
                snippet: "@@ -3,3 @@ (2 before, 0 after)\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n".to_owned(),
                source: SourceRange {
                    path: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                    start_line: 4,
                    end_line: 4,
                },
                score: 0.84,
                score_percent: 84,
                raw_score: 220.0,
                hit_source: HitSource::Lexical,
                raw_snippet: "Path and line mapping matter more than glossy demos.".to_owned(),
            }],
            true,
        )
        .unwrap();

        assert!(output.contains("\"docid\": \"#b77865\""));
        assert!(output.contains("\"file\": \"qmd://sq-fixtures/memory-notes.md\""));
        assert!(output.contains("\"score\": 0.84"));
        assert!(output.contains("\"score_percent\": 84"));
        assert!(output.contains("\"raw_score\": 220.0"));
    }

    #[test]
    fn ls_output_defaults_to_plain_text_rows() {
        let output = render_ls_output(
            &[LsEntry {
                path: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                size_bytes: 124,
                modified_at: "2026-04-10T04:48:00Z".to_owned(),
                modified_display: "Apr 10 04:48".to_owned(),
                metadata_source: "registry snapshot".to_owned(),
                collection_glob: Some("*.md".to_owned()),
                last_scanned_at: Some("2026-04-10T04:49:00Z".to_owned()),
                freshness_state: None,
                snapshot_size_bytes: None,
                snapshot_modified_at: None,
                snapshot_modified_display: None,
            }],
            false,
        )
        .unwrap();

        assert_eq!(
            output,
            "124 B  Apr 10 04:48  qmd://sq-fixtures/memory-notes.md"
        );
    }

    #[test]
    fn ls_output_supports_explicit_json() {
        let output = render_ls_output(
            &[LsEntry {
                path: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                size_bytes: 124,
                modified_at: "2026-04-10T04:48:00Z".to_owned(),
                modified_display: "Apr 10 04:48".to_owned(),
                metadata_source: "registry snapshot".to_owned(),
                collection_glob: Some("*.md".to_owned()),
                last_scanned_at: Some("2026-04-10T04:49:00Z".to_owned()),
                freshness_state: None,
                snapshot_size_bytes: None,
                snapshot_modified_at: None,
                snapshot_modified_display: None,
            }],
            true,
        )
        .unwrap();

        assert!(output.contains("\"path\": \"qmd://sq-fixtures/memory-notes.md\""));
        assert!(output.contains("\"size_bytes\": 124"));
        assert!(output.contains("\"modified_at\": \"2026-04-10T04:48:00Z\""));
        assert!(output.contains("\"metadata_source\": \"registry snapshot\""));
        assert!(output.contains("\"collection_glob\": \"*.md\""));
    }

    #[test]
    fn ls_can_use_registry_scan_file_metadata() {
        let entries = ls_entries_from_scan(
            &CollectionRecord {
                name: "sq-fixtures".to_owned(),
                root: Path::new("fixtures/corpus").to_path_buf(),
                display_root: Path::new(".").to_path_buf(),
                glob: "*.md".to_owned(),
                scan: Some(smart_query_core::CollectionScanSummary {
                    document_count: 1,
                    total_lines: 4,
                    total_size_bytes: 124,
                    latest_modified_unix_seconds: Some(1_775_796_480),
                    last_scanned_unix_seconds: 1_775_796_500,
                    files: vec![CollectionFileSummary {
                        path: Path::new("memory-notes.md").to_path_buf(),
                        size_bytes: 124,
                        line_count: 4,
                        modified_unix_seconds: 1_775_796_480,
                        title: Some("Memory Notes".to_owned()),
                    }],
                }),
            },
            Some("sq-fixtures"),
            None,
        )
        .unwrap();

        assert_eq!(entries.len(), 1);
        assert_eq!(entries[0].path, "qmd://sq-fixtures/memory-notes.md");
        assert_eq!(entries[0].size_bytes, 124);
        assert_eq!(entries[0].modified_at, "2026-04-10T04:48:00Z");
        assert_eq!(entries[0].metadata_source, "registry snapshot");
        assert_eq!(entries[0].collection_glob.as_deref(), Some("*.md"));
        assert_eq!(entries[0].freshness_state, None);
    }

    #[test]
    fn ls_can_surface_snapshot_freshness_drift_in_json_metadata() {
        let entries = ls_entries_from_scan(
            &CollectionRecord {
                name: "sq-fixtures".to_owned(),
                root: Path::new("fixtures/corpus").to_path_buf(),
                display_root: Path::new(".").to_path_buf(),
                glob: "*.md".to_owned(),
                scan: Some(smart_query_core::CollectionScanSummary {
                    document_count: 1,
                    total_lines: 4,
                    total_size_bytes: 124,
                    latest_modified_unix_seconds: Some(1_775_796_480),
                    last_scanned_unix_seconds: 1_775_796_500,
                    files: vec![CollectionFileSummary {
                        path: Path::new("memory-notes.md").to_path_buf(),
                        size_bytes: 124,
                        line_count: 4,
                        modified_unix_seconds: 1_775_796_480,
                        title: Some("Memory Notes".to_owned()),
                    }],
                }),
            },
            Some("sq-fixtures"),
            Some(&CollectionFreshnessReport {
                files: vec![CollectionFileFreshness {
                    path: Path::new("memory-notes.md").to_path_buf(),
                    state: CollectionFileFreshnessState::Modified,
                    snapshot: Some(CollectionFileSummary {
                        path: Path::new("memory-notes.md").to_path_buf(),
                        size_bytes: 124,
                        line_count: 4,
                        modified_unix_seconds: 1_775_796_480,
                        title: Some("Memory Notes".to_owned()),
                    }),
                    live: Some(CollectionFileSummary {
                        path: Path::new("memory-notes.md").to_path_buf(),
                        size_bytes: 150,
                        line_count: 5,
                        modified_unix_seconds: 1_775_796_540,
                        title: Some("Memory Notes".to_owned()),
                    }),
                }],
                unchanged_files: 0,
                modified_files: 1,
                added_files: 0,
                deleted_files: 0,
            }),
        )
        .unwrap();

        assert_eq!(entries.len(), 1);
        assert_eq!(entries[0].size_bytes, 150);
        assert_eq!(
            entries[0].metadata_source,
            "live filesystem metadata + snapshot freshness check"
        );
        assert_eq!(
            entries[0].freshness_state.as_deref(),
            Some("modified since snapshot")
        );
        assert_eq!(entries[0].snapshot_size_bytes, Some(124));
        assert_eq!(
            entries[0].snapshot_modified_at.as_deref(),
            Some("2026-04-10T04:48:00Z")
        );
    }

    #[test]
    fn multi_get_markdown_prefers_qmd_like_headings_titles_and_truncation() {
        let documents = vec![
            TextDocument::new_with_collection_path(
                "fixtures/corpus/memory-notes.md",
                "memory-notes.md",
                "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
            ),
            TextDocument::new_with_collection_path(
                "fixtures/corpus/release-checklist.md",
                "release-checklist.md",
                "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.\nFreeze the MVP command surface from qmd evidence.\n",
            ),
        ];

        let output = render_multi_get_markdown(
            &[
                DocumentSlice {
                    source: SourceRange {
                        path: "fixtures/corpus/memory-notes.md".to_owned(),
                        start_line: 1,
                        end_line: 4,
                    },
                    snippet: "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.".to_owned(),
                },
                DocumentSlice {
                    source: SourceRange {
                        path: "fixtures/corpus/release-checklist.md".to_owned(),
                        start_line: 1,
                        end_line: 4,
                    },
                    snippet: "# Release Checklist\n\nShip the Cargo workspace scaffold.\nValidate snippet and line-range mapping.".to_owned(),
                },
            ],
            &[
                ResolvedMultiGetTarget {
                    slice_target: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                    markdown_heading: "memory-notes.md".to_owned(),
                },
                ResolvedMultiGetTarget {
                    slice_target: "qmd://sq-fixtures/release-checklist.md".to_owned(),
                    markdown_heading: "release-checklist.md".to_owned(),
                },
            ],
            &documents,
        )
        .unwrap();

        assert!(output.contains("## memory-notes.md"));
        assert!(output.contains("**Title:** Memory Notes"));
        assert!(output.contains("[... truncated 1 more lines]"));
        assert!(output.contains("## release-checklist.md"));
        assert!(output.contains("[... truncated 2 more lines]"));
        assert!(!output.contains("qmd://sq-fixtures/"));
    }

    #[test]
    fn multi_get_markdown_preserves_qmd_uri_headings_for_explicit_qmd_targets() {
        let documents = vec![TextDocument::new_with_collection_path(
            "fixtures/corpus/memory-notes.md",
            "memory-notes.md",
            "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.\n",
        )];

        let output = render_multi_get_markdown(
            &[DocumentSlice {
                source: SourceRange {
                    path: "fixtures/corpus/memory-notes.md".to_owned(),
                    start_line: 1,
                    end_line: 4,
                },
                snippet: "# Memory Notes\n\nCell wants trustworthy retrieval over vague synthesis.\nPath and line mapping matter more than glossy demos.".to_owned(),
            }],
            &[ResolvedMultiGetTarget {
                slice_target: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                markdown_heading: "qmd://sq-fixtures/memory-notes.md".to_owned(),
            }],
            &documents,
        )
        .unwrap();

        assert!(output.contains("## qmd://sq-fixtures/memory-notes.md"));
    }

    #[test]
    fn multi_get_markdown_preserves_terminal_newline_for_untruncated_sections() {
        let documents = vec![TextDocument::new_with_collection_path(
            "fixtures/corpus/root.md",
            "root.md",
            "# Root\nroot line",
        )];

        let output = render_multi_get_markdown(
            &[DocumentSlice {
                source: SourceRange {
                    path: "fixtures/corpus/root.md".to_owned(),
                    start_line: 1,
                    end_line: 2,
                },
                snippet: "# Root\nroot line".to_owned(),
            }],
            &[ResolvedMultiGetTarget {
                slice_target: "qmd://sq-fixtures/root.md".to_owned(),
                markdown_heading: "root.md".to_owned(),
            }],
            &documents,
        )
        .unwrap();

        assert_eq!(
            output.lines().collect::<Vec<_>>(),
            vec![
                "## root.md",
                "",
                "**Title:** Root",
                "",
                "```",
                "# Root",
                "root line",
                "",
                "```",
            ]
        );
    }

    #[test]
    fn status_output_defaults_to_human_summary() {
        let output = render_status_output(
            &StatusOutput {
                corpus_root: Path::new("fixtures/corpus").to_path_buf(),
                collection: Some("sq-fixtures".to_owned()),
                collection_root: Some(Path::new("fixtures/corpus").to_path_buf()),
                display_root: Some(Path::new(".").to_path_buf()),
                qmd_uri_prefix: Some("qmd://sq-fixtures/".to_owned()),
                document_count: 2,
                total_lines: 11,
                latest_modified_at: Some("2026-04-10T10:30:00Z".to_owned()),
                latest_modified_display: Some("2026-04-10 10:30 UTC".to_owned()),
                registry: StatusRegistry {
                    state: "partial snapshot coverage".to_owned(),
                    registered_collections: 1,
                    snapshot_backed_collections: 1,
                    metadata_only_collections: 0,
                    live_scan_only_collections: 0,
                    tracked_files: 1,
                    tracked_lines: 11,
                    tracked_size_bytes: 322,
                    health: StatusRegistryHealth {
                        current_snapshots: 0,
                        stale_snapshots: 0,
                        unchecked_snapshots: 0,
                        incomplete_snapshots: 0,
                        snapshot_only_collections: 1,
                        unchanged_files: 0,
                        modified_files: 0,
                        added_files: 0,
                        deleted_files: 0,
                    },
                },
                indexing_mode: "direct-scan registry-backed collection snapshots".to_owned(),
                index: StatusIndex {
                    state: "metadata snapshot only".to_owned(),
                    storage: "registry metadata in state/collections.json".to_owned(),
                    size_display: "2 files / 11 lines / 322 B tracked".to_owned(),
                },
                models: StatusModels {
                    embedding: "not configured".to_owned(),
                    reranking: "not configured".to_owned(),
                    generation: "n/a (retrieval-only engine)".to_owned(),
                },
                device: StatusDevice {
                    gpu: "not probed".to_owned(),
                    devices: vec!["host default".to_owned()],
                    vram: "n/a".to_owned(),
                    cpu: "host default".to_owned(),
                    notes: "current runnable slice is a direct lexical scan with no accelerator integration"
                        .to_owned(),
                },
                implemented_commands: vec![
                    "search",
                    "get",
                    "multi-get",
                    "collection",
                    "ls",
                    "status",
                    "update",
                ],
                scaffold_commands: vec!["query", "vsearch", "embed", "cleanup"],
                registered_collections: vec![StatusCollection {
                    name: "sq-fixtures".to_owned(),
                    root: Path::new("fixtures/corpus").to_path_buf(),
                    display_root: Path::new(".").to_path_buf(),
                    glob: "*.md".to_owned(),
                    qmd_uri_prefix: "qmd://sq-fixtures/".to_owned(),
                    document_count: 2,
                    total_lines: 11,
                    total_size_bytes: 322,
                    latest_modified_at: Some("2026-04-10T10:30:00Z".to_owned()),
                    latest_modified_display: Some("2026-04-10 10:30 UTC".to_owned()),
                    last_scanned_at: Some("2026-04-10T10:30:10Z".to_owned()),
                    last_scanned_display: Some("2026-04-10 10:30 UTC".to_owned()),
                    health: "snapshot ready".to_owned(),
                    index_state: "metadata snapshot only".to_owned(),
                    lifecycle_state: "last updated 2026-04-10 10:30 UTC".to_owned(),
                    update_command: "smart-query update sq-fixtures".to_owned(),
                    metadata_source: "registry snapshot".to_owned(),
                    freshness: None,
                    freshness_error: None,
                    files: vec![StatusCollectionFile {
                        path: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                        size_bytes: 124,
                        line_count: 4,
                        modified_at: "2026-04-10T10:29:00Z".to_owned(),
                        modified_display: "2026-04-10 10:29 UTC".to_owned(),
                        title: Some("Memory Notes".to_owned()),
                    }],
                }],
            },
            false,
        )
        .unwrap();

        assert!(output.contains("smart-query status"));
        assert!(output.contains("Indexing:  direct-scan registry-backed collection snapshots"));
        assert!(output.contains("Registry"));
        assert!(output.contains("State:     partial snapshot coverage"));
        assert!(output.contains(
            "Coverage:  1 registered, 1 snapshot-backed, 0 metadata-only, 0 live-scan-only"
        ));
        assert!(output.contains("State:     metadata snapshot only"));
        assert!(output.contains("sq-fixtures (qmd://sq-fixtures/)"));
        assert!(output.contains("Pattern:  *.md"));
        assert!(output.contains("Bytes:    322 B"));
        assert!(output.contains("Metadata: 1 file snapshot(s)"));
        assert!(output.contains("Health:   snapshot ready"));
        assert!(output.contains("Refresh:  smart-query update sq-fixtures"));
        assert!(output.contains("Source:   registry snapshot"));
        assert!(output.contains("Embedding:   not configured"));
        assert!(output.contains("GPU:      not probed"));
        assert!(output.contains("State:    last updated 2026-04-10 10:30 UTC"));
    }

    #[test]
    fn status_output_supports_explicit_json() {
        let output = render_status_output(
            &StatusOutput {
                corpus_root: Path::new("fixtures/corpus").to_path_buf(),
                collection: Some("sq-fixtures".to_owned()),
                collection_root: Some(Path::new("fixtures/corpus").to_path_buf()),
                display_root: Some(Path::new(".").to_path_buf()),
                qmd_uri_prefix: Some("qmd://sq-fixtures/".to_owned()),
                document_count: 2,
                total_lines: 11,
                latest_modified_at: Some("2026-04-10T10:30:00Z".to_owned()),
                latest_modified_display: Some("2026-04-10 10:30 UTC".to_owned()),
                registry: StatusRegistry {
                    state: "partial snapshot coverage".to_owned(),
                    registered_collections: 1,
                    snapshot_backed_collections: 1,
                    metadata_only_collections: 0,
                    live_scan_only_collections: 0,
                    tracked_files: 1,
                    tracked_lines: 11,
                    tracked_size_bytes: 322,
                    health: StatusRegistryHealth {
                        current_snapshots: 0,
                        stale_snapshots: 0,
                        unchecked_snapshots: 0,
                        incomplete_snapshots: 0,
                        snapshot_only_collections: 1,
                        unchanged_files: 0,
                        modified_files: 0,
                        added_files: 0,
                        deleted_files: 0,
                    },
                },
                indexing_mode: "direct-scan registry-backed collection snapshots".to_owned(),
                index: StatusIndex {
                    state: "metadata snapshot only".to_owned(),
                    storage: "registry metadata in state/collections.json".to_owned(),
                    size_display: "2 files / 11 lines / 322 B tracked".to_owned(),
                },
                models: StatusModels {
                    embedding: "not configured".to_owned(),
                    reranking: "not configured".to_owned(),
                    generation: "n/a (retrieval-only engine)".to_owned(),
                },
                device: StatusDevice {
                    gpu: "not probed".to_owned(),
                    devices: vec!["host default".to_owned()],
                    vram: "n/a".to_owned(),
                    cpu: "host default".to_owned(),
                    notes: "current runnable slice is a direct lexical scan with no accelerator integration"
                        .to_owned(),
                },
                implemented_commands: vec![
                    "search",
                    "get",
                    "multi-get",
                    "collection",
                    "ls",
                    "status",
                    "update",
                ],
                scaffold_commands: vec!["query", "vsearch", "embed", "cleanup"],
                registered_collections: vec![StatusCollection {
                    name: "sq-fixtures".to_owned(),
                    root: Path::new("fixtures/corpus").to_path_buf(),
                    display_root: Path::new(".").to_path_buf(),
                    glob: "*.md".to_owned(),
                    qmd_uri_prefix: "qmd://sq-fixtures/".to_owned(),
                    document_count: 2,
                    total_lines: 11,
                    total_size_bytes: 322,
                    latest_modified_at: Some("2026-04-10T10:30:00Z".to_owned()),
                    latest_modified_display: Some("2026-04-10 10:30 UTC".to_owned()),
                    last_scanned_at: Some("2026-04-10T10:30:10Z".to_owned()),
                    last_scanned_display: Some("2026-04-10 10:30 UTC".to_owned()),
                    health: "snapshot ready".to_owned(),
                    index_state: "metadata snapshot only".to_owned(),
                    lifecycle_state: "last updated 2026-04-10 10:30 UTC".to_owned(),
                    update_command: "smart-query update sq-fixtures".to_owned(),
                    metadata_source: "registry snapshot".to_owned(),
                    freshness: None,
                    freshness_error: None,
                    files: vec![StatusCollectionFile {
                        path: "qmd://sq-fixtures/memory-notes.md".to_owned(),
                        size_bytes: 124,
                        line_count: 4,
                        modified_at: "2026-04-10T10:29:00Z".to_owned(),
                        modified_display: "2026-04-10 10:29 UTC".to_owned(),
                        title: Some("Memory Notes".to_owned()),
                    }],
                }],
            },
            true,
        )
        .unwrap();

        assert!(output.contains("\"collection\": \"sq-fixtures\""));
        assert!(
            output.contains(
                "\"indexing_mode\": \"direct-scan registry-backed collection snapshots\""
            )
        );
        assert!(output.contains("\"index\""));
        assert!(output.contains("\"models\""));
        assert!(output.contains("\"device\""));
        assert!(output.contains("\"registry\""));
        assert!(output.contains("\"state\": \"partial snapshot coverage\""));
        assert!(output.contains("\"registered_collections\""));
        assert!(output.contains("\"files\""));
        assert!(output.contains("\"glob\": \"*.md\""));
        assert!(output.contains("\"update_command\": \"smart-query update sq-fixtures\""));
        assert!(output.contains("\"metadata_source\": \"registry snapshot\""));
        assert!(output.contains("\"total_size_bytes\": 322"));
    }

    #[test]
    fn status_output_can_surface_snapshot_freshness_summary() {
        let output = render_status_output(
            &StatusOutput {
                corpus_root: Path::new("fixtures/corpus").to_path_buf(),
                collection: Some("sq-fixtures".to_owned()),
                collection_root: Some(Path::new("fixtures/corpus").to_path_buf()),
                display_root: Some(Path::new(".").to_path_buf()),
                qmd_uri_prefix: Some("qmd://sq-fixtures/".to_owned()),
                document_count: 2,
                total_lines: 11,
                latest_modified_at: Some("2026-04-10T10:30:00Z".to_owned()),
                latest_modified_display: Some("2026-04-10 10:30 UTC".to_owned()),
                registry: StatusRegistry {
                    state: "drift detected".to_owned(),
                    registered_collections: 1,
                    snapshot_backed_collections: 1,
                    metadata_only_collections: 0,
                    live_scan_only_collections: 0,
                    tracked_files: 0,
                    tracked_lines: 11,
                    tracked_size_bytes: 322,
                    health: StatusRegistryHealth {
                        current_snapshots: 0,
                        stale_snapshots: 1,
                        unchecked_snapshots: 0,
                        incomplete_snapshots: 0,
                        snapshot_only_collections: 0,
                        unchanged_files: 0,
                        modified_files: 1,
                        added_files: 1,
                        deleted_files: 0,
                    },
                },
                indexing_mode: "direct-scan registry-backed collection snapshots".to_owned(),
                index: StatusIndex {
                    state: "metadata snapshot stale".to_owned(),
                    storage: "registry metadata in state/collections.json".to_owned(),
                    size_display: "2 files / 11 lines / 322 B tracked".to_owned(),
                },
                models: StatusModels {
                    embedding: "not configured".to_owned(),
                    reranking: "not configured".to_owned(),
                    generation: "n/a (retrieval-only engine)".to_owned(),
                },
                device: StatusDevice {
                    gpu: "not probed".to_owned(),
                    devices: vec!["host default".to_owned()],
                    vram: "n/a".to_owned(),
                    cpu: "host default".to_owned(),
                    notes: "current runnable slice is a direct lexical scan with no accelerator integration"
                        .to_owned(),
                },
                implemented_commands: vec![
                    "search",
                    "get",
                    "multi-get",
                    "collection",
                    "ls",
                    "status",
                    "update",
                ],
                scaffold_commands: vec!["query", "vsearch", "embed", "cleanup"],
                registered_collections: vec![StatusCollection {
                    name: "sq-fixtures".to_owned(),
                    root: Path::new("fixtures/corpus").to_path_buf(),
                    display_root: Path::new(".").to_path_buf(),
                    glob: "*.md".to_owned(),
                    qmd_uri_prefix: "qmd://sq-fixtures/".to_owned(),
                    document_count: 2,
                    total_lines: 11,
                    total_size_bytes: 322,
                    latest_modified_at: Some("2026-04-10T10:30:00Z".to_owned()),
                    latest_modified_display: Some("2026-04-10 10:30 UTC".to_owned()),
                    last_scanned_at: Some("2026-04-10T10:30:10Z".to_owned()),
                    last_scanned_display: Some("2026-04-10 10:30 UTC".to_owned()),
                    health: "snapshot drift detected (1 modified, 1 added)".to_owned(),
                    index_state: "metadata snapshot stale".to_owned(),
                    lifecycle_state: "last updated 2026-04-10 10:30 UTC (drift detected (1 modified, 1 added))".to_owned(),
                    update_command: "smart-query update sq-fixtures".to_owned(),
                    metadata_source: "registry snapshot + live freshness check".to_owned(),
                    freshness: Some(StatusCollectionFreshness {
                        state: "drift detected (1 modified, 1 added)".to_owned(),
                        unchanged_files: 0,
                        modified_files: 1,
                        added_files: 1,
                        deleted_files: 0,
                    }),
                    freshness_error: None,
                    files: vec![],
                }],
            },
            true,
        )
        .unwrap();

        assert!(output.contains("\"index_state\": \"metadata snapshot stale\""));
        assert!(output.contains("\"registry\""));
        assert!(output.contains("\"stale_snapshots\": 1"));
        assert!(output.contains("\"freshness\""));
        assert!(output.contains("\"modified_files\": 1"));
        assert!(output.contains("\"added_files\": 1"));
    }

    #[test]
    fn status_output_can_surface_live_freshness_check_failures() {
        let output = render_status_output(
            &StatusOutput {
                corpus_root: Path::new("fixtures/corpus").to_path_buf(),
                collection: None,
                collection_root: None,
                display_root: None,
                qmd_uri_prefix: None,
                document_count: 2,
                total_lines: 11,
                latest_modified_at: Some("2026-04-10T10:30:00Z".to_owned()),
                latest_modified_display: Some("2026-04-10 10:30 UTC".to_owned()),
                registry: StatusRegistry {
                    state: "attention required".to_owned(),
                    registered_collections: 1,
                    snapshot_backed_collections: 1,
                    metadata_only_collections: 0,
                    live_scan_only_collections: 0,
                    tracked_files: 0,
                    tracked_lines: 4,
                    tracked_size_bytes: 124,
                    health: StatusRegistryHealth {
                        current_snapshots: 0,
                        stale_snapshots: 0,
                        unchecked_snapshots: 1,
                        incomplete_snapshots: 0,
                        snapshot_only_collections: 0,
                        unchanged_files: 0,
                        modified_files: 0,
                        added_files: 0,
                        deleted_files: 0,
                    },
                },
                indexing_mode: "direct-scan registry-backed collection snapshots".to_owned(),
                index: StatusIndex {
                    state: "direct scan only (no registry snapshot selected)".to_owned(),
                    storage: "ephemeral filesystem walk per command".to_owned(),
                    size_display: "not built".to_owned(),
                },
                models: StatusModels {
                    embedding: "not configured".to_owned(),
                    reranking: "not configured".to_owned(),
                    generation: "n/a (retrieval-only engine)".to_owned(),
                },
                device: StatusDevice {
                    gpu: "not probed".to_owned(),
                    devices: vec!["host default".to_owned()],
                    vram: "n/a".to_owned(),
                    cpu: "host default".to_owned(),
                    notes: "current runnable slice is a direct lexical scan with no accelerator integration"
                        .to_owned(),
                },
                implemented_commands: vec![
                    "search",
                    "get",
                    "multi-get",
                    "collection",
                    "ls",
                    "status",
                    "update",
                ],
                scaffold_commands: vec!["query", "vsearch", "embed", "cleanup"],
                registered_collections: vec![StatusCollection {
                    name: "broken-fixtures".to_owned(),
                    root: Path::new("fixtures/missing").to_path_buf(),
                    display_root: Path::new(".").to_path_buf(),
                    glob: "*.md".to_owned(),
                    qmd_uri_prefix: "qmd://broken-fixtures/".to_owned(),
                    document_count: 1,
                    total_lines: 4,
                    total_size_bytes: 124,
                    latest_modified_at: Some("2026-04-10T10:30:00Z".to_owned()),
                    latest_modified_display: Some("2026-04-10 10:30 UTC".to_owned()),
                    last_scanned_at: Some("2026-04-10T10:30:10Z".to_owned()),
                    last_scanned_display: Some("2026-04-10 10:30 UTC".to_owned()),
                    health: "snapshot live check failed (failed to read corpus path)".to_owned(),
                    index_state: "metadata snapshot unchecked".to_owned(),
                    lifecycle_state: "last updated 2026-04-10 10:30 UTC (live freshness check failed: failed to read corpus path)".to_owned(),
                    update_command: "smart-query update broken-fixtures".to_owned(),
                    metadata_source: "registry snapshot (live freshness check failed)".to_owned(),
                    freshness: None,
                    freshness_error: Some("failed to read corpus path".to_owned()),
                    files: vec![],
                }],
            },
            false,
        )
        .unwrap();

        assert!(output.contains("Registry"));
        assert!(output.contains("State:     attention required"));
        assert!(output.contains("Freshness: live check failed (failed to read corpus path)"));
        assert!(output.contains("Source:   registry snapshot (live freshness check failed)"));
    }

    #[test]
    fn collection_freshness_status_and_status_collection_handle_missing_roots() {
        let repo = tempdir().unwrap();
        let record = CollectionRecord {
            name: "broken-fixtures".to_owned(),
            root: Path::new("fixtures/missing").to_path_buf(),
            display_root: Path::new(".").to_path_buf(),
            glob: "*.md".to_owned(),
            scan: Some(smart_query_core::CollectionScanSummary {
                document_count: 1,
                total_lines: 4,
                total_size_bytes: 124,
                latest_modified_unix_seconds: Some(1_775_796_600),
                last_scanned_unix_seconds: 1_775_796_610,
                files: vec![CollectionFileSummary {
                    path: Path::new("memory-notes.md").to_path_buf(),
                    size_bytes: 124,
                    line_count: 4,
                    modified_unix_seconds: 1_775_796_600,
                    title: Some("Memory Notes".to_owned()),
                }],
            }),
        };

        let freshness = collection_freshness_status(repo.path(), &record);
        assert!(matches!(
            freshness,
            Some(CollectionFreshnessStatus::Error(ref error)) if error.contains("failed to read corpus path")
        ));

        let status_collection =
            build_status_collection(repo.path(), &record, freshness.as_ref()).unwrap();
        assert_eq!(status_collection.index_state, "metadata snapshot unchecked");
        assert!(
            status_collection
                .health
                .contains("snapshot live check failed")
        );
        assert_eq!(
            status_collection.metadata_source,
            "registry snapshot (live freshness check failed)"
        );
        assert!(status_collection.freshness.is_none());
        assert!(
            status_collection
                .freshness_error
                .as_deref()
                .unwrap_or_default()
                .contains("failed to read corpus path")
        );
    }

    #[test]
    fn build_status_registry_aggregates_collection_health_counts() {
        let registry = build_status_registry(&[
            StatusCollection {
                name: "current-fixtures".to_owned(),
                root: Path::new("fixtures/corpus").to_path_buf(),
                display_root: Path::new(".").to_path_buf(),
                glob: "*.md".to_owned(),
                qmd_uri_prefix: "qmd://current-fixtures/".to_owned(),
                document_count: 2,
                total_lines: 11,
                total_size_bytes: 322,
                latest_modified_at: None,
                latest_modified_display: None,
                last_scanned_at: None,
                last_scanned_display: None,
                health: "snapshot ready".to_owned(),
                index_state: "metadata snapshot current".to_owned(),
                lifecycle_state: "last updated 2026-04-10 10:30 UTC".to_owned(),
                update_command: "smart-query update current-fixtures".to_owned(),
                metadata_source: "registry snapshot + live freshness check".to_owned(),
                freshness: Some(StatusCollectionFreshness {
                    state: "snapshot matches live filesystem".to_owned(),
                    unchanged_files: 2,
                    modified_files: 0,
                    added_files: 0,
                    deleted_files: 0,
                }),
                freshness_error: None,
                files: vec![StatusCollectionFile {
                    path: "qmd://current-fixtures/memory-notes.md".to_owned(),
                    size_bytes: 124,
                    line_count: 4,
                    modified_at: "2026-04-10T10:29:00Z".to_owned(),
                    modified_display: "2026-04-10 10:29 UTC".to_owned(),
                    title: Some("Memory Notes".to_owned()),
                }],
            },
            StatusCollection {
                name: "stale-fixtures".to_owned(),
                root: Path::new("fixtures/corpus").to_path_buf(),
                display_root: Path::new(".").to_path_buf(),
                glob: "*.md".to_owned(),
                qmd_uri_prefix: "qmd://stale-fixtures/".to_owned(),
                document_count: 2,
                total_lines: 9,
                total_size_bytes: 280,
                latest_modified_at: None,
                latest_modified_display: None,
                last_scanned_at: None,
                last_scanned_display: None,
                health: "snapshot drift detected (1 modified, 2 added)".to_owned(),
                index_state: "metadata snapshot stale".to_owned(),
                lifecycle_state: "last updated 2026-04-10 10:30 UTC".to_owned(),
                update_command: "smart-query update stale-fixtures".to_owned(),
                metadata_source: "registry snapshot + live freshness check".to_owned(),
                freshness: Some(StatusCollectionFreshness {
                    state: "drift detected (1 modified, 2 added)".to_owned(),
                    unchanged_files: 1,
                    modified_files: 1,
                    added_files: 2,
                    deleted_files: 0,
                }),
                freshness_error: None,
                files: vec![StatusCollectionFile {
                    path: "qmd://stale-fixtures/release-checklist.md".to_owned(),
                    size_bytes: 198,
                    line_count: 5,
                    modified_at: "2026-04-10T10:28:00Z".to_owned(),
                    modified_display: "2026-04-10 10:28 UTC".to_owned(),
                    title: Some("Release Checklist".to_owned()),
                }],
            },
            StatusCollection {
                name: "needs-update".to_owned(),
                root: Path::new("fixtures/corpus").to_path_buf(),
                display_root: Path::new(".").to_path_buf(),
                glob: "*.md".to_owned(),
                qmd_uri_prefix: "qmd://needs-update/".to_owned(),
                document_count: 0,
                total_lines: 0,
                total_size_bytes: 0,
                latest_modified_at: None,
                latest_modified_display: None,
                last_scanned_at: None,
                last_scanned_display: None,
                health: "update required".to_owned(),
                index_state: "not built".to_owned(),
                lifecycle_state: "registered (never updated)".to_owned(),
                update_command: "smart-query update needs-update".to_owned(),
                metadata_source: "registry metadata only".to_owned(),
                freshness: None,
                freshness_error: None,
                files: vec![],
            },
        ]);

        assert_eq!(registry.state, "drift detected");
        assert_eq!(registry.registered_collections, 3);
        assert_eq!(registry.snapshot_backed_collections, 2);
        assert_eq!(registry.metadata_only_collections, 1);
        assert_eq!(registry.health.current_snapshots, 1);
        assert_eq!(registry.health.stale_snapshots, 1);
        assert_eq!(registry.health.unchanged_files, 3);
        assert_eq!(registry.health.modified_files, 1);
        assert_eq!(registry.health.added_files, 2);
        assert_eq!(registry.health.deleted_files, 0);
        assert_eq!(registry.tracked_files, 2);
        assert_eq!(registry.tracked_lines, 20);
        assert_eq!(registry.tracked_size_bytes, 602);
    }

    #[test]
    fn human_size_keeps_small_byte_units_unscaled() {
        assert_eq!(human_size(124), "124 B");
    }
}
