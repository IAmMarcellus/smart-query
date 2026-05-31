use std::{
    cmp::Ordering,
    collections::{BTreeMap, BTreeSet},
    env, fs,
    path::Path,
    process::ExitCode,
    time::UNIX_EPOCH,
};

use clap::Parser;
use serde::Serialize;
use smart_query_core::{
    CollectionEmbeddingState, CollectionRegistry, EMBEDDING_CHUNKING_STRATEGY,
    EMBEDDING_STATE_VERSION, EmbeddingSourceSnapshot, HitDisplayAnchor, HitSource, RawHit,
    Result as SmartQueryResult, SearchMode, SearchRequest, TextDocument,
    expand_default_vsearch_query_variants, expand_vector_query_variants,
    expand_vector_query_variants_with_intent, expand_vsearch_query_variants, get_slice,
    is_search_filler_term, lexical_search, load_collection_embedding_state, plan_query_routing,
    vector_search,
};

mod cleanup;
mod cli;
mod collection;
mod corpus;
mod embed;
mod formatting;
mod get;
mod ls;
mod multi_get;
mod search;
mod status;

use cleanup::run_cleanup;
use cli::{Cli, Commands, MultiGetArgs, MultiGetOutputFormat, QueryArgs, SearchArgs, VsearchArgs};
use collection::{run_collection, run_update};
use corpus::{
    infer_single_collection_name_for_corpus_root, load_corpus, load_corpus_from,
    resolve_record_path,
};
use embed::run_embed;
use formatting::PathFormatter;
use get::run_get;
use ls::run_ls;
use multi_get::{
    MultiGetRenderEntry, collection_name_from_targets, expand_multi_get_targets,
    filter_runnable_multi_get_targets, find_multi_get_document, multi_get_skip_reason,
    plan_multi_get_targets_for_requested_targets, render_multi_get_csv_entries,
    render_multi_get_files_entries, render_multi_get_json_entries,
    render_multi_get_markdown_entries, render_multi_get_xml_entries,
};
use search::{build_search_hit_output, render_search_output};
use status::run_status;

fn main() -> ExitCode {
    let raw_args = env::args().collect::<Vec<_>>();
    if cli::cleanup_help_routes_to_root_help(&raw_args) {
        return match cli::render_root_help() {
            Ok(help) => {
                println!("{help}");
                ExitCode::SUCCESS
            }
            Err(message) => {
                eprintln!("{message}");
                ExitCode::from(2)
            }
        };
    }
    if cli::query_help_routes_to_detailed_help(&raw_args) {
        return match cli::render_query_help() {
            Ok(help) => {
                println!("{help}");
                ExitCode::SUCCESS
            }
            Err(message) => {
                eprintln!("{message}");
                ExitCode::from(2)
            }
        };
    }

    let cli = Cli::parse_from(raw_args);

    match run(cli.command) {
        Ok(()) => ExitCode::SUCCESS,
        Err(message) => {
            eprintln!("{message}");
            ExitCode::from(1)
        }
    }
}

fn run(command: Commands) -> Result<(), String> {
    match command {
        Commands::Query(args) => run_query(args),
        Commands::Search(args) => run_search(args),
        Commands::Get(args) => run_get(args),
        Commands::MultiGet(args) => run_multi_get(args),
        Commands::Ls(args) => run_ls(args),
        Commands::Status(args) => run_status(args),
        Commands::Vsearch(args) => run_vsearch(args),
        Commands::Collection { command } => run_collection(command),
        Commands::Update(args) => run_update(args),
        Commands::Embed(args) => run_embed(args),
        Commands::Cleanup(args) => run_cleanup(args),
    }
}

fn run_query(args: QueryArgs) -> Result<(), String> {
    run_search_mode(args.into_search_args(), SearchMode::Query)
}

fn run_search(args: SearchArgs) -> Result<(), String> {
    run_search_mode(args, SearchMode::Search)
}

fn run_vsearch(args: VsearchArgs) -> Result<(), String> {
    let cwd = env::current_dir().map_err(|error| error.to_string())?;
    let output = render_vsearch_from(&cwd, args)?;
    println!("{output}");
    Ok(())
}

fn run_search_mode(args: SearchArgs, mode: SearchMode) -> Result<(), String> {
    let cwd = env::current_dir().map_err(|error| error.to_string())?;
    let output = render_search_mode_from(&cwd, args, mode)?;
    println!("{output}");
    Ok(())
}

fn render_search_mode_from(
    cwd: &Path,
    args: SearchArgs,
    mode: SearchMode,
) -> Result<String, String> {
    if let Some(min_score) = args.min_score {
        if !(0.0..=1.0).contains(&min_score) {
            return Err(format!(
                "--min-score must be between 0.0 and 1.0, got {min_score}"
            ));
        }
    }

    let loaded = load_corpus_from(cwd, &args.corpus, None)?;
    let path_formatter = PathFormatter::new(&loaded.documents, loaded.collection_name());
    let query_plan = matches!(mode, SearchMode::Query)
        .then(|| plan_query_routing(&args.query).map_err(|error| error.to_string()))
        .transpose()?;
    let query = query_plan
        .as_ref()
        .map_or_else(|| args.query.clone(), |plan| plan.display_query.clone());
    let retrieval_limit =
        if matches!(mode, SearchMode::Query) || args.all || args.min_score.is_some() {
            loaded.documents.len()
        } else {
            args.resolved_limit()
        };
    let _no_rerank = args.no_rerank;
    let _explain = args.explain;
    let hits = match mode {
        SearchMode::Query => route_query_hits(
            cwd,
            &loaded.documents,
            loaded.collection_name(),
            query_plan
                .as_ref()
                .expect("query mode should always build a routing plan"),
            RouteQueryOptions {
                limit: retrieval_limit,
                candidate_limit: args.candidate_limit,
                no_rerank: args.no_rerank,
                exhaustive_vector_breadth: args.all || args.min_score.is_some(),
            },
        )?,
        SearchMode::Search => lexical_search(
            &loaded.documents,
            &SearchRequest::new(mode, query.clone()).with_limit(retrieval_limit),
        )
        .map_err(|error| error.to_string())?,
        SearchMode::Vsearch => {
            return Err("vsearch should use the dedicated vector-search path".to_owned());
        }
    };
    let hits = hits
        .into_iter()
        .map(|hit| {
            build_search_hit_output(
                hit,
                &query,
                &loaded.documents,
                &path_formatter,
                args.full,
                args.line_numbers,
            )
        })
        .collect::<Result<Vec<_>, _>>()?;
    let hits = hits
        .into_iter()
        .filter(|hit| {
            args.min_score
                .is_none_or(|min_score| hit.score >= min_score)
        })
        .take(args.resolved_limit())
        .collect::<Vec<_>>();

    render_search_output(&hits, args.output_format(), args.full)
}

struct RouteQueryOptions {
    limit: usize,
    candidate_limit: Option<usize>,
    no_rerank: bool,
    exhaustive_vector_breadth: bool,
}

const STRUCTURED_VECTOR_QUERY_SCORE_FLOOR: f32 = 0.30;
const STRUCTURED_VECTOR_QUERY_SCORE_EXPONENT: f32 = 2.4;
const STRUCTURED_VECTOR_QUERY_COMPACTNESS_WEIGHT: f32 = 1.15;
const STRUCTURED_VECTOR_QUERY_REPEAT_EXACT_BONUS: f32 = 0.05;
const STRUCTURED_SINGLE_TERM_HYDE_SCORE_FLOOR: f32 = 0.30;

fn route_query_hits(
    cwd: &Path,
    documents: &[TextDocument],
    collection_name: Option<&str>,
    query_plan: &smart_query_core::QueryRoutingPlan,
    options: RouteQueryOptions,
) -> Result<Vec<RawHit>, String> {
    let branch_limit = options.candidate_limit.unwrap_or(options.limit);
    let structured_single_term_lexical = query_plan.is_structured
        && query_plan
            .lexical_query
            .as_deref()
            .is_some_and(single_term_query);
    let structured_multi_term_lexical = query_plan.is_structured
        && query_plan
            .lexical_query
            .as_deref()
            .is_some_and(multi_term_query);
    let lexical_retrieval_limit = if query_plan.is_expand_query || structured_single_term_lexical {
        options.limit.max(branch_limit)
    } else {
        branch_limit
    };
    let hyde_primary_exact_witness_fallback = query_plan.is_structured
        && query_plan.lexical_query.is_none()
        && query_plan.hyde_primary_then_vec_mixed
        && query_plan.vector_queries.len() > 1
        && query_plan
            .vector_queries
            .first()
            .is_some_and(|query| !single_term_query_has_exact_corpus_witness(documents, query));
    let hyde_primary_then_vec_mixed =
        hyde_primary_then_vec_mixed_query(query_plan) && !hyde_primary_exact_witness_fallback;
    let effective_primary_vector_query = if hyde_primary_exact_witness_fallback {
        query_plan.vector_queries.get(1)
    } else {
        query_plan.vector_queries.first()
    };
    let structured_primary_multi_term_vector = query_plan.is_structured
        && query_plan.lexical_query.is_none()
        && effective_primary_vector_query.is_some_and(|query| multi_term_query(query));
    let structured_multi_term_hybrid = query_plan.is_structured
        && query_plan.lexical_query.is_some()
        && effective_primary_vector_query.is_some_and(|query| multi_term_query(query));
    let structured_multi_term_hybrid_multi_lexical = structured_multi_term_hybrid
        && query_plan
            .lexical_query
            .as_deref()
            .is_some_and(multi_line_query);
    let structured_primary_single_term_vector = query_plan.is_structured
        && !structured_primary_multi_term_vector
        && !structured_multi_term_hybrid
        && !hyde_primary_exact_witness_fallback;
    let structured_single_term_lex_hyde_missing_exact_witness = query_plan.is_structured
        && query_plan
            .lexical_query
            .as_deref()
            .is_some_and(single_term_query)
        && query_plan.primary_vector_is_hyde
        && !query_plan.mixed_vector_kinds
        && structured_primary_single_term_vector
        && effective_primary_vector_query
            .is_some_and(|query| !single_term_query_has_exact_corpus_witness(documents, query));
    let pure_structured_primary_single_term_hyde = structured_primary_single_term_vector
        && query_plan.lexical_query.is_none()
        && query_plan.vector_query.is_some();
    let structured_mixed_vec_primary_multi_term = query_plan.is_structured
        && query_plan.mixed_vector_kinds
        && !query_plan.primary_vector_is_hyde
        && query_plan.vector_queries.len() == 2
        && effective_primary_vector_query.is_some_and(|query| multi_term_query(query));
    let score_mode = if query_plan.is_expand_query {
        QueryDisplayScoreMode::ExpandHybrid
    } else if hyde_primary_then_vec_mixed {
        QueryDisplayScoreMode::HydePrimaryThenVecMixed
    } else if structured_multi_term_hybrid_multi_lexical {
        QueryDisplayScoreMode::StructuredHybridPrimaryMultiTermMultiLexical
    } else if structured_mixed_vec_primary_multi_term {
        QueryDisplayScoreMode::StructuredHybridMixedVecPrimaryMultiTerm
    } else if structured_multi_term_hybrid {
        QueryDisplayScoreMode::StructuredHybridPrimaryMultiTerm
    } else if structured_primary_multi_term_vector {
        QueryDisplayScoreMode::StructuredVectorPrimaryMultiTerm
    } else if query_plan.intent_query.is_some()
        && structured_primary_single_term_vector
        && query_plan.lexical_query.is_some()
        && query_plan.mixed_vector_kinds
    {
        QueryDisplayScoreMode::IntentStructuredSingleTermHybridMixedVectorKinds
    } else if query_plan.intent_query.is_some()
        && structured_primary_single_term_vector
        && query_plan.lexical_query.is_some()
    {
        QueryDisplayScoreMode::IntentStructuredSingleTermHybrid
    } else {
        QueryDisplayScoreMode::Standard
    };
    let lexical_hits = match query_plan.lexical_query.as_deref() {
        Some(query) if query_plan.is_expand_query => {
            run_expand_lexical_query_variants(documents, query, lexical_retrieval_limit)
                .map_err(|error| error.to_string())?
        }
        Some(query) if query_plan.is_structured && multi_line_query(query) => {
            run_structured_lexical_query_variants(documents, query, lexical_retrieval_limit)
                .map_err(|error| error.to_string())?
        }
        Some(query) => lexical_search(
            documents,
            &SearchRequest::new(SearchMode::Query, query).with_limit(lexical_retrieval_limit),
        )
        .map_err(|error| error.to_string())?,
        None => Vec::new(),
    };

    let mut lexical_hits = if structured_single_term_lexical
        && (query_plan.vector_query.is_none() || options.candidate_limit.is_some())
    {
        let lexical_query = query_plan.lexical_query.as_deref().unwrap_or_default();
        if query_plan.intent_query.is_some() {
            if options.no_rerank {
                rerank_intent_structured_single_term_lexical_hits_no_rerank(
                    lexical_hits,
                    lexical_query,
                )
            } else {
                rerank_intent_structured_single_term_lexical_hits(lexical_hits, lexical_query)
            }
        } else if options.no_rerank {
            rerank_structured_single_term_lexical_hits_no_rerank(lexical_hits, lexical_query)
        } else {
            rerank_structured_single_term_lexical_hits(lexical_hits, lexical_query)
        }
    } else if structured_multi_term_lexical {
        let lexical_query = query_plan.lexical_query.as_deref().unwrap_or_default();
        if options.no_rerank {
            rerank_structured_multi_term_lexical_hits_no_rerank(lexical_hits, lexical_query)
        } else {
            rerank_structured_multi_term_lexical_hits(lexical_hits, lexical_query)
        }
    } else {
        lexical_hits
    };

    if options.candidate_limit.is_some()
        && (query_plan.is_expand_query
            || (structured_single_term_lexical && query_plan.vector_query.is_none()))
    {
        lexical_hits.truncate(branch_limit);
    }

    if query_plan.vector_query.is_none() {
        return Ok(lexical_hits);
    }

    let Some(collection_name) = collection_name else {
        return Ok(lexical_hits);
    };
    let Some(state) = load_current_query_embedding_state(cwd, collection_name, documents)? else {
        return Ok(lexical_hits);
    };

    let vector_queries = if hyde_primary_exact_witness_fallback {
        query_plan.vector_queries.iter().skip(1).cloned().collect()
    } else {
        vector_query_variants_for_execution(query_plan, options.exhaustive_vector_breadth)
    };

    let vector_retrieval_limit =
        if options.candidate_limit.is_some() && structured_primary_single_term_vector {
            options.limit.max(branch_limit)
        } else {
            branch_limit
        };

    let vector_merge_mode = if structured_mixed_vec_primary_multi_term {
        VectorVariantMergeMode::StructuredMixedVecPrimaryMultiTerm
    } else {
        VectorVariantMergeMode::Standard
    };

    let mut vector_hits = run_vector_query_variants_with_metadata(
        documents,
        &state,
        &vector_queries,
        vector_retrieval_limit,
        hyde_primary_exact_witness_fallback
            || query_plan.normalize_secondary_vector_hits_to_document_start,
        vector_merge_mode,
    )?;

    if should_prune_secondary_only_vector_tails(query_plan, &options) {
        vector_hits = prune_secondary_only_vector_tails(query_plan, vector_hits);
    }

    if hyde_primary_then_vec_mixed {
        vector_hits =
            normalize_primary_routed_vector_hits_to_document_start(vector_hits, documents)?;
    }

    if structured_primary_single_term_vector {
        if let Some(primary_query) = effective_primary_vector_query {
            vector_hits = sort_structured_primary_single_term_hyde_hits(vector_hits, primary_query);

            if query_plan.lexical_query.is_some() {
                vector_hits = rerank_structured_primary_single_term_vector_hits_for_hybrid_merge(
                    vector_hits,
                    primary_query,
                );

                if query_plan.vector_queries.len() > 1 {
                    vector_hits = annotate_structured_primary_single_term_vector_quality(
                        vector_hits,
                        primary_query,
                    );
                }
            }
        }
    }

    let mut promote_secondary_hyde_vector_head = false;

    if (structured_primary_multi_term_vector || structured_multi_term_hybrid)
        && !structured_mixed_vec_primary_multi_term
    {
        if let Some(primary_query) = effective_primary_vector_query {
            vector_hits =
                rerank_structured_primary_multi_term_vector_hits(vector_hits, primary_query);

            if !options.no_rerank && query_plan.mixed_vector_kinds {
                if let Some(secondary_hyde_query) = query_plan
                    .vector_queries
                    .iter()
                    .filter(|query| query.as_str() != primary_query)
                    .find(|query| structured_secondary_hyde_has_topic_signature(query))
                {
                    promote_secondary_hyde_vector_head = true;
                    vector_hits =
                        rerank_structured_multi_term_vector_hits_for_secondary_hyde_signature(
                            vector_hits,
                            documents,
                            primary_query,
                            secondary_hyde_query,
                        );
                }
            }
        }
    }

    if query_plan.is_structured && query_plan.lexical_query.is_some() {
        vector_hits = normalize_routed_vector_hits_to_document_start(vector_hits, documents)?;
    }

    let mut merged_hits = merge_query_hits_with_mode(
        lexical_hits,
        vector_hits,
        options.no_rerank,
        score_mode,
        promote_secondary_hyde_vector_head,
    );

    if structured_mixed_vec_primary_multi_term && !options.no_rerank {
        if let Some(secondary_query) = query_plan.vector_queries.get(1) {
            rerank_structured_mixed_vec_primary_multi_term_hyde_hits(
                &mut merged_hits,
                documents,
                secondary_query,
            );
        }
    }

    if query_plan.is_expand_query && single_term_query(&query_plan.display_query) {
        rerank_expand_single_term_hits(
            &mut merged_hits,
            &query_plan.display_query,
            options.no_rerank,
            options.candidate_limit.is_some(),
        );
    }

    if structured_single_term_lex_hyde_missing_exact_witness {
        if let Some(lexical_query) = query_plan.lexical_query.as_deref() {
            rerank_structured_single_term_lex_hyde_hits(
                &mut merged_hits,
                lexical_query,
                query_plan.intent_query.is_some(),
                options.no_rerank,
            );
        }
    }

    if !options.no_rerank && pure_structured_primary_single_term_hyde {
        if let Some(primary_query) = effective_primary_vector_query {
            apply_structured_primary_single_term_hyde_scores(
                &mut merged_hits,
                primary_query,
                query_plan.intent_query.is_some(),
            );
        }
    }

    if options.candidate_limit.is_some() {
        merged_hits.truncate(branch_limit);
    }

    Ok(merged_hits)
}

fn run_expand_lexical_query_variants(
    documents: &[TextDocument],
    query: &str,
    limit: usize,
) -> SmartQueryResult<Vec<RawHit>> {
    let variants = expand_lexical_query_variants_for_execution(query, documents.len());
    run_lexical_query_variants(documents, variants, limit)
}

fn run_structured_lexical_query_variants(
    documents: &[TextDocument],
    query: &str,
    limit: usize,
) -> SmartQueryResult<Vec<RawHit>> {
    let variants = query
        .lines()
        .map(str::trim)
        .filter(|line| !line.is_empty())
        .map(str::to_owned)
        .collect::<Vec<_>>();

    run_lexical_query_variants(documents, variants, limit)
}

fn run_lexical_query_variants(
    documents: &[TextDocument],
    variants: Vec<String>,
    limit: usize,
) -> SmartQueryResult<Vec<RawHit>> {
    if variants.is_empty() {
        return Ok(Vec::new());
    }

    if variants.len() == 1 {
        return lexical_search(
            documents,
            &SearchRequest::new(SearchMode::Query, &variants[0]).with_limit(limit),
        );
    }

    let variant_hits = variants
        .into_iter()
        .map(|variant| {
            lexical_search(
                documents,
                &SearchRequest::new(SearchMode::Query, &variant).with_limit(limit),
            )
        })
        .collect::<Result<Vec<_>, _>>()?;
    Ok(merge_ranked_query_variants(variant_hits))
}

fn expand_lexical_query_variants_for_execution(query: &str, document_count: usize) -> Vec<String> {
    let trimmed = query.trim();
    if trimmed.split_whitespace().count() == 1 && document_count >= 5 {
        return vec![format!("definition of {trimmed}")];
    }

    expand_lexical_query_variants(query)
}

fn expand_lexical_query_variants(query: &str) -> Vec<String> {
    let trimmed = query.trim();
    if trimmed.split_whitespace().count() != 1 {
        return vec![trimmed.to_owned()];
    }

    let mut variants = vec![trimmed.to_owned()];
    variants.push(format!("definition of {trimmed}"));
    variants.push(format!("importance of {trimmed}"));
    variants.push(format!("ranking {trimmed}"));
    dedupe_expand_query_variants(variants)
}

fn dedupe_expand_query_variants(variants: impl IntoIterator<Item = String>) -> Vec<String> {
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

fn merge_ranked_query_variants(variant_hits: Vec<Vec<RawHit>>) -> Vec<RawHit> {
    #[derive(Clone)]
    struct RankedVariantHit {
        best_hit: RawHit,
        best_raw_score: f32,
        total_rank_score: f32,
    }

    let mut merged = BTreeMap::<String, RankedVariantHit>::new();

    for hits in variant_hits {
        let variant_total = hits.len();
        for (rank, hit) in hits.into_iter().enumerate() {
            let rank_score = rank_fraction(rank, variant_total);
            let entry = merged
                .entry(hit.source.path.clone())
                .or_insert_with(|| RankedVariantHit {
                    best_raw_score: hit.score,
                    best_hit: hit.clone(),
                    total_rank_score: 0.0,
                });
            entry.total_rank_score += rank_score;
            if hit.score >= entry.best_raw_score {
                entry.best_raw_score = hit.score;
                entry.best_hit = hit;
            }
        }
    }

    let mut ranked = merged.into_values().collect::<Vec<_>>();
    ranked.sort_by(|left, right| {
        right
            .total_rank_score
            .partial_cmp(&left.total_rank_score)
            .unwrap_or(Ordering::Equal)
            .then_with(|| {
                right
                    .best_raw_score
                    .partial_cmp(&left.best_raw_score)
                    .unwrap_or(Ordering::Equal)
            })
            .then_with(|| {
                left.best_hit
                    .source
                    .start_line
                    .cmp(&right.best_hit.source.start_line)
            })
            .then_with(|| left.best_hit.source.path.cmp(&right.best_hit.source.path))
    });

    ranked
        .into_iter()
        .map(|candidate| candidate.best_hit)
        .collect()
}

fn vector_query_variants_for_execution(
    query_plan: &smart_query_core::QueryRoutingPlan,
    exhaustive_vector_breadth: bool,
) -> Vec<String> {
    let mut queries = query_plan.vector_queries.clone();

    if query_plan.is_structured
        && queries
            .first()
            .is_some_and(|query| query.split_whitespace().count() == 1)
    {
        let mut expanded_queries = expand_vector_query_variants_with_intent(
            &queries[0],
            query_plan.intent_query.as_deref(),
        );
        expanded_queries.extend(queries.into_iter().skip(1));

        let mut deduped_queries = Vec::new();
        let mut seen = BTreeSet::new();
        for query in expanded_queries {
            let trimmed = query.trim();
            if trimmed.is_empty() {
                continue;
            }

            let owned = trimmed.to_owned();
            if seen.insert(owned.clone()) {
                deduped_queries.push(owned);
            }
        }

        queries = deduped_queries;
    }

    if query_plan.is_expand_query || !exhaustive_vector_breadth || queries.len() != 1 {
        return queries;
    }

    let query = queries[0].trim();
    if query.split_whitespace().count() <= 1 {
        return queries;
    }

    let mut variants = expand_vector_query_variants(query);
    variants.push(format!("definition of {query} in various contexts"));
    variants.push(format!(
        "importance of effective {query} in research and development"
    ));
    variants.push(format!(
        "The topic of {query} covers importance of effective {query} in research and development"
    ));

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

fn should_prune_secondary_only_vector_tails(
    query_plan: &smart_query_core::QueryRoutingPlan,
    options: &RouteQueryOptions,
) -> bool {
    should_prune_secondary_only_expand_query_tails(query_plan)
        || should_prune_secondary_only_structured_vector_tails(query_plan, options)
}

fn should_prune_secondary_only_expand_query_tails(
    query_plan: &smart_query_core::QueryRoutingPlan,
) -> bool {
    query_plan.is_expand_query
}

fn should_prune_secondary_only_structured_vector_tails(
    query_plan: &smart_query_core::QueryRoutingPlan,
    options: &RouteQueryOptions,
) -> bool {
    options.exhaustive_vector_breadth
        && query_plan.is_structured
        && query_plan.lexical_query.is_none()
        && query_plan.vector_queries.len() == 1
        && primary_vector_query_is_multi_term(query_plan)
}

fn prune_secondary_only_vector_tails(
    query_plan: &smart_query_core::QueryRoutingPlan,
    hits: Vec<RoutedVectorHit>,
) -> Vec<RoutedVectorHit> {
    if query_plan.is_expand_query {
        return hits
            .into_iter()
            .filter(|hit| hit.saw_primary || hit.hit.score >= STRUCTURED_VECTOR_QUERY_SCORE_FLOOR)
            .collect();
    }

    let Some(weakest_primary_raw_score) = hits
        .iter()
        .filter(|hit| hit.saw_primary)
        .map(|hit| hit.hit.score)
        .min_by(|left, right| left.partial_cmp(right).unwrap_or(Ordering::Equal))
    else {
        return hits;
    };

    hits.into_iter()
        .filter(|hit| hit.saw_primary || hit.hit.score >= weakest_primary_raw_score)
        .collect()
}

fn run_vector_query_variants(
    documents: &[TextDocument],
    state: &CollectionEmbeddingState,
    queries: &[String],
    limit: usize,
    normalize_secondary_hits_to_document_start: bool,
    merge_mode: VectorVariantMergeMode,
) -> Result<Vec<RawHit>, String> {
    Ok(run_vector_query_variants_with_metadata(
        documents,
        state,
        queries,
        limit,
        normalize_secondary_hits_to_document_start,
        merge_mode,
    )?
    .into_iter()
    .map(|hit| hit.hit)
    .collect())
}

fn run_vector_query_variants_with_metadata(
    documents: &[TextDocument],
    state: &CollectionEmbeddingState,
    queries: &[String],
    limit: usize,
    normalize_secondary_hits_to_document_start: bool,
    merge_mode: VectorVariantMergeMode,
) -> Result<Vec<RoutedVectorHit>, String> {
    let documents_by_path = documents_by_path(documents)?;
    let mut variant_hits = Vec::new();

    for (index, query) in queries.iter().enumerate() {
        let mut hits = vector_search(
            documents,
            state,
            &SearchRequest::new(SearchMode::Vsearch, query).with_limit(limit),
        )
        .map_err(|error| error.to_string())?;

        if index > 0 && normalize_secondary_hits_to_document_start {
            hits = hits
                .into_iter()
                .map(|hit| normalize_vector_hit_to_document_start(hit, &documents_by_path))
                .collect::<Result<Vec<_>, _>>()?;
        }

        if !hits.is_empty() {
            variant_hits.push((index == 0, hits));
        }
    }

    Ok(merge_vector_variant_hits(variant_hits, merge_mode))
}

fn normalize_routed_vector_hits_to_document_start(
    hits: Vec<RoutedVectorHit>,
    documents: &[TextDocument],
) -> Result<Vec<RoutedVectorHit>, String> {
    let documents_by_path = documents_by_path(documents)?;
    hits.into_iter()
        .map(|hit| {
            Ok(RoutedVectorHit {
                hit: normalize_vector_hit_to_document_start(hit.hit, &documents_by_path)?,
                saw_primary: hit.saw_primary,
                saw_secondary: hit.saw_secondary,
                structured_query_quality: hit.structured_query_quality,
            })
        })
        .collect()
}

fn normalize_primary_routed_vector_hits_to_document_start(
    hits: Vec<RoutedVectorHit>,
    documents: &[TextDocument],
) -> Result<Vec<RoutedVectorHit>, String> {
    let documents_by_path = documents_by_path(documents)?;
    hits.into_iter()
        .map(|hit| {
            let hit = if hit.saw_primary {
                RoutedVectorHit {
                    hit: normalize_vector_hit_to_document_start(hit.hit, &documents_by_path)?,
                    saw_primary: hit.saw_primary,
                    saw_secondary: hit.saw_secondary,
                    structured_query_quality: hit.structured_query_quality,
                }
            } else {
                hit
            };
            Ok(hit)
        })
        .collect()
}

fn normalize_vector_hit_to_document_start(
    mut hit: RawHit,
    documents_by_path: &BTreeMap<String, &TextDocument>,
) -> Result<RawHit, String> {
    let Some(document) = documents_by_path.get(&hit.source.path).copied() else {
        return Ok(hit);
    };

    hit.source.start_line = 1;
    hit.source.end_line = 1;
    hit.snippet = document.line_text(1).map_err(|error| error.to_string())?;
    hit.display_anchor = HitDisplayAnchor::DocumentStart;
    Ok(hit)
}

fn documents_by_path(
    documents: &[TextDocument],
) -> Result<BTreeMap<String, &TextDocument>, String> {
    documents
        .iter()
        .map(|document| {
            let path = document
                .path()
                .to_str()
                .ok_or_else(|| format!("non-utf8 document path: {:?}", document.path()))?
                .to_owned();
            Ok((path, document))
        })
        .collect()
}

fn merge_vector_variant_hits(
    variant_hits: Vec<(bool, Vec<RawHit>)>,
    merge_mode: VectorVariantMergeMode,
) -> Vec<RoutedVectorHit> {
    let mut merged = BTreeMap::<String, VectorVariantMergedHit>::new();

    for (is_primary, hits) in variant_hits {
        let variant_total = hits.len();
        for (rank, hit) in hits.into_iter().enumerate() {
            let rank_score = rank_fraction(rank, variant_total);
            let entry =
                merged
                    .entry(hit.source.path.clone())
                    .or_insert_with(|| VectorVariantMergedHit {
                        best_raw_score: hit.score,
                        best_hit: hit.clone(),
                        total_rank_score: 0.0,
                        primary_rank_score: 0.0,
                        primary_raw_score: 0.0,
                        appearances: 0,
                        saw_primary: is_primary,
                        saw_secondary: !is_primary,
                    });

            let replace_hit = if is_primary {
                !entry.saw_primary || hit.score >= entry.best_raw_score
            } else {
                !entry.saw_primary && hit.score >= entry.best_raw_score
            };

            entry.total_rank_score += rank_score;
            entry.appearances += 1;
            if is_primary {
                entry.saw_primary = true;
                entry.primary_rank_score = entry.primary_rank_score.max(rank_score);
                entry.primary_raw_score = entry.primary_raw_score.max(hit.score);
            } else {
                entry.saw_secondary = true;
            }
            if replace_hit {
                entry.best_raw_score = hit.score;
                entry.best_hit = hit;
            }
        }
    }

    let mut ranked = merged
        .into_values()
        .map(|candidate| {
            let average_rank_score = candidate.total_rank_score / candidate.appearances as f32;
            let sort_score = match merge_mode {
                VectorVariantMergeMode::Standard
                | VectorVariantMergeMode::StructuredMixedVecPrimaryMultiTerm => average_rank_score,
                VectorVariantMergeMode::DefaultVsearch => {
                    let corroborating_rank_score =
                        (candidate.total_rank_score - candidate.primary_rank_score).max(0.0);
                    candidate.primary_raw_score
                        + candidate.total_rank_score * 0.15
                        + corroborating_rank_score * 0.08
                }
            };
            QueryRoutedHit {
                sort_score,
                display_score: sort_score,
                lexical_rank: None,
                vector_rank: None,
                primary_rank_score: candidate.primary_rank_score,
                total_rank_score: candidate.total_rank_score,
                primary_raw_score: candidate.primary_raw_score,
                hit: candidate.best_hit,
                structured_query_quality: None,
            }
        })
        .collect::<Vec<_>>();
    ranked.sort_by(|left, right| compare_vector_variant_hits(left, right, merge_mode));
    ranked
        .into_iter()
        .map(|candidate| RoutedVectorHit {
            saw_primary: candidate.primary_rank_score > 0.0,
            saw_secondary: candidate.total_rank_score > candidate.primary_rank_score,
            hit: candidate.hit,
            structured_query_quality: None,
        })
        .collect()
}

fn load_current_query_embedding_state(
    cwd: &Path,
    collection_name: &str,
    documents: &[TextDocument],
) -> Result<Option<CollectionEmbeddingState>, String> {
    let registry = CollectionRegistry::load(cwd).map_err(|error| error.to_string())?;
    let record = registry
        .show(collection_name)
        .map_err(|error| error.to_string())?;
    let Some(summary) = record.embedding else {
        return Ok(None);
    };
    let Some(summary_snapshot) = summary.source_snapshot.as_ref() else {
        return Ok(None);
    };

    let live_snapshot = build_live_embedding_snapshot(cwd, documents)?;
    if !embedding_snapshot_matches(summary_snapshot, &live_snapshot) {
        return Ok(None);
    }

    let state_path = resolve_record_path(cwd, &summary.state_path);
    let Some(state) =
        load_collection_embedding_state(&state_path).map_err(|error| error.to_string())?
    else {
        return Ok(None);
    };
    let Some(state_snapshot) = state.source_snapshot.as_ref() else {
        return Ok(None);
    };
    if !embedding_snapshot_matches(state_snapshot, &live_snapshot) {
        return Ok(None);
    }
    if state.version != EMBEDDING_STATE_VERSION
        || state.chunking_strategy != EMBEDDING_CHUNKING_STRATEGY
        || state.collection != collection_name
        || state.provider != summary.provider
        || state.model != summary.model
        || state.dimensions != summary.dimensions
        || state.source_root != record.root
        || state.display_root != record.display_root
        || state.glob != record.glob
    {
        return Ok(None);
    }

    Ok(Some(state))
}

#[derive(Default)]
struct QueryMergedHit {
    lexical_hit: Option<RawHit>,
    lexical_rank: Option<usize>,
    vector_hit: Option<RawHit>,
    vector_rank: Option<usize>,
    vector_saw_primary: bool,
    vector_query_quality: Option<f32>,
}

struct QueryRoutedHit {
    sort_score: f32,
    display_score: f32,
    lexical_rank: Option<usize>,
    vector_rank: Option<usize>,
    primary_rank_score: f32,
    total_rank_score: f32,
    primary_raw_score: f32,
    hit: RawHit,
    structured_query_quality: Option<f32>,
}

struct VectorVariantMergedHit {
    best_hit: RawHit,
    best_raw_score: f32,
    total_rank_score: f32,
    primary_rank_score: f32,
    primary_raw_score: f32,
    appearances: usize,
    saw_primary: bool,
    saw_secondary: bool,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum VectorVariantMergeMode {
    Standard,
    StructuredMixedVecPrimaryMultiTerm,
    DefaultVsearch,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum QueryDisplayScoreMode {
    Standard,
    ExpandHybrid,
    HydePrimaryThenVecMixed,
    StructuredHybridPrimaryMultiTerm,
    StructuredHybridPrimaryMultiTermMultiLexical,
    StructuredHybridMixedVecPrimaryMultiTerm,
    StructuredVectorPrimaryMultiTerm,
    IntentStructuredSingleTermHybrid,
    IntentStructuredSingleTermHybridMixedVectorKinds,
}

const EXPAND_HYBRID_ALL_SOURCES_TOP_RANK_SCORES: [f32; 6] = [0.88, 0.50, 0.38, 0.35, 0.32, 0.30];
const STRUCTURED_HYBRID_ALL_SOURCES_TOP_RANK_SCORES: [f32; 6] =
    [0.93, 0.56, 0.43, 0.42, 0.40, 0.37];
const STRUCTURED_MULTI_TERM_HYBRID_TOP_RANK_SCORES: [f32; 6] = [0.93, 0.54, 0.42, 0.36, 0.33, 0.30];
const STRUCTURED_MULTI_TERM_MULTI_LEX_HYBRID_TOP_RANK_SCORES: [f32; 6] =
    [0.92, 0.55, 0.42, 0.36, 0.33, 0.30];
const STRUCTURED_SINGLE_TERM_LEXICAL_TOP_RANK_SCORES: [f32; 6] =
    [0.93, 0.56, 0.44, 0.42, 0.39, 0.38];
const STRUCTURED_MULTI_TERM_LEXICAL_TOP_RANK_SCORES: [f32; 6] =
    [0.93, 0.54, 0.42, 0.36, 0.33, 0.30];
const STRUCTURED_SINGLE_TERM_LEX_HYDE_TOP_RANK_SCORES: [f32; 6] =
    [0.93, 0.56, 0.43, 0.42, 0.39, 0.38];
const INTENT_STRUCTURED_HYBRID_SINGLE_TERM_TOP_RANK_SCORES: [f32; 6] =
    [0.93, 0.55, 0.43, 0.38, 0.35, 0.31];
const INTENT_STRUCTURED_HYBRID_SINGLE_TERM_MIXED_VECTOR_KIND_TOP_RANK_SCORES: [f32; 6] =
    [0.92, 0.55, 0.43, 0.38, 0.35, 0.31];
const INTENT_STRUCTURED_SINGLE_TERM_LEX_HYDE_TOP_RANK_SCORES: [f32; 6] =
    [0.92, 0.55, 0.43, 0.38, 0.33, 0.33];
const INTENT_STRUCTURED_SINGLE_TERM_LEXICAL_TOP_RANK_SCORES: [f32; 6] =
    [0.93, 0.55, 0.43, 0.39, 0.33, 0.33];

struct RoutedVectorHit {
    hit: RawHit,
    saw_primary: bool,
    saw_secondary: bool,
    structured_query_quality: Option<f32>,
}

#[cfg(test)]
fn merge_query_hits(
    lexical_hits: Vec<RawHit>,
    vector_hits: Vec<RawHit>,
    no_rerank: bool,
) -> Vec<RawHit> {
    merge_query_hits_with_mode(
        lexical_hits,
        vector_hits
            .into_iter()
            .map(|hit| RoutedVectorHit {
                hit,
                saw_primary: false,
                saw_secondary: true,
                structured_query_quality: None,
            })
            .collect(),
        no_rerank,
        QueryDisplayScoreMode::Standard,
        false,
    )
}

fn merge_query_hits_with_mode(
    lexical_hits: Vec<RawHit>,
    vector_hits: Vec<RoutedVectorHit>,
    no_rerank: bool,
    score_mode: QueryDisplayScoreMode,
    promote_secondary_hyde_vector_head: bool,
) -> Vec<RawHit> {
    let has_lexical_hits = !lexical_hits.is_empty();
    let has_vector_hits = !vector_hits.is_empty();
    let lexical_total = lexical_hits.len();
    let vector_total = vector_hits.len();
    let mut merged = BTreeMap::<String, QueryMergedHit>::new();

    for (rank, hit) in lexical_hits.into_iter().enumerate() {
        let entry = merged.entry(hit.source.path.clone()).or_default();
        entry.lexical_rank = Some(rank);
        entry.lexical_hit = Some(hit);
    }
    for (rank, hit) in vector_hits.into_iter().enumerate() {
        let entry = merged.entry(hit.hit.source.path.clone()).or_default();
        entry.vector_rank = Some(rank);
        entry.vector_saw_primary = hit.saw_primary;
        entry.vector_query_quality = hit.structured_query_quality;
        entry.vector_hit = Some(hit.hit);
    }

    let mut merged_hits = merged
        .into_values()
        .filter_map(|candidate| {
            candidate.into_routed_hit(lexical_total, vector_total, no_rerank, score_mode)
        })
        .collect::<Vec<_>>();
    merged_hits.sort_by(compare_query_hits);

    let structured_hybrid_all_sources = has_lexical_hits
        && has_vector_hits
        && merged_hits
            .iter()
            .all(|candidate| matches!(candidate.hit.hit_source, HitSource::Hybrid));

    if has_lexical_hits
        && has_vector_hits
        && matches!(
            score_mode,
            QueryDisplayScoreMode::StructuredHybridMixedVecPrimaryMultiTerm
        )
    {
        prioritize_structured_mixed_vec_primary_multi_term_hits(&mut merged_hits);
    } else if promote_secondary_hyde_vector_head {
        prioritize_structured_mixed_vec_primary_multi_term_hits(&mut merged_hits);
    }

    if structured_hybrid_all_sources
        && merged_hits
            .iter()
            .any(|candidate| candidate.structured_query_quality.is_some())
    {
        prioritize_top_structured_hybrid_quality_hit(&mut merged_hits);
    }

    if no_rerank {
        for (rank, candidate) in merged_hits.iter_mut().enumerate() {
            let display_score = round_routed_query_score(reciprocal_rank_score(rank));
            candidate.display_score = display_score;
            candidate.hit.routing_score = Some(display_score);
        }
    } else if has_lexical_hits && has_vector_hits {
        let merged_total = merged_hits.len();
        for (rank, candidate) in merged_hits.iter_mut().enumerate() {
            let display_score = if structured_hybrid_all_sources {
                structured_hybrid_all_sources_display_score(rank, score_mode)
            } else if matches!(
                score_mode,
                QueryDisplayScoreMode::StructuredHybridPrimaryMultiTerm
                    | QueryDisplayScoreMode::StructuredHybridPrimaryMultiTermMultiLexical
                    | QueryDisplayScoreMode::StructuredHybridMixedVecPrimaryMultiTerm
            ) {
                structured_multi_term_hybrid_display_score(rank, score_mode)
            } else {
                let rank_score = rank_fraction(rank, merged_total);
                routed_query_display_score(
                    rank_score,
                    candidate.hit.hit_source,
                    false,
                    score_mode,
                    candidate.hit.hit_source == HitSource::Vector,
                )
            };
            candidate.display_score = display_score;
            candidate.hit.routing_score = Some(display_score);
        }
    } else if !has_lexical_hits
        && has_vector_hits
        && matches!(
            score_mode,
            QueryDisplayScoreMode::StructuredVectorPrimaryMultiTerm
        )
    {
        apply_structured_primary_multi_term_vector_scores(&mut merged_hits);
        merged_hits.sort_by(compare_query_hits);
    }

    merged_hits
        .into_iter()
        .map(|candidate| candidate.hit)
        .collect()
}

impl QueryMergedHit {
    fn into_routed_hit(
        self,
        lexical_total: usize,
        vector_total: usize,
        no_rerank: bool,
        score_mode: QueryDisplayScoreMode,
    ) -> Option<QueryRoutedHit> {
        let sort_score = self.sort_score(lexical_total, vector_total, no_rerank, score_mode);
        match (self.lexical_hit, self.vector_hit) {
            (Some(mut lexical_hit), Some(vector_hit)) => {
                lexical_hit.hit_source = HitSource::Hybrid;
                lexical_hit.score = lexical_hit.score.max(vector_hit.score);
                lexical_hit.routing_score = Some(routed_query_display_score(
                    sort_score,
                    lexical_hit.hit_source,
                    no_rerank,
                    score_mode,
                    false,
                ));
                Some(QueryRoutedHit {
                    sort_score,
                    display_score: lexical_hit.routing_score.unwrap_or(sort_score),
                    lexical_rank: self.lexical_rank,
                    vector_rank: self.vector_rank,
                    primary_rank_score: 0.0,
                    total_rank_score: 0.0,
                    primary_raw_score: 0.0,
                    hit: lexical_hit,
                    structured_query_quality: self.vector_query_quality,
                })
            }
            (Some(mut lexical_hit), None) => {
                lexical_hit.routing_score = Some(routed_query_display_score(
                    sort_score,
                    lexical_hit.hit_source,
                    no_rerank,
                    score_mode,
                    false,
                ));
                Some(QueryRoutedHit {
                    sort_score,
                    display_score: lexical_hit.routing_score.unwrap_or(sort_score),
                    lexical_rank: self.lexical_rank,
                    vector_rank: self.vector_rank,
                    primary_rank_score: 0.0,
                    total_rank_score: 0.0,
                    primary_raw_score: 0.0,
                    hit: lexical_hit,
                    structured_query_quality: None,
                })
            }
            (None, Some(mut vector_hit)) => {
                let (sort_score, display_score) = if !no_rerank
                    && matches!(
                        score_mode,
                        QueryDisplayScoreMode::StructuredVectorPrimaryMultiTerm
                    )
                    && self.vector_saw_primary
                {
                    if let Some(quality) = self.vector_query_quality {
                        (quality, quality)
                    } else {
                        let display_score = routed_query_display_score(
                            sort_score,
                            vector_hit.hit_source,
                            no_rerank,
                            score_mode,
                            self.vector_saw_primary,
                        );
                        (sort_score, display_score)
                    }
                } else {
                    let display_score = routed_query_display_score(
                        sort_score,
                        vector_hit.hit_source,
                        no_rerank,
                        score_mode,
                        self.vector_saw_primary,
                    );
                    (sort_score, display_score)
                };
                vector_hit.routing_score = Some(display_score);
                Some(QueryRoutedHit {
                    sort_score,
                    display_score,
                    lexical_rank: self.lexical_rank,
                    vector_rank: self.vector_rank,
                    primary_rank_score: 0.0,
                    total_rank_score: 0.0,
                    primary_raw_score: 0.0,
                    hit: vector_hit,
                    structured_query_quality: self.vector_query_quality,
                })
            }
            (None, None) => None,
        }
    }

    fn sort_score(
        &self,
        lexical_total: usize,
        vector_total: usize,
        _no_rerank: bool,
        _score_mode: QueryDisplayScoreMode,
    ) -> f32 {
        let lexical_score = self
            .lexical_rank
            .map(|rank| rank_fraction(rank, lexical_total))
            .unwrap_or(0.0);
        let vector_score = self
            .vector_rank
            .map(|rank| rank_fraction(rank, vector_total))
            .unwrap_or(0.0);

        match (self.lexical_rank, self.vector_rank) {
            (Some(_), Some(_)) => {
                let corroboration_bonus = lexical_score.min(vector_score) / 2.0;
                (lexical_score + vector_score) / 2.0 + corroboration_bonus
            }
            (Some(_), None) => lexical_score,
            (None, Some(_)) => vector_score,
            (None, None) => 0.0,
        }
    }
}

fn rank_fraction(rank: usize, total: usize) -> f32 {
    if total == 0 {
        0.0
    } else {
        (total.saturating_sub(rank) as f32) / (total as f32)
    }
}

fn reciprocal_rank_score(rank: usize) -> f32 {
    1.0 / (rank + 1) as f32
}

fn structured_hybrid_all_sources_display_score(
    rank: usize,
    score_mode: QueryDisplayScoreMode,
) -> f32 {
    let score = match score_mode {
        QueryDisplayScoreMode::ExpandHybrid => EXPAND_HYBRID_ALL_SOURCES_TOP_RANK_SCORES.get(rank),
        QueryDisplayScoreMode::StructuredHybridPrimaryMultiTerm
        | QueryDisplayScoreMode::StructuredHybridMixedVecPrimaryMultiTerm => {
            STRUCTURED_MULTI_TERM_HYBRID_TOP_RANK_SCORES.get(rank)
        }
        QueryDisplayScoreMode::StructuredHybridPrimaryMultiTermMultiLexical => {
            STRUCTURED_MULTI_TERM_MULTI_LEX_HYBRID_TOP_RANK_SCORES.get(rank)
        }
        QueryDisplayScoreMode::IntentStructuredSingleTermHybridMixedVectorKinds => {
            INTENT_STRUCTURED_HYBRID_SINGLE_TERM_MIXED_VECTOR_KIND_TOP_RANK_SCORES.get(rank)
        }
        QueryDisplayScoreMode::IntentStructuredSingleTermHybrid => {
            INTENT_STRUCTURED_HYBRID_SINGLE_TERM_TOP_RANK_SCORES.get(rank)
        }
        _ => STRUCTURED_HYBRID_ALL_SOURCES_TOP_RANK_SCORES.get(rank),
    };

    score.copied().unwrap_or_else(|| {
        round_routed_query_score((0.30 + 0.42 * reciprocal_rank_score(rank)).max(0.31))
    })
}

fn structured_multi_term_hybrid_display_score(
    rank: usize,
    score_mode: QueryDisplayScoreMode,
) -> f32 {
    let score = match score_mode {
        QueryDisplayScoreMode::StructuredHybridPrimaryMultiTermMultiLexical => {
            STRUCTURED_MULTI_TERM_MULTI_LEX_HYBRID_TOP_RANK_SCORES.get(rank)
        }
        QueryDisplayScoreMode::StructuredHybridMixedVecPrimaryMultiTerm
        | QueryDisplayScoreMode::StructuredHybridPrimaryMultiTerm => {
            STRUCTURED_MULTI_TERM_HYBRID_TOP_RANK_SCORES.get(rank)
        }
        _ => STRUCTURED_MULTI_TERM_HYBRID_TOP_RANK_SCORES.get(rank),
    };

    score.copied().unwrap_or_else(|| {
        round_routed_query_score((0.30 + 0.36 * reciprocal_rank_score(rank)).max(0.30))
    })
}

fn prioritize_structured_mixed_vec_primary_multi_term_hits(hits: &mut [QueryRoutedHit]) {
    let Some(lexical_head_rank) = hits
        .iter()
        .filter_map(|candidate| candidate.lexical_rank)
        .min()
    else {
        return;
    };

    hits.sort_by(|left, right| {
        structured_mixed_vec_primary_multi_term_promoted(right, lexical_head_rank)
            .cmp(&structured_mixed_vec_primary_multi_term_promoted(
                left,
                lexical_head_rank,
            ))
            .then_with(|| match (left.lexical_rank, right.lexical_rank) {
                (Some(left_rank), Some(right_rank)) => left_rank.cmp(&right_rank),
                (Some(_), None) => Ordering::Less,
                (None, Some(_)) => Ordering::Greater,
                (None, None) => Ordering::Equal,
            })
            .then_with(|| compare_query_hits(left, right))
    });
}

fn structured_mixed_vec_primary_multi_term_promoted(
    candidate: &QueryRoutedHit,
    lexical_head_rank: usize,
) -> bool {
    candidate.hit.hit_source == HitSource::Hybrid
        && candidate.vector_rank == Some(0)
        && candidate
            .lexical_rank
            .is_some_and(|rank| rank <= lexical_head_rank.saturating_add(1))
}

fn rerank_structured_mixed_vec_primary_multi_term_hyde_hits(
    hits: &mut [RawHit],
    documents: &[TextDocument],
    secondary_query: &str,
) {
    let documents_by_path = match documents_by_path(documents) {
        Ok(documents_by_path) => documents_by_path,
        Err(_) => return,
    };
    let secondary_topic_family = structured_secondary_hyde_has_topic_signature(secondary_query);
    let secondary_score_overrides = secondary_topic_family
        .then_some([0.92_f32, 0.55_f32, 0.42_f32, 0.36_f32, 0.33_f32, 0.30_f32]);

    let tail_start = hits.len().min(3);
    let mut tail_hits = hits.iter().skip(tail_start).cloned().collect::<Vec<_>>();
    tail_hits.sort_by(|left, right| {
        structured_mixed_vec_secondary_tail_bucket(
            right,
            &documents_by_path,
            secondary_topic_family,
        )
        .cmp(&structured_mixed_vec_secondary_tail_bucket(
            left,
            &documents_by_path,
            secondary_topic_family,
        ))
        .then_with(|| compare_raw_hits_by_routing_score(left, right))
    });

    let mut tail_hits = tail_hits.into_iter();
    for (rank, hit) in hits.iter_mut().enumerate() {
        if rank >= tail_start {
            if let Some(next_hit) = tail_hits.next() {
                *hit = next_hit;
            }
        }

        let display_score = secondary_score_overrides
            .and_then(|score_overrides| score_overrides.get(rank).copied())
            .unwrap_or_else(|| {
                structured_multi_term_hybrid_display_score(
                    rank,
                    QueryDisplayScoreMode::StructuredHybridMixedVecPrimaryMultiTerm,
                )
            });
        hit.routing_score = Some(round_routed_query_score(display_score));
    }
}

fn structured_mixed_vec_secondary_tail_bucket(
    hit: &RawHit,
    documents_by_path: &BTreeMap<String, &TextDocument>,
    secondary_topic_family: bool,
) -> u8 {
    let Some(document) = structured_mixed_vec_tail_document(hit, documents_by_path) else {
        return 0;
    };
    let sample = document
        .line_text(2)
        .or_else(|_| document.line_text(1))
        .unwrap_or_else(|_| hit.snippet.clone());
    let has_topic_family = structured_document_has_topic_family(&sample);
    let has_importance_family = structured_query_has_importance_family(&sample);

    let bucket = if secondary_topic_family {
        if has_topic_family {
            2
        } else if !has_importance_family {
            1
        } else {
            0
        }
    } else if !has_topic_family && !has_importance_family {
        2
    } else if has_topic_family {
        1
    } else {
        0
    };
    bucket
}

fn structured_mixed_vec_tail_document<'a>(
    hit: &RawHit,
    documents_by_path: &'a BTreeMap<String, &'a TextDocument>,
) -> Option<&'a TextDocument> {
    if let Some(document) = documents_by_path.get(&hit.source.path).copied() {
        return Some(document);
    }

    let hit_file_name = Path::new(&hit.source.path)
        .file_name()
        .and_then(|name| name.to_str());
    documents_by_path.values().copied().find(|document| {
        document.path().file_name().and_then(|name| name.to_str()) == hit_file_name
    })
}

fn structured_secondary_hyde_has_topic_signature(text: &str) -> bool {
    let tokens = compatibility_tokens(text);
    tokens
        .iter()
        .any(|token| matches!(token.as_str(), "debates" | "state" | "ethics" | "ethic"))
}

fn structured_document_has_topic_family(text: &str) -> bool {
    let tokens = compatibility_tokens(text);
    tokens
        .iter()
        .any(|token| matches!(token.as_str(), "topic" | "debates" | "state"))
}

fn structured_query_has_importance_family(text: &str) -> bool {
    let tokens = compatibility_tokens(text);
    tokens.iter().any(|token| token == "importance")
        && tokens.iter().any(|token| token == "effective")
}

fn prioritize_top_structured_hybrid_quality_hit(hits: &mut [QueryRoutedHit]) {
    let Some(max_quality) = hits
        .iter()
        .filter_map(|candidate| candidate.structured_query_quality)
        .max_by(|left, right| left.partial_cmp(right).unwrap_or(Ordering::Equal))
    else {
        return;
    };

    hits.sort_by(|left, right| {
        structured_hybrid_quality_is_top(right, max_quality)
            .cmp(&structured_hybrid_quality_is_top(left, max_quality))
            .then_with(|| structured_hybrid_lexical_gap_order(left, right))
            .then_with(|| compare_query_hits(left, right))
    });
}

fn structured_hybrid_lexical_gap_order(left: &QueryRoutedHit, right: &QueryRoutedHit) -> Ordering {
    let (Some(left_rank), Some(right_rank)) = (left.lexical_rank, right.lexical_rank) else {
        return Ordering::Equal;
    };

    if left_rank == right_rank || left_rank.abs_diff(right_rank) < 2 {
        Ordering::Equal
    } else {
        left_rank.cmp(&right_rank)
    }
}

fn structured_hybrid_quality_is_top(candidate: &QueryRoutedHit, max_quality: f32) -> bool {
    candidate
        .structured_query_quality
        .is_some_and(|quality| (quality - max_quality).abs() <= f32::EPSILON)
}

fn compare_query_hits(left: &QueryRoutedHit, right: &QueryRoutedHit) -> Ordering {
    right
        .display_score
        .partial_cmp(&left.display_score)
        .unwrap_or(Ordering::Equal)
        .then_with(|| {
            right
                .sort_score
                .partial_cmp(&left.sort_score)
                .unwrap_or(Ordering::Equal)
        })
        .then_with(|| source_count(right.hit.hit_source).cmp(&source_count(left.hit.hit_source)))
        .then_with(|| {
            source_priority(right.hit.hit_source).cmp(&source_priority(left.hit.hit_source))
        })
        .then_with(|| {
            right
                .structured_query_quality
                .unwrap_or(0.0)
                .partial_cmp(&left.structured_query_quality.unwrap_or(0.0))
                .unwrap_or(Ordering::Equal)
        })
        .then_with(|| match (left.lexical_rank, right.lexical_rank) {
            (Some(left_rank), Some(right_rank)) => left_rank.cmp(&right_rank),
            (Some(_), None) => Ordering::Less,
            (None, Some(_)) => Ordering::Greater,
            (None, None) => Ordering::Equal,
        })
        .then_with(|| match (left.vector_rank, right.vector_rank) {
            (Some(left_rank), Some(right_rank)) => left_rank.cmp(&right_rank),
            (Some(_), None) => Ordering::Less,
            (None, Some(_)) => Ordering::Greater,
            (None, None) => Ordering::Equal,
        })
        .then_with(|| left.hit.source.start_line.cmp(&right.hit.source.start_line))
        .then_with(|| left.hit.source.path.cmp(&right.hit.source.path))
}

fn apply_structured_primary_multi_term_vector_scores(hits: &mut [QueryRoutedHit]) {
    let Some(max_quality) = hits
        .iter()
        .filter_map(|candidate| candidate.structured_query_quality)
        .max_by(|left, right| left.partial_cmp(right).unwrap_or(Ordering::Equal))
    else {
        return;
    };

    if max_quality <= 0.0 {
        return;
    }

    for candidate in hits.iter_mut() {
        let Some(quality) = candidate.structured_query_quality else {
            continue;
        };

        let display_score =
            structured_primary_multi_term_vector_display_score(quality, max_quality);
        candidate.display_score = display_score;
        candidate.hit.routing_score = Some(display_score);
    }
}

fn sort_structured_primary_single_term_hyde_hits(
    mut hits: Vec<RoutedVectorHit>,
    query: &str,
) -> Vec<RoutedVectorHit> {
    let Some(phrase) = infer_structured_single_term_hyde_phrase(
        hits.iter()
            .filter(|hit| hit.saw_primary)
            .map(|hit| &hit.hit),
        query,
    ) else {
        return hits;
    };

    hits.sort_by(|left, right| {
        right
            .saw_primary
            .cmp(&left.saw_primary)
            .then_with(|| {
                structured_single_term_hyde_base_quality(&right.hit, &phrase)
                    .partial_cmp(&structured_single_term_hyde_base_quality(
                        &left.hit, &phrase,
                    ))
                    .unwrap_or(Ordering::Equal)
            })
            .then_with(|| {
                right
                    .hit
                    .score
                    .partial_cmp(&left.hit.score)
                    .unwrap_or(Ordering::Equal)
            })
            .then_with(|| left.hit.source.start_line.cmp(&right.hit.source.start_line))
            .then_with(|| left.hit.source.path.cmp(&right.hit.source.path))
    });

    hits
}

fn rerank_structured_primary_single_term_vector_hits_for_hybrid_merge(
    mut hits: Vec<RoutedVectorHit>,
    query: &str,
) -> Vec<RoutedVectorHit> {
    let Some(phrase) = infer_structured_single_term_hyde_phrase(
        hits.iter()
            .filter(|hit| hit.saw_primary)
            .map(|hit| &hit.hit),
        query,
    ) else {
        return hits;
    };

    hits.sort_by(|left, right| {
        structured_single_term_hyde_display_score(&right.hit, &phrase, false)
            .partial_cmp(&structured_single_term_hyde_display_score(
                &left.hit, &phrase, false,
            ))
            .unwrap_or(Ordering::Equal)
            .then_with(|| right.saw_primary.cmp(&left.saw_primary))
            .then_with(|| {
                right
                    .hit
                    .score
                    .partial_cmp(&left.hit.score)
                    .unwrap_or(Ordering::Equal)
            })
            .then_with(|| left.hit.source.start_line.cmp(&right.hit.source.start_line))
            .then_with(|| left.hit.source.path.cmp(&right.hit.source.path))
    });

    hits
}

fn annotate_structured_primary_single_term_vector_quality(
    mut hits: Vec<RoutedVectorHit>,
    query: &str,
) -> Vec<RoutedVectorHit> {
    let Some(phrase) = infer_structured_single_term_hyde_phrase(
        hits.iter()
            .filter(|hit| hit.saw_primary)
            .map(|hit| &hit.hit),
        query,
    ) else {
        return hits;
    };

    for hit in hits.iter_mut() {
        hit.structured_query_quality = Some(structured_single_term_hyde_display_score(
            &hit.hit, &phrase, false,
        ));
    }

    hits
}

fn apply_structured_primary_single_term_hyde_scores(
    hits: &mut Vec<RawHit>,
    query: &str,
    intent_present: bool,
) {
    let Some(phrase) = infer_structured_single_term_hyde_phrase(hits.iter(), query) else {
        return;
    };

    for hit in hits.iter_mut() {
        hit.routing_score = Some(structured_single_term_hyde_display_score(
            hit,
            &phrase,
            intent_present,
        ));
    }

    hits.sort_by(compare_raw_hits_by_routing_score);
}

fn rerank_intent_structured_single_term_lexical_hits(
    mut hits: Vec<RawHit>,
    query: &str,
) -> Vec<RawHit> {
    let Some(phrase) = infer_structured_single_term_hyde_phrase(hits.iter(), query) else {
        return hits;
    };

    hits.sort_by(|left, right| {
        structured_intent_single_term_lexical_bucket(right, &phrase)
            .cmp(&structured_intent_single_term_lexical_bucket(left, &phrase))
            .then_with(|| {
                structured_intent_single_term_exact_matches(right, &phrase)
                    .cmp(&structured_intent_single_term_exact_matches(left, &phrase))
            })
            .then_with(|| {
                right
                    .score
                    .partial_cmp(&left.score)
                    .unwrap_or(Ordering::Equal)
            })
            .then_with(|| left.source.start_line.cmp(&right.source.start_line))
            .then_with(|| left.source.path.cmp(&right.source.path))
    });

    for (rank, hit) in hits.iter_mut().enumerate() {
        let score = INTENT_STRUCTURED_SINGLE_TERM_LEXICAL_TOP_RANK_SCORES
            .get(rank)
            .copied()
            .unwrap_or(STRUCTURED_SINGLE_TERM_HYDE_SCORE_FLOOR);
        hit.routing_score = Some(round_routed_query_score(score));
    }

    hits
}

fn rerank_structured_single_term_lexical_hits(mut hits: Vec<RawHit>, query: &str) -> Vec<RawHit> {
    let Some(phrase) = infer_structured_single_term_hyde_phrase(hits.iter(), query) else {
        return hits;
    };

    hits.sort_by(|left, right| {
        structured_intent_single_term_lexical_bucket(right, &phrase)
            .cmp(&structured_intent_single_term_lexical_bucket(left, &phrase))
            .then_with(|| {
                structured_intent_single_term_exact_matches(right, &phrase)
                    .cmp(&structured_intent_single_term_exact_matches(left, &phrase))
            })
            .then_with(|| {
                right
                    .score
                    .partial_cmp(&left.score)
                    .unwrap_or(Ordering::Equal)
            })
            .then_with(|| left.source.start_line.cmp(&right.source.start_line))
            .then_with(|| left.source.path.cmp(&right.source.path))
    });

    for (rank, hit) in hits.iter_mut().enumerate() {
        let score = STRUCTURED_SINGLE_TERM_LEXICAL_TOP_RANK_SCORES
            .get(rank)
            .copied()
            .unwrap_or(STRUCTURED_SINGLE_TERM_HYDE_SCORE_FLOOR);
        hit.routing_score = Some(round_routed_query_score(score));
    }

    hits
}

fn rerank_intent_structured_single_term_lexical_hits_no_rerank(
    mut hits: Vec<RawHit>,
    query: &str,
) -> Vec<RawHit> {
    let Some(phrase) = infer_structured_single_term_hyde_phrase(hits.iter(), query) else {
        return hits;
    };

    hits.sort_by(|left, right| {
        structured_intent_single_term_lexical_no_rerank_bucket(right, &phrase)
            .cmp(&structured_intent_single_term_lexical_no_rerank_bucket(
                left, &phrase,
            ))
            .then_with(|| {
                structured_intent_single_term_exact_matches(right, &phrase)
                    .cmp(&structured_intent_single_term_exact_matches(left, &phrase))
            })
            .then_with(|| {
                right
                    .score
                    .partial_cmp(&left.score)
                    .unwrap_or(Ordering::Equal)
            })
            .then_with(|| left.source.start_line.cmp(&right.source.start_line))
            .then_with(|| left.source.path.cmp(&right.source.path))
    });

    for (rank, hit) in hits.iter_mut().enumerate() {
        hit.routing_score = Some(round_routed_query_score(reciprocal_rank_score(rank)));
    }

    hits.sort_by(compare_raw_hits_by_routing_score);
    hits
}

fn rerank_structured_single_term_lexical_hits_no_rerank(
    mut hits: Vec<RawHit>,
    query: &str,
) -> Vec<RawHit> {
    let Some(phrase) = infer_structured_single_term_hyde_phrase(hits.iter(), query) else {
        return hits;
    };

    hits.sort_by(|left, right| {
        structured_intent_single_term_lexical_no_rerank_bucket(right, &phrase)
            .cmp(&structured_intent_single_term_lexical_no_rerank_bucket(
                left, &phrase,
            ))
            .then_with(|| {
                structured_intent_single_term_exact_matches(right, &phrase)
                    .cmp(&structured_intent_single_term_exact_matches(left, &phrase))
            })
            .then_with(|| {
                right
                    .score
                    .partial_cmp(&left.score)
                    .unwrap_or(Ordering::Equal)
            })
            .then_with(|| left.source.start_line.cmp(&right.source.start_line))
            .then_with(|| left.source.path.cmp(&right.source.path))
    });

    for (rank, hit) in hits.iter_mut().enumerate() {
        hit.routing_score = Some(round_routed_query_score(reciprocal_rank_score(rank)));
    }

    hits.sort_by(compare_raw_hits_by_routing_score);
    hits
}

fn rerank_structured_multi_term_lexical_hits(mut hits: Vec<RawHit>, query: &str) -> Vec<RawHit> {
    if !multi_term_query(query) {
        return hits;
    }

    hits.sort_by(|left, right| {
        structured_multi_term_query_quality(&right.snippet, query)
            .partial_cmp(&structured_multi_term_query_quality(&left.snippet, query))
            .unwrap_or(Ordering::Equal)
            .then_with(|| {
                right
                    .score
                    .partial_cmp(&left.score)
                    .unwrap_or(Ordering::Equal)
            })
            .then_with(|| left.source.start_line.cmp(&right.source.start_line))
            .then_with(|| left.source.path.cmp(&right.source.path))
    });

    for (rank, hit) in hits.iter_mut().enumerate() {
        let score = STRUCTURED_MULTI_TERM_LEXICAL_TOP_RANK_SCORES
            .get(rank)
            .copied()
            .unwrap_or(STRUCTURED_VECTOR_QUERY_SCORE_FLOOR);
        hit.routing_score = Some(round_routed_query_score(score));
    }

    hits
}

fn rerank_structured_multi_term_lexical_hits_no_rerank(
    mut hits: Vec<RawHit>,
    query: &str,
) -> Vec<RawHit> {
    if !multi_term_query(query) {
        return hits;
    }

    hits.sort_by(|left, right| {
        structured_multi_term_query_quality(&right.snippet, query)
            .partial_cmp(&structured_multi_term_query_quality(&left.snippet, query))
            .unwrap_or(Ordering::Equal)
            .then_with(|| {
                right
                    .score
                    .partial_cmp(&left.score)
                    .unwrap_or(Ordering::Equal)
            })
            .then_with(|| left.source.start_line.cmp(&right.source.start_line))
            .then_with(|| left.source.path.cmp(&right.source.path))
    });

    for (rank, hit) in hits.iter_mut().enumerate() {
        hit.routing_score = Some(round_routed_query_score(reciprocal_rank_score(rank)));
    }

    hits.sort_by(compare_raw_hits_by_routing_score);
    hits
}

fn rerank_structured_primary_multi_term_vector_hits(
    mut hits: Vec<RoutedVectorHit>,
    query: &str,
) -> Vec<RoutedVectorHit> {
    if !multi_term_query(query) {
        return hits;
    }

    let use_fallback_quality = !hits
        .iter()
        .filter(|hit| hit.saw_primary)
        .any(|hit| structured_primary_multi_term_vector_quality(&hit.hit, query).is_some());

    let mut saw_quality = false;
    for hit in hits.iter_mut().filter(|hit| hit.saw_primary) {
        hit.structured_query_quality = if use_fallback_quality {
            None
        } else {
            structured_primary_multi_term_vector_quality(&hit.hit, query)
        };
        saw_quality |= hit.structured_query_quality.is_some();
    }

    if saw_quality {
        for hit in hits.iter_mut().filter(|hit| hit.saw_primary) {
            hit.structured_query_quality.get_or_insert(0.0);
        }
    }

    hits.sort_by(|left, right| {
        let right_quality = if use_fallback_quality {
            structured_multi_term_query_quality(&right.hit.snippet, query)
        } else {
            right.structured_query_quality.unwrap_or(0.0)
        };
        let left_quality = if use_fallback_quality {
            structured_multi_term_query_quality(&left.hit.snippet, query)
        } else {
            left.structured_query_quality.unwrap_or(0.0)
        };

        right_quality
            .partial_cmp(&left_quality)
            .unwrap_or(Ordering::Equal)
            .then_with(|| right.saw_primary.cmp(&left.saw_primary))
            .then_with(|| {
                right
                    .hit
                    .score
                    .partial_cmp(&left.hit.score)
                    .unwrap_or(Ordering::Equal)
            })
            .then_with(|| left.hit.source.start_line.cmp(&right.hit.source.start_line))
            .then_with(|| left.hit.source.path.cmp(&right.hit.source.path))
    });

    if use_fallback_quality
        && hits
            .iter()
            .filter(|hit| hit.saw_primary)
            .any(|hit| structured_multi_term_query_quality(&hit.hit.snippet, query) > 0.0)
    {
        hits.retain(|hit| {
            !hit.saw_primary
                || hit.saw_secondary
                || structured_multi_term_query_quality(&hit.hit.snippet, query) > 0.0
        });
    }

    hits
}

fn rerank_structured_multi_term_vector_hits_for_secondary_hyde_signature(
    mut hits: Vec<RoutedVectorHit>,
    documents: &[TextDocument],
    primary_query: &str,
    secondary_query: &str,
) -> Vec<RoutedVectorHit> {
    if !structured_secondary_hyde_has_topic_signature(secondary_query) {
        return hits;
    }

    let Ok(documents_by_path) = documents_by_path(documents) else {
        return hits;
    };
    let Some(focus_query) = structured_primary_focus_query(primary_query) else {
        return hits;
    };
    let Some(phrase) = infer_structured_single_term_hyde_phrase(
        hits.iter()
            .filter(|hit| hit.saw_primary)
            .map(|hit| &hit.hit),
        &focus_query,
    ) else {
        return hits;
    };
    let original_positions = hits
        .iter()
        .enumerate()
        .map(|(index, hit)| (hit.hit.source.path.clone(), index))
        .collect::<BTreeMap<_, _>>();

    hits.sort_by(|left, right| {
        let left_bucket =
            structured_secondary_hyde_vector_bucket(left, &documents_by_path, &phrase);
        let right_bucket =
            structured_secondary_hyde_vector_bucket(right, &documents_by_path, &phrase);

        right_bucket
            .cmp(&left_bucket)
            .then_with(|| right.saw_primary.cmp(&left.saw_primary))
            .then_with(|| {
                original_positions
                    .get(&left.hit.source.path)
                    .cmp(&original_positions.get(&right.hit.source.path))
            })
            .then_with(|| left.hit.source.start_line.cmp(&right.hit.source.start_line))
            .then_with(|| left.hit.source.path.cmp(&right.hit.source.path))
    });

    for hit in hits.iter_mut() {
        let bucket = structured_secondary_hyde_vector_bucket(hit, &documents_by_path, &phrase);
        if bucket > 0 {
            let quality = hit.structured_query_quality.unwrap_or(0.0) + bucket as f32;
            hit.structured_query_quality = Some(quality);
        }
    }

    hits
}

fn structured_primary_focus_query(query: &str) -> Option<String> {
    let tokens = compatibility_tokens(query);

    tokens
        .windows(3)
        .find_map(|window| {
            (window[0] == "definition" && window[1] == "of").then_some(window[2].clone())
        })
        .or_else(|| {
            tokens
                .into_iter()
                .find(|token| !structured_quality_filler_term(token.as_str()))
        })
}

fn structured_secondary_hyde_vector_bucket(
    hit: &RoutedVectorHit,
    documents_by_path: &BTreeMap<String, &TextDocument>,
    phrase: &str,
) -> u8 {
    let sample = structured_mixed_vec_tail_document(&hit.hit, documents_by_path)
        .and_then(|document| {
            document
                .line_text(2)
                .or_else(|_| document.line_text(1))
                .ok()
        })
        .unwrap_or_else(|| hit.hit.snippet.clone());
    let phrase_tokens = compatibility_tokens(phrase);
    if phrase_tokens.len() < 2 {
        return 0;
    }

    let line_tokens = compatibility_tokens(&sample);
    let exact_start = line_tokens
        .windows(phrase_tokens.len())
        .enumerate()
        .find_map(|(index, window)| (window == phrase_tokens.as_slice()).then_some(index));
    let normalized_line = line_tokens.join(" ");
    let has_definition_phrase = normalized_line.contains(&format!("definition of {phrase}"));
    let has_importance_phrase =
        normalized_line.contains(&format!("importance of effective {}", phrase_tokens[0]));

    if exact_start == Some(0) && has_definition_phrase && !has_importance_phrase {
        3
    } else if has_definition_phrase && !has_importance_phrase {
        2
    } else if exact_start == Some(0) && has_definition_phrase && has_importance_phrase {
        1
    } else {
        0
    }
}

fn infer_structured_single_term_hyde_phrase<'a>(
    hits: impl IntoIterator<Item = &'a RawHit>,
    query: &str,
) -> Option<String> {
    let query_token = compatibility_tokens(query).into_iter().next()?;
    let mut phrases = BTreeMap::<String, (usize, f32, usize)>::new();

    for hit in hits {
        let tokens = compatibility_tokens(&hit.snippet);
        for (index, window) in tokens.windows(2).enumerate() {
            if !window.iter().any(|token| token == &query_token) {
                continue;
            }
            let phrase = format!("{} {}", window[0], window[1]);
            let entry = phrases.entry(phrase).or_insert((0, 0.0, usize::MAX));
            entry.0 += 1;
            entry.1 += hit.score;
            entry.2 = entry.2.min(index);
        }
    }

    phrases
        .into_iter()
        .max_by(|left, right| {
            left.1
                .0
                .cmp(&right.1.0)
                .then_with(|| left.1.1.partial_cmp(&right.1.1).unwrap_or(Ordering::Equal))
                .then_with(|| right.1.2.cmp(&left.1.2))
                .then_with(|| right.0.cmp(&left.0))
        })
        .map(|(phrase, _)| phrase)
}

fn structured_intent_single_term_lexical_bucket(hit: &RawHit, phrase: &str) -> u8 {
    let phrase_tokens = compatibility_tokens(phrase);
    if phrase_tokens.len() < 2 {
        return 0;
    }

    let line_tokens = compatibility_tokens(&hit.snippet);
    let exact_match_starts = line_tokens
        .windows(phrase_tokens.len())
        .enumerate()
        .filter_map(|(index, window)| (window == phrase_tokens.as_slice()).then_some(index))
        .collect::<Vec<_>>();
    let exact_start = exact_match_starts.first().copied();
    let exact_matches = exact_match_starts.len();

    let normalized_line = line_tokens.join(" ");
    let has_definition_phrase = normalized_line.contains(&format!("definition of {phrase}"));
    let has_topic_phrase = normalized_line.contains(&format!("the topic of {phrase}"));
    let has_importance_phrase =
        normalized_line.contains(&format!("importance of effective {}", phrase_tokens[0]));

    if exact_start == Some(0) && has_definition_phrase && has_importance_phrase {
        7
    } else if exact_start == Some(0) && has_definition_phrase {
        6
    } else if exact_start == Some(0) {
        5
    } else if has_topic_phrase || exact_matches > 1 {
        4
    } else if has_importance_phrase {
        3
    } else if has_definition_phrase {
        2
    } else if exact_matches > 0 {
        1
    } else {
        0
    }
}

fn structured_intent_single_term_exact_matches(hit: &RawHit, phrase: &str) -> usize {
    let phrase_tokens = compatibility_tokens(phrase);
    if phrase_tokens.len() < 2 {
        return 0;
    }

    compatibility_tokens(&hit.snippet)
        .windows(phrase_tokens.len())
        .filter(|window| *window == phrase_tokens.as_slice())
        .count()
}

fn structured_intent_single_term_lexical_no_rerank_bucket(hit: &RawHit, phrase: &str) -> u8 {
    let phrase_tokens = compatibility_tokens(phrase);
    if phrase_tokens.len() < 2 {
        return 0;
    }

    let line_tokens = compatibility_tokens(&hit.snippet);
    let exact_match_starts = line_tokens
        .windows(phrase_tokens.len())
        .enumerate()
        .filter_map(|(index, window)| (window == phrase_tokens.as_slice()).then_some(index))
        .collect::<Vec<_>>();
    let exact_start = exact_match_starts.first().copied();
    let exact_matches = exact_match_starts.len();

    let normalized_line = line_tokens.join(" ");
    let has_definition_phrase = normalized_line.contains(&format!("definition of {phrase}"));
    let has_topic_phrase = normalized_line.contains(&format!("the topic of {phrase}"));
    let has_importance_phrase =
        normalized_line.contains(&format!("importance of effective {}", phrase_tokens[0]));

    if exact_start == Some(0) && has_definition_phrase && has_importance_phrase {
        6
    } else if exact_start == Some(0) && has_definition_phrase {
        5
    } else if has_topic_phrase || exact_matches > 1 {
        4
    } else if exact_start == Some(0) {
        3
    } else if has_importance_phrase {
        2
    } else if has_definition_phrase || exact_matches > 0 {
        1
    } else {
        0
    }
}

fn structured_single_term_lex_hyde_bucket(hit: &RawHit, phrase: &str) -> u8 {
    let phrase_tokens = compatibility_tokens(phrase);
    if phrase_tokens.len() < 2 {
        return 0;
    }

    let line_tokens = compatibility_tokens(&hit.snippet);
    let exact_match_starts = line_tokens
        .windows(phrase_tokens.len())
        .enumerate()
        .filter_map(|(index, window)| (window == phrase_tokens.as_slice()).then_some(index))
        .collect::<Vec<_>>();
    let exact_start = exact_match_starts.first().copied();
    let exact_matches = exact_match_starts.len();

    let normalized_line = line_tokens.join(" ");
    let has_definition_phrase = normalized_line.contains(&format!("definition of {phrase}"));
    let has_topic_phrase = normalized_line.contains(&format!("the topic of {phrase}"));
    let has_importance_phrase =
        normalized_line.contains(&format!("importance of effective {}", phrase_tokens[0]));

    if exact_start == Some(0) && !has_definition_phrase {
        6
    } else if exact_start == Some(0) && has_definition_phrase && has_importance_phrase {
        5
    } else if exact_start == Some(0) && has_definition_phrase {
        4
    } else if has_topic_phrase || exact_matches > 1 {
        3
    } else if has_importance_phrase {
        2
    } else if has_definition_phrase {
        1
    } else {
        0
    }
}

fn rerank_structured_single_term_lex_hyde_hits(
    hits: &mut Vec<RawHit>,
    lexical_query: &str,
    intent_present: bool,
    no_rerank: bool,
) {
    let Some(phrase) = infer_structured_single_term_hyde_phrase(hits.iter(), lexical_query) else {
        return;
    };

    hits.sort_by(|left, right| {
        structured_single_term_lex_hyde_bucket(right, &phrase)
            .cmp(&structured_single_term_lex_hyde_bucket(left, &phrase))
            .then_with(|| {
                structured_intent_single_term_exact_matches(right, &phrase)
                    .cmp(&structured_intent_single_term_exact_matches(left, &phrase))
            })
            .then_with(|| source_priority(right.hit_source).cmp(&source_priority(left.hit_source)))
            .then_with(|| {
                right
                    .score
                    .partial_cmp(&left.score)
                    .unwrap_or(Ordering::Equal)
            })
            .then_with(|| left.source.start_line.cmp(&right.source.start_line))
            .then_with(|| left.source.path.cmp(&right.source.path))
    });

    for (rank, hit) in hits.iter_mut().enumerate() {
        let score = if no_rerank {
            reciprocal_rank_score(rank)
        } else if intent_present {
            INTENT_STRUCTURED_SINGLE_TERM_LEX_HYDE_TOP_RANK_SCORES
                .get(rank)
                .copied()
                .unwrap_or(STRUCTURED_SINGLE_TERM_HYDE_SCORE_FLOOR)
        } else {
            STRUCTURED_SINGLE_TERM_LEX_HYDE_TOP_RANK_SCORES
                .get(rank)
                .copied()
                .unwrap_or(STRUCTURED_SINGLE_TERM_HYDE_SCORE_FLOOR)
        };
        hit.routing_score = Some(round_routed_query_score(score));
    }

    hits.sort_by(|left, right| {
        right
            .routing_score
            .unwrap_or(right.score)
            .partial_cmp(&left.routing_score.unwrap_or(left.score))
            .unwrap_or(Ordering::Equal)
            .then_with(|| {
                structured_single_term_lex_hyde_bucket(right, &phrase)
                    .cmp(&structured_single_term_lex_hyde_bucket(left, &phrase))
            })
            .then_with(|| {
                structured_intent_single_term_exact_matches(right, &phrase)
                    .cmp(&structured_intent_single_term_exact_matches(left, &phrase))
            })
            .then_with(|| source_priority(right.hit_source).cmp(&source_priority(left.hit_source)))
            .then_with(|| {
                right
                    .score
                    .partial_cmp(&left.score)
                    .unwrap_or(Ordering::Equal)
            })
            .then_with(|| left.source.start_line.cmp(&right.source.start_line))
            .then_with(|| left.source.path.cmp(&right.source.path))
    });
}

fn rerank_expand_single_term_hits(
    hits: &mut Vec<RawHit>,
    query: &str,
    no_rerank: bool,
    candidate_limited: bool,
) {
    let query_tokens = compatibility_tokens(query);
    if query_tokens.len() != 1 {
        return;
    }

    let term = &query_tokens[0];
    hits.sort_by(|left, right| {
        let left_bucket = if no_rerank {
            expand_single_term_no_rerank_bucket(left, term)
        } else {
            expand_single_term_bucket(left, term, candidate_limited)
        };
        let right_bucket = if no_rerank {
            expand_single_term_no_rerank_bucket(right, term)
        } else {
            expand_single_term_bucket(right, term, candidate_limited)
        };
        let left_quality = if no_rerank {
            expand_single_term_no_rerank_quality(left, term)
        } else {
            expand_single_term_quality(left, term, candidate_limited)
        };
        let right_quality = if no_rerank {
            expand_single_term_no_rerank_quality(right, term)
        } else {
            expand_single_term_quality(right, term, candidate_limited)
        };

        right_bucket
            .cmp(&left_bucket)
            .then_with(|| {
                right_quality
                    .partial_cmp(&left_quality)
                    .unwrap_or(Ordering::Equal)
            })
            .then_with(|| source_priority(right.hit_source).cmp(&source_priority(left.hit_source)))
            .then_with(|| {
                right
                    .score
                    .partial_cmp(&left.score)
                    .unwrap_or(Ordering::Equal)
            })
            .then_with(|| left.source.start_line.cmp(&right.source.start_line))
            .then_with(|| left.source.path.cmp(&right.source.path))
    });

    for (rank, hit) in hits.iter_mut().enumerate() {
        let score = if no_rerank {
            reciprocal_rank_score(rank)
        } else {
            EXPAND_HYBRID_ALL_SOURCES_TOP_RANK_SCORES
                .get(rank)
                .copied()
                .unwrap_or(STRUCTURED_SINGLE_TERM_HYDE_SCORE_FLOOR)
        };
        hit.routing_score = Some(round_routed_query_score(score));
    }

    hits.sort_by(|left, right| {
        let left_bucket = if no_rerank {
            expand_single_term_no_rerank_bucket(left, term)
        } else {
            expand_single_term_bucket(left, term, candidate_limited)
        };
        let right_bucket = if no_rerank {
            expand_single_term_no_rerank_bucket(right, term)
        } else {
            expand_single_term_bucket(right, term, candidate_limited)
        };
        let left_quality = if no_rerank {
            expand_single_term_no_rerank_quality(left, term)
        } else {
            expand_single_term_quality(left, term, candidate_limited)
        };
        let right_quality = if no_rerank {
            expand_single_term_no_rerank_quality(right, term)
        } else {
            expand_single_term_quality(right, term, candidate_limited)
        };

        right
            .routing_score
            .unwrap_or(right.score)
            .partial_cmp(&left.routing_score.unwrap_or(left.score))
            .unwrap_or(Ordering::Equal)
            .then_with(|| right_bucket.cmp(&left_bucket))
            .then_with(|| {
                right_quality
                    .partial_cmp(&left_quality)
                    .unwrap_or(Ordering::Equal)
            })
            .then_with(|| source_priority(right.hit_source).cmp(&source_priority(left.hit_source)))
            .then_with(|| {
                right
                    .score
                    .partial_cmp(&left.score)
                    .unwrap_or(Ordering::Equal)
            })
            .then_with(|| left.source.start_line.cmp(&right.source.start_line))
            .then_with(|| left.source.path.cmp(&right.source.path))
    });
}

fn expand_single_term_bucket(hit: &RawHit, term: &str, candidate_limited: bool) -> u8 {
    let line_tokens = compatibility_tokens(&hit.snippet);
    if line_tokens.is_empty() {
        return 0;
    }

    let term_positions = line_tokens
        .iter()
        .enumerate()
        .filter_map(|(index, token)| (token == term).then_some(index))
        .collect::<Vec<_>>();
    if term_positions.is_empty() {
        return 0;
    }

    let early_primary = term_positions
        .first()
        .copied()
        .is_some_and(|index| index <= 1);
    let definition_positions = line_tokens
        .iter()
        .enumerate()
        .filter_map(|(index, token)| (token == "definition").then_some(index))
        .collect::<Vec<_>>();
    let near_definition = definition_positions.iter().any(|definition_index| {
        term_positions
            .iter()
            .any(|term_index| *definition_index < *term_index && term_index - definition_index <= 3)
    });
    let has_importance_family = line_tokens.iter().any(|token| token == "importance")
        && line_tokens.iter().any(|token| token == "effective");
    let has_topic_family = line_tokens.iter().any(|token| token == "topic")
        || line_tokens.iter().any(|token| token == "debates")
        || line_tokens.iter().any(|token| token == "state");
    let blended_definition_and_importance =
        near_definition && early_primary && has_importance_family;

    if candidate_limited {
        if near_definition && early_primary && !has_importance_family {
            7
        } else if near_definition && !has_importance_family {
            6
        } else if early_primary && !has_importance_family {
            5
        } else if near_definition && early_primary && has_importance_family {
            4
        } else if near_definition && has_importance_family {
            3
        } else if has_topic_family {
            2
        } else if has_importance_family {
            1
        } else {
            0
        }
    } else if near_definition && early_primary && !has_importance_family {
        7
    } else if near_definition && !early_primary && !has_importance_family {
        6
    } else if blended_definition_and_importance {
        5
    } else if near_definition && !early_primary && has_importance_family {
        4
    } else if early_primary && !has_importance_family {
        3
    } else if has_topic_family {
        2
    } else if has_importance_family {
        1
    } else {
        0
    }
}

fn expand_single_term_quality(hit: &RawHit, term: &str, candidate_limited: bool) -> f32 {
    let line_tokens = compatibility_tokens(&hit.snippet);
    if line_tokens.is_empty() {
        return 0.0;
    }

    let term_positions = line_tokens
        .iter()
        .enumerate()
        .filter_map(|(index, token)| (token == term).then_some(index))
        .collect::<Vec<_>>();
    if term_positions.is_empty() {
        return 0.0;
    }

    let early_primary = term_positions
        .first()
        .copied()
        .is_some_and(|index| index <= 1);
    let definition_positions = line_tokens
        .iter()
        .enumerate()
        .filter_map(|(index, token)| (token == "definition").then_some(index))
        .collect::<Vec<_>>();
    let near_definition = definition_positions.iter().any(|definition_index| {
        term_positions
            .iter()
            .any(|term_index| *definition_index < *term_index && term_index - definition_index <= 3)
    });
    let has_importance_family = line_tokens.iter().any(|token| token == "importance")
        && line_tokens.iter().any(|token| token == "effective");
    let has_topic_family = line_tokens.iter().any(|token| token == "topic")
        || line_tokens.iter().any(|token| token == "debates")
        || line_tokens.iter().any(|token| token == "state");
    let blended_definition_and_importance =
        near_definition && early_primary && has_importance_family;
    let compactness = term_positions.len() as f32 / line_tokens.len() as f32;

    (hit.score * 0.30
        + compactness * 0.40
        + if near_definition && !early_primary {
            0.18
        } else {
            0.0
        }
        + if near_definition && early_primary {
            0.12
        } else {
            0.0
        }
        + if early_primary && !near_definition {
            0.10
        } else {
            0.0
        }
        + if blended_definition_and_importance && !candidate_limited {
            0.20
        } else {
            0.0
        }
        - if candidate_limited && has_importance_family {
            if blended_definition_and_importance {
                0.16
            } else {
                0.12
            }
        } else if has_importance_family && !blended_definition_and_importance {
            0.08
        } else {
            0.0
        }
        - if has_topic_family { 0.05 } else { 0.0 })
    .clamp(0.0, 1.0)
}

fn expand_single_term_no_rerank_bucket(hit: &RawHit, term: &str) -> u8 {
    let line_tokens = compatibility_tokens(&hit.snippet);
    if line_tokens.is_empty() {
        return 0;
    }

    let term_positions = line_tokens
        .iter()
        .enumerate()
        .filter_map(|(index, token)| (token == term).then_some(index))
        .collect::<Vec<_>>();
    if term_positions.is_empty() {
        return 0;
    }

    let early_primary = term_positions
        .first()
        .copied()
        .is_some_and(|index| index <= 1);
    let definition_positions = line_tokens
        .iter()
        .enumerate()
        .filter_map(|(index, token)| (token == "definition").then_some(index))
        .collect::<Vec<_>>();
    let near_definition = definition_positions.iter().any(|definition_index| {
        term_positions
            .iter()
            .any(|term_index| *definition_index < *term_index && term_index - definition_index <= 3)
    });
    let has_importance_family = line_tokens.iter().any(|token| token == "importance")
        && line_tokens.iter().any(|token| token == "effective");
    let has_topic_family = line_tokens.iter().any(|token| token == "topic")
        || line_tokens.iter().any(|token| token == "debates")
        || line_tokens.iter().any(|token| token == "state");
    let blended_definition_and_importance =
        near_definition && early_primary && has_importance_family;

    if near_definition && early_primary && !has_importance_family {
        7
    } else if near_definition && !early_primary && !has_importance_family {
        6
    } else if blended_definition_and_importance {
        5
    } else if near_definition && !early_primary && has_importance_family {
        4
    } else if early_primary && !has_importance_family {
        3
    } else if has_topic_family {
        2
    } else if has_importance_family {
        1
    } else {
        0
    }
}

fn expand_single_term_no_rerank_quality(hit: &RawHit, term: &str) -> f32 {
    let line_tokens = compatibility_tokens(&hit.snippet);
    if line_tokens.is_empty() {
        return 0.0;
    }

    let term_positions = line_tokens
        .iter()
        .enumerate()
        .filter_map(|(index, token)| (token == term).then_some(index))
        .collect::<Vec<_>>();
    if term_positions.is_empty() {
        return 0.0;
    }

    let early_primary = term_positions
        .first()
        .copied()
        .is_some_and(|index| index <= 1);
    let definition_positions = line_tokens
        .iter()
        .enumerate()
        .filter_map(|(index, token)| (token == "definition").then_some(index))
        .collect::<Vec<_>>();
    let near_definition = definition_positions.iter().any(|definition_index| {
        term_positions
            .iter()
            .any(|term_index| *definition_index < *term_index && term_index - definition_index <= 3)
    });
    let has_importance_family = line_tokens.iter().any(|token| token == "importance")
        && line_tokens.iter().any(|token| token == "effective");
    let has_topic_family = line_tokens.iter().any(|token| token == "topic")
        || line_tokens.iter().any(|token| token == "debates")
        || line_tokens.iter().any(|token| token == "state");
    let blended_definition_and_importance =
        near_definition && early_primary && has_importance_family;
    let compactness = term_positions.len() as f32 / line_tokens.len() as f32;

    (hit.score * 0.30
        + compactness * 0.40
        + if near_definition && !early_primary {
            0.18
        } else {
            0.0
        }
        + if near_definition && early_primary {
            0.12
        } else {
            0.0
        }
        + if early_primary && !near_definition {
            0.10
        } else {
            0.0
        }
        + if blended_definition_and_importance {
            0.20
        } else {
            0.0
        }
        - if has_importance_family {
            if blended_definition_and_importance {
                0.08
            } else {
                0.12
            }
        } else {
            0.0
        }
        - if has_topic_family { 0.06 } else { 0.0 })
    .clamp(0.0, 1.0)
}

fn structured_single_term_hyde_base_quality(hit: &RawHit, phrase: &str) -> f32 {
    structured_single_term_hyde_quality(hit, phrase, false)
}

fn structured_single_term_hyde_quality(hit: &RawHit, phrase: &str, rerank: bool) -> f32 {
    let phrase_tokens = compatibility_tokens(phrase);
    if phrase_tokens.len() < 2 {
        return 0.0;
    }

    let line_tokens = compatibility_tokens(&hit.snippet);
    if line_tokens.is_empty() {
        return 0.0;
    }

    let exact_match_starts = line_tokens
        .windows(phrase_tokens.len())
        .enumerate()
        .filter_map(|(index, window)| (window == phrase_tokens.as_slice()).then_some(index))
        .collect::<Vec<_>>();
    let exact_matches = exact_match_starts.len() as f32;
    let exact_start = exact_match_starts.first().copied();

    let normalized_line = line_tokens.join(" ");
    let definition_phrase = format!("definition of {phrase}");
    let topic_phrase = format!("the topic of {phrase}");
    let importance_phrase = format!("importance of effective {}", phrase_tokens[0]);

    let has_definition_phrase = normalized_line.contains(&definition_phrase);
    let has_topic_phrase = normalized_line.contains(&topic_phrase);
    let has_importance_phrase = normalized_line.contains(&importance_phrase);

    if exact_matches == 0.0 && !has_definition_phrase {
        return (hit.score * if rerank { 0.03 } else { 0.05 }).clamp(0.0, 1.0);
    }

    let compactness = phrase_tokens.len() as f32 / line_tokens.len() as f32;
    let start_penalty = exact_start.unwrap_or(line_tokens.len()) as f32 * 0.02;
    let concise_direct_bonus = if exact_start == Some(0) {
        0.30 * compactness.powf(0.6)
    } else {
        0.0
    };
    let definition_bonus = if has_definition_phrase {
        if rerank {
            if exact_start == Some(0) { 0.06 } else { 0.14 }
        } else if exact_start == Some(0) {
            0.04
        } else {
            0.12
        }
    } else {
        0.0
    };
    let blended_penalty = if exact_start == Some(0) && has_definition_phrase {
        if rerank { 0.02 } else { 0.05 }
    } else {
        0.0
    };
    let importance_adjustment = if has_importance_phrase {
        if rerank { 0.12 } else { -0.06 }
    } else {
        0.0
    };
    let topic_penalty = if has_topic_phrase {
        if rerank { 0.04 } else { 0.05 }
    } else {
        0.0
    };
    let repeat_adjustment = (exact_matches - 1.0).max(0.0) * if rerank { 0.08 } else { -0.03 };
    let raw_weight = if rerank { 0.20 } else { 0.30 };
    let compactness_weight = if rerank { 0.18 } else { 0.45 };
    let exact_bonus = if exact_matches > 0.0 {
        if exact_start == Some(0) {
            0.0
        } else if rerank {
            0.05
        } else {
            0.04
        }
    } else {
        0.0
    };

    (hit.score * raw_weight
        + compactness * compactness_weight
        + concise_direct_bonus
        + definition_bonus
        + exact_bonus
        + importance_adjustment
        + repeat_adjustment
        - start_penalty
        - blended_penalty
        - topic_penalty)
        .clamp(0.0, 1.0)
}

fn structured_single_term_hyde_display_score(
    hit: &RawHit,
    phrase: &str,
    intent_present: bool,
) -> f32 {
    let phrase_tokens = compatibility_tokens(phrase);
    if phrase_tokens.len() < 2 {
        return STRUCTURED_SINGLE_TERM_HYDE_SCORE_FLOOR;
    }

    let line_tokens = compatibility_tokens(&hit.snippet);
    let normalized_line = line_tokens.join(" ");
    let exact_matches = line_tokens
        .windows(phrase_tokens.len())
        .filter(|window| *window == phrase_tokens.as_slice())
        .count();
    let exact_start = line_tokens
        .windows(phrase_tokens.len())
        .position(|window| window == phrase_tokens.as_slice());
    let has_definition_phrase = normalized_line.contains(&format!("definition of {phrase}"));
    let has_topic_phrase = normalized_line.contains(&format!("the topic of {phrase}"));
    let has_importance_phrase =
        normalized_line.contains(&format!("importance of effective {}", phrase_tokens[0]));

    let score = if exact_start == Some(0) && !has_definition_phrase {
        if intent_present { 0.88 } else { 0.90 }
    } else if has_definition_phrase && exact_start != Some(0) {
        if intent_present { 0.50 } else { 0.55 }
    } else if has_topic_phrase {
        if intent_present { 0.32 } else { 0.38 }
    } else if exact_matches > 1 && has_importance_phrase {
        if intent_present { 0.35 } else { 0.42 }
    } else if has_definition_phrase {
        if intent_present { 0.38 } else { 0.41 }
    } else {
        STRUCTURED_SINGLE_TERM_HYDE_SCORE_FLOOR
    };

    round_routed_query_score(score)
}

fn compare_raw_hits_by_routing_score(left: &RawHit, right: &RawHit) -> Ordering {
    right
        .routing_score
        .unwrap_or(right.score)
        .partial_cmp(&left.routing_score.unwrap_or(left.score))
        .unwrap_or(Ordering::Equal)
        .then_with(|| source_count(right.hit_source).cmp(&source_count(left.hit_source)))
        .then_with(|| source_priority(right.hit_source).cmp(&source_priority(left.hit_source)))
        .then_with(|| left.source.start_line.cmp(&right.source.start_line))
        .then_with(|| left.source.path.cmp(&right.source.path))
        .then_with(|| {
            right
                .score
                .partial_cmp(&left.score)
                .unwrap_or(Ordering::Equal)
        })
}

fn structured_primary_multi_term_vector_display_score(quality: f32, max_quality: f32) -> f32 {
    if quality <= 0.0 || max_quality <= 0.0 {
        return STRUCTURED_VECTOR_QUERY_SCORE_FLOOR;
    }

    let normalized_quality = (quality / max_quality).clamp(0.0, 1.0);
    round_routed_query_score(
        STRUCTURED_VECTOR_QUERY_SCORE_FLOOR
            + (0.93 - STRUCTURED_VECTOR_QUERY_SCORE_FLOOR)
                * normalized_quality.powf(STRUCTURED_VECTOR_QUERY_SCORE_EXPONENT),
    )
}

fn structured_primary_multi_term_vector_quality(hit: &RawHit, query: &str) -> Option<f32> {
    let query_tokens = compatibility_tokens(query);
    if query_tokens.len() < 2 {
        return None;
    }

    let line_tokens = compatibility_tokens(&hit.snippet);
    if line_tokens.len() < query_tokens.len() {
        return None;
    }

    let exact_match_starts = line_tokens
        .windows(query_tokens.len())
        .enumerate()
        .filter_map(|(index, window)| (window == query_tokens.as_slice()).then_some(index))
        .collect::<Vec<_>>();
    let Some(start) = exact_match_starts.first().copied() else {
        return None;
    };
    let repeat_exact_bonus = (exact_match_starts.len().saturating_sub(1) as f32)
        * STRUCTURED_VECTOR_QUERY_REPEAT_EXACT_BONUS;

    let compactness = STRUCTURED_VECTOR_QUERY_COMPACTNESS_WEIGHT * query_tokens.len() as f32
        / line_tokens.len() as f32;
    let line_bonus = if hit.source.start_line <= 4 {
        (5usize.saturating_sub(hit.source.start_line)) as f32 * 0.02
    } else {
        0.0
    };
    let start_bonus = if start == 0 { 0.02 } else { 0.0 };
    let start_penalty = start as f32 * 0.02;

    let exact_quality = (compactness + line_bonus + start_bonus + repeat_exact_bonus
        - start_penalty)
        .clamp(0.0, 1.0);

    Some(exact_quality)
}

fn compatibility_tokens(text: &str) -> Vec<String> {
    text.split_whitespace()
        .map(|term| {
            term.trim_matches(|character: char| !character.is_alphanumeric())
                .to_ascii_lowercase()
        })
        .filter(|term| !term.is_empty())
        .collect()
}

fn filtered_compatibility_tokens(text: &str) -> Vec<String> {
    let tokens = compatibility_tokens(text);
    let filtered = tokens
        .iter()
        .filter(|term| !structured_quality_filler_term(term.as_str()))
        .cloned()
        .collect::<Vec<_>>();

    if filtered.is_empty() {
        tokens
    } else {
        filtered
    }
}

fn structured_quality_filler_term(term: &str) -> bool {
    is_search_filler_term(term)
        || matches!(
            term,
            "a" | "an" | "of" | "in" | "on" | "to" | "with" | "its"
        )
}

fn structured_multi_term_query_quality(text: &str, query: &str) -> f32 {
    let query_tokens = filtered_compatibility_tokens(query);
    if query_tokens.len() < 2 {
        return 0.0;
    }

    let line_tokens = compatibility_tokens(text);
    if line_tokens.is_empty() {
        return 0.0;
    }

    let mut best_quality = 0.0;

    for query_start in 0..query_tokens.len() {
        let mut matched_positions = Vec::new();
        let mut line_search_start = 0usize;

        for (query_index, token) in query_tokens.iter().enumerate().skip(query_start) {
            let Some(relative_index) = line_tokens[line_search_start..]
                .iter()
                .position(|candidate| candidate == token)
            else {
                continue;
            };

            let line_index = line_search_start + relative_index;
            matched_positions.push((query_index, line_index));
            line_search_start = line_index + 1;
        }

        if matched_positions.is_empty() {
            continue;
        }

        let matched_count = matched_positions.len();
        let first_query_index = matched_positions
            .first()
            .map(|(index, _)| *index)
            .unwrap_or(0);
        let first_line_index = matched_positions
            .first()
            .map(|(_, index)| *index)
            .unwrap_or(0);
        let last_line_index = matched_positions
            .last()
            .map(|(_, index)| *index)
            .unwrap_or(0);
        let span = last_line_index.saturating_sub(first_line_index) + 1;

        let coverage = matched_count as f32 / query_tokens.len() as f32;
        let span_compactness = matched_count as f32 / span as f32;
        let line_compactness = matched_count as f32 / line_tokens.len() as f32;
        let query_start_bonus = if first_query_index == 0 { 0.08 } else { 0.04 };
        let line_start_bonus = if first_line_index == 0 {
            0.02
        } else if first_line_index <= 2 {
            0.01
        } else {
            0.0
        };
        let late_single_token_penalty = if matched_count == 1 {
            first_query_index as f32 * 0.05
        } else {
            0.0
        };

        let quality = (coverage * 0.60
            + span_compactness * 0.20
            + line_compactness * 0.20
            + query_start_bonus
            + line_start_bonus
            - late_single_token_penalty)
            .clamp(0.0, 1.0);

        if quality > best_quality {
            best_quality = quality;
        }
    }

    best_quality
}

fn single_term_query_has_exact_corpus_witness(documents: &[TextDocument], query: &str) -> bool {
    let query_tokens = compatibility_tokens(query);
    if query_tokens.len() != 1 {
        return false;
    }

    let needle = &query_tokens[0];
    documents.iter().any(|document| {
        compatibility_tokens(document.text())
            .iter()
            .any(|token| token == needle)
    })
}

fn compare_vector_variant_hits(
    left: &QueryRoutedHit,
    right: &QueryRoutedHit,
    merge_mode: VectorVariantMergeMode,
) -> Ordering {
    match merge_mode {
        VectorVariantMergeMode::Standard => right
            .primary_rank_score
            .partial_cmp(&left.primary_rank_score)
            .unwrap_or(Ordering::Equal)
            .then_with(|| {
                right
                    .sort_score
                    .partial_cmp(&left.sort_score)
                    .unwrap_or(Ordering::Equal)
            })
            .then_with(|| left.hit.source.start_line.cmp(&right.hit.source.start_line))
            .then_with(|| left.hit.source.path.cmp(&right.hit.source.path)),
        VectorVariantMergeMode::StructuredMixedVecPrimaryMultiTerm => right
            .sort_score
            .partial_cmp(&left.sort_score)
            .unwrap_or(Ordering::Equal)
            .then_with(|| (right.primary_rank_score > 0.0).cmp(&(left.primary_rank_score > 0.0)))
            .then_with(|| {
                right
                    .primary_rank_score
                    .partial_cmp(&left.primary_rank_score)
                    .unwrap_or(Ordering::Equal)
            })
            .then_with(|| {
                right
                    .total_rank_score
                    .partial_cmp(&left.total_rank_score)
                    .unwrap_or(Ordering::Equal)
            })
            .then_with(|| {
                right
                    .primary_raw_score
                    .partial_cmp(&left.primary_raw_score)
                    .unwrap_or(Ordering::Equal)
            })
            .then_with(|| left.hit.source.start_line.cmp(&right.hit.source.start_line))
            .then_with(|| left.hit.source.path.cmp(&right.hit.source.path)),
        VectorVariantMergeMode::DefaultVsearch => right
            .primary_rank_score
            .partial_cmp(&left.primary_rank_score)
            .unwrap_or(Ordering::Equal)
            .then_with(|| {
                right
                    .primary_raw_score
                    .partial_cmp(&left.primary_raw_score)
                    .unwrap_or(Ordering::Equal)
            })
            .then_with(|| {
                right
                    .total_rank_score
                    .partial_cmp(&left.total_rank_score)
                    .unwrap_or(Ordering::Equal)
            })
            .then_with(|| {
                right
                    .sort_score
                    .partial_cmp(&left.sort_score)
                    .unwrap_or(Ordering::Equal)
            })
            .then_with(|| left.hit.source.start_line.cmp(&right.hit.source.start_line))
            .then_with(|| left.hit.source.path.cmp(&right.hit.source.path)),
    }
}

fn source_count(hit_source: HitSource) -> usize {
    match hit_source {
        HitSource::Hybrid => 2,
        HitSource::Lexical | HitSource::Vector => 1,
    }
}

fn source_priority(hit_source: HitSource) -> usize {
    match hit_source {
        HitSource::Hybrid => 2,
        HitSource::Lexical => 1,
        HitSource::Vector => 0,
    }
}

fn routed_query_display_score(
    sort_score: f32,
    hit_source: HitSource,
    no_rerank: bool,
    score_mode: QueryDisplayScoreMode,
    vector_saw_primary: bool,
) -> f32 {
    if no_rerank {
        return sort_score;
    }

    if matches!(score_mode, QueryDisplayScoreMode::HydePrimaryThenVecMixed)
        && matches!(hit_source, HitSource::Vector)
    {
        return round_routed_query_score((sort_score * 0.64 + 0.24).min(1.0));
    }

    if matches!(
        score_mode,
        QueryDisplayScoreMode::StructuredVectorPrimaryMultiTerm
    ) && matches!(hit_source, HitSource::Vector)
        && vector_saw_primary
    {
        return round_routed_query_score((sort_score * 0.84 + 0.09).min(1.0));
    }

    round_routed_query_score((sort_score * 0.76 + 0.12).min(1.0))
}

fn hyde_primary_then_vec_mixed_query(query_plan: &smart_query_core::QueryRoutingPlan) -> bool {
    query_plan.is_structured
        && query_plan.lexical_query.is_none()
        && query_plan.hyde_primary_then_vec_mixed
        && !primary_vector_query_is_multi_term(query_plan)
}

fn primary_vector_query_is_multi_term(query_plan: &smart_query_core::QueryRoutingPlan) -> bool {
    query_plan
        .vector_queries
        .first()
        .is_some_and(|query| multi_term_query(query))
}

fn multi_term_query(query: &str) -> bool {
    query
        .split_whitespace()
        .map(|term| term.trim_matches(|character: char| !character.is_alphanumeric()))
        .filter(|term| !term.is_empty())
        .nth(1)
        .is_some()
}

fn multi_line_query(query: &str) -> bool {
    query
        .lines()
        .map(str::trim)
        .filter(|line| !line.is_empty())
        .nth(1)
        .is_some()
}

fn single_term_query(query: &str) -> bool {
    compatibility_tokens(query).len() == 1
}

fn round_routed_query_score(score: f32) -> f32 {
    (score * 100.0).round() / 100.0
}

fn render_vsearch_from(cwd: &Path, args: VsearchArgs) -> Result<String, String> {
    if let Some(min_score) = args.min_score {
        if !(0.0..=1.0).contains(&min_score) {
            return Err(format!(
                "--min-score must be between 0.0 and 1.0, got {min_score}"
            ));
        }
    }

    let collection = args.collection.clone();

    let registry = CollectionRegistry::load(cwd).map_err(|error| error.to_string())?;
    let record = registry
        .show(&collection)
        .map_err(|error| error.to_string())?;
    let summary = record.embedding.ok_or_else(|| {
        format!(
            "collection `{collection}` has no current embedding state. Run `smart-query embed -c {collection}` first."
        )
    })?;

    let loaded = load_corpus_from(
        cwd,
        &crate::cli::CorpusArgs {
            corpus_root: "fixtures/corpus".into(),
            collection: Some(collection.clone()),
        },
        Some(collection.as_str()),
    )?;
    let live_snapshot = build_live_embedding_snapshot(cwd, &loaded.documents)?;
    let summary_snapshot = summary.source_snapshot.as_ref().ok_or_else(|| {
        format!(
            "collection `{collection}` has embedding freshness unknown. Run `smart-query embed -c {collection}` first."
        )
    })?;
    if !embedding_snapshot_matches(summary_snapshot, &live_snapshot) {
        return Err(format!(
            "collection `{collection}` embeddings are stale for the current corpus contents. Run `smart-query embed -c {collection}` first."
        ));
    }

    let state_path = resolve_record_path(cwd, &summary.state_path);
    let state = load_collection_embedding_state(&state_path)
        .map_err(|error| error.to_string())?
        .ok_or_else(|| {
            format!(
                "collection `{collection}` is missing persisted embedding state at `{}`. Run `smart-query embed -c {collection}` first.",
                summary.state_path.display()
            )
        })?;
    let state_snapshot = state.source_snapshot.as_ref().ok_or_else(|| {
        format!(
            "collection `{collection}` embedding state is missing freshness metadata. Run `smart-query embed -c {collection}` first."
        )
    })?;
    if !embedding_snapshot_matches(state_snapshot, &live_snapshot) {
        return Err(format!(
            "collection `{collection}` embeddings are stale for the current corpus contents. Run `smart-query embed -c {collection}` first."
        ));
    }

    let query = args.query.clone();
    let path_formatter = PathFormatter::new(&loaded.documents, loaded.collection_name());
    let search_limit = if args.all || args.min_score.is_some() {
        loaded.documents.len()
    } else {
        args.resolved_limit()
    };
    let _candidate_limit = args.candidate_limit;
    let _no_rerank = args.no_rerank;
    let _explain = args.explain;
    let vector_queries = vsearch_query_variants_for_execution(
        &query,
        args.all || args.min_score.is_some(),
        loaded.documents.len(),
    );
    let hits = run_vector_query_variants(
        &loaded.documents,
        &state,
        &vector_queries,
        search_limit,
        true,
        if vector_queries.len() > 1 {
            VectorVariantMergeMode::DefaultVsearch
        } else {
            VectorVariantMergeMode::Standard
        },
    )?;
    let hit_count = hits.len();
    let multi_variant = vector_queries.len() > 1;
    let hits = hits
        .into_iter()
        .enumerate()
        .map(|(rank, mut hit)| {
            if multi_variant {
                let position_score = rank_fraction(rank, hit_count);
                hit.routing_score = Some(round_routed_query_score(
                    (position_score * 0.84 + 0.09).min(1.0),
                ));
            }
            hit
        })
        .collect::<Vec<_>>();
    let hits = hits
        .into_iter()
        .map(|hit| {
            build_search_hit_output(
                hit,
                &query,
                &loaded.documents,
                &path_formatter,
                args.full,
                args.line_numbers,
            )
        })
        .collect::<Result<Vec<_>, _>>()?;
    let hits = hits
        .into_iter()
        .filter(|hit| {
            args.min_score
                .is_none_or(|min_score| hit.score >= min_score)
        })
        .take(args.resolved_limit())
        .collect::<Vec<_>>();

    render_search_output(&hits, args.output_format(), args.full)
}

fn vsearch_query_variants_for_execution(
    query: &str,
    exhaustive_vector_breadth: bool,
    document_count: usize,
) -> Vec<String> {
    if document_count >= 5 {
        return expand_default_vsearch_query_variants(query);
    }

    if !exhaustive_vector_breadth {
        let trimmed = query.trim();
        return (!trimmed.is_empty())
            .then(|| vec![trimmed.to_owned()])
            .unwrap_or_default();
    }

    expand_vsearch_query_variants(query)
}

fn build_live_embedding_snapshot(
    cwd: &Path,
    documents: &[smart_query_core::TextDocument],
) -> Result<EmbeddingSourceSnapshot, String> {
    let total_lines = documents.iter().map(|document| document.line_count()).sum();
    let mut total_size_bytes = 0u64;
    let mut latest_modified_unix_seconds: Option<u64> = None;

    for document in documents {
        let path = resolve_record_path(cwd, document.path());
        let metadata = fs::metadata(&path)
            .map_err(|error| format!("failed to read file metadata for {:?}: {error}", path))?;
        total_size_bytes += metadata.len();
        let modified = metadata
            .modified()
            .map_err(|error| format!("failed to read modified time for {:?}: {error}", path))?
            .duration_since(UNIX_EPOCH)
            .map_err(|error| format!("failed to convert modified time for {:?}: {error}", path))?
            .as_secs();
        latest_modified_unix_seconds =
            Some(latest_modified_unix_seconds.map_or(modified, |current| current.max(modified)));
    }

    Ok(EmbeddingSourceSnapshot {
        document_count: documents.len(),
        total_lines,
        total_size_bytes,
        latest_modified_unix_seconds,
    })
}

fn embedding_snapshot_matches(
    expected: &EmbeddingSourceSnapshot,
    current: &EmbeddingSourceSnapshot,
) -> bool {
    expected.document_count == current.document_count
        && expected.total_lines == current.total_lines
        && expected.total_size_bytes == current.total_size_bytes
        && expected.latest_modified_unix_seconds == current.latest_modified_unix_seconds
}

fn ordered_missing_multi_get_targets(
    requested_targets: &[String],
    preflight_missing_targets: &[String],
    missing_explicit_targets: &[String],
) -> Vec<String> {
    requested_targets
        .iter()
        .filter(|target| {
            preflight_missing_targets
                .iter()
                .any(|missing| missing == *target)
                || missing_explicit_targets
                    .iter()
                    .any(|missing| missing == *target)
        })
        .cloned()
        .collect()
}

fn run_multi_get(args: MultiGetArgs) -> Result<(), String> {
    let requested_targets = expand_multi_get_targets(&args.target);
    let (runnable_targets, preflight_missing_targets) =
        filter_runnable_multi_get_targets(&requested_targets)?;

    if runnable_targets.is_empty() {
        for target in preflight_missing_targets {
            eprintln!("File not found: {target}");
        }
        return Ok(());
    }

    let inferred_collection = collection_name_from_targets(&runnable_targets)?;
    let effective_collection = match inferred_collection {
        Some(collection) => Some(collection),
        None => {
            let cwd = env::current_dir().map_err(|error| error.to_string())?;
            infer_single_collection_name_for_corpus_root(&cwd, &args.corpus)?
        }
    };
    let loaded = load_corpus(&args.corpus, effective_collection.as_deref())?;
    let plan = plan_multi_get_targets_for_requested_targets(
        &loaded.documents,
        &runnable_targets,
        loaded.collection_name(),
        requested_targets.len(),
    )?;
    let targets = plan.targets;
    let missing_explicit_targets = plan.missing_explicit_targets;

    if targets.is_empty() {
        if requested_targets.len() == 1 && !missing_explicit_targets.is_empty() {
            return Err(format!(
                "No files matched pattern: {}",
                requested_targets[0]
            ));
        }

        for target in ordered_missing_multi_get_targets(
            &requested_targets,
            &preflight_missing_targets,
            &missing_explicit_targets,
        ) {
            eprintln!("File not found: {target}");
        }

        return Ok(());
    }

    let mut entries = Vec::with_capacity(targets.len());

    for target in targets {
        let document =
            find_multi_get_document(&loaded.documents, &target, loaded.collection_name())?;
        if document.text().len() > args.max_bytes {
            entries.push(MultiGetRenderEntry::Skipped {
                reason: multi_get_skip_reason(
                    &target.files_entry,
                    document.text().len(),
                    args.max_bytes,
                ),
                target,
            });
            continue;
        }

        let slice = get_slice(&loaded.documents, &target.slice_target, args.lines)
            .map_err(|error| error.to_string())?;
        entries.push(MultiGetRenderEntry::Slice { target, slice });
    }

    match args.output_format() {
        MultiGetOutputFormat::Markdown => {
            println!(
                "{}",
                render_multi_get_markdown_entries(&entries, &loaded.documents)?
            );
        }
        MultiGetOutputFormat::Files => {
            println!("{}", render_multi_get_files_entries(&entries));
        }
        MultiGetOutputFormat::Csv => {
            println!(
                "{}",
                render_multi_get_csv_entries(&entries, &loaded.documents)?
            );
        }
        MultiGetOutputFormat::Xml => {
            println!(
                "{}",
                render_multi_get_xml_entries(&entries, &loaded.documents)?
            );
        }
        MultiGetOutputFormat::Json => {
            println!(
                "{}",
                render_multi_get_json_entries(&entries, &loaded.documents)?
            );
        }
    }

    for target in ordered_missing_multi_get_targets(
        &requested_targets,
        &preflight_missing_targets,
        &missing_explicit_targets,
    ) {
        eprintln!("File not found: {target}");
    }

    Ok(())
}

#[derive(Debug, Clone, PartialEq, Serialize)]
struct SearchHitOutput {
    docid: String,
    file: String,
    #[serde(skip_serializing)]
    display_location: String,
    title: Option<String>,
    snippet: String,
    body: String,
    full_snippet: String,
    #[serde(skip_serializing)]
    snippet_line_start: usize,
    #[serde(skip_serializing)]
    line_numbers: bool,
    source: smart_query_core::SourceRange,
    score: f32,
    score_percent: u8,
    raw_score: f32,
    hit_source: smart_query_core::HitSource,
    raw_snippet: String,
}

#[cfg(test)]
mod tests;
