use std::path::{Path, PathBuf};

use criterion::{BenchmarkId, Criterion, Throughput, black_box, criterion_group, criterion_main};
use smart_query_core::{
    SearchMode, SearchRequest, TextDocument, lexical_search, load_text_documents,
};

#[derive(Debug, Clone, Copy)]
struct CorpusFixture {
    name: &'static str,
    relative_root: &'static str,
}

#[derive(Debug, Clone, Copy)]
struct SearchFixture {
    name: &'static str,
    corpus: CorpusFixture,
    query: &'static str,
    limit: usize,
}

const CORPUS_FIXTURES: &[CorpusFixture] = &[
    CorpusFixture {
        name: "fixture",
        relative_root: "fixtures/corpus",
    },
    CorpusFixture {
        name: "expanded",
        relative_root: "fixtures/corpus-expanded",
    },
    CorpusFixture {
        name: "nested-paths",
        relative_root: "fixtures/corpus-search-paths",
    },
    CorpusFixture {
        name: "richer-full-output",
        relative_root: "fixtures/corpus-search-full",
    },
    CorpusFixture {
        name: "blocky-full-output",
        relative_root: "fixtures/corpus-search-blocks",
    },
    CorpusFixture {
        name: "listy-full-output",
        relative_root: "fixtures/corpus-search-lists",
    },
    CorpusFixture {
        name: "tabley-full-output",
        relative_root: "fixtures/corpus-search-tables",
    },
    CorpusFixture {
        name: "linky-full-output",
        relative_root: "fixtures/corpus-search-links",
    },
    CorpusFixture {
        name: "sectiony-full-output",
        relative_root: "fixtures/corpus-search-sections",
    },
    CorpusFixture {
        name: "inliney-full-output",
        relative_root: "fixtures/corpus-search-inline",
    },
    CorpusFixture {
        name: "footnotes",
        relative_root: "fixtures/corpus-search-footnotes",
    },
];

const SEARCH_FIXTURES: &[SearchFixture] = &[
    SearchFixture {
        name: "trust",
        corpus: CorpusFixture {
            name: "fixture",
            relative_root: "fixtures/corpus",
        },
        query: "trust",
        limit: 5,
    },
    SearchFixture {
        name: "aggregate-registry-health",
        corpus: CorpusFixture {
            name: "expanded",
            relative_root: "fixtures/corpus-expanded",
        },
        query: "aggregate registry health",
        limit: 5,
    },
    SearchFixture {
        name: "nested-path-formatting",
        corpus: CorpusFixture {
            name: "nested-paths",
            relative_root: "fixtures/corpus-search-paths",
        },
        query: "nested path formatting visible",
        limit: 5,
    },
    SearchFixture {
        name: "registry-health-summaries",
        corpus: CorpusFixture {
            name: "richer-full-output",
            relative_root: "fixtures/corpus-search-full",
        },
        query: "registry health summaries",
        limit: 5,
    },
    SearchFixture {
        name: "blockquote-detail",
        corpus: CorpusFixture {
            name: "blocky-full-output",
            relative_root: "fixtures/corpus-search-blocks",
        },
        query: "blockquote detail",
        limit: 5,
    },
    SearchFixture {
        name: "nested-bullets-visible",
        corpus: CorpusFixture {
            name: "listy-full-output",
            relative_root: "fixtures/corpus-search-lists",
        },
        query: "nested bullets visible",
        limit: 5,
    },
    SearchFixture {
        name: "mapping-confidence-cells",
        corpus: CorpusFixture {
            name: "tabley-full-output",
            relative_root: "fixtures/corpus-search-tables",
        },
        query: "mapping confidence cells",
        limit: 5,
    },
    SearchFixture {
        name: "reference-target-definitions",
        corpus: CorpusFixture {
            name: "linky-full-output",
            relative_root: "fixtures/corpus-search-links",
        },
        query: "reference target definitions",
        limit: 5,
    },
    SearchFixture {
        name: "registry-chapter-markers",
        corpus: CorpusFixture {
            name: "sectiony-full-output",
            relative_root: "fixtures/corpus-search-sections",
        },
        query: "registry chapter markers",
        limit: 5,
    },
    SearchFixture {
        name: "inline-code-spans",
        corpus: CorpusFixture {
            name: "inliney-full-output",
            relative_root: "fixtures/corpus-search-inline",
        },
        query: "inline code spans",
        limit: 5,
    },
    SearchFixture {
        name: "supporting-note-body",
        corpus: CorpusFixture {
            name: "footnotes",
            relative_root: "fixtures/corpus-search-footnotes",
        },
        query: "supporting note body",
        limit: 5,
    },
];

fn benchmark_fixture_loads(criterion: &mut Criterion) {
    let mut group = criterion.benchmark_group("fixture_loads");
    let repo_root = repo_root();

    for fixture in CORPUS_FIXTURES {
        let corpus_root = repo_root.join(fixture.relative_root);
        let byte_count = corpus_bytes(&corpus_root);
        group.throughput(Throughput::Bytes(byte_count));
        group.bench_with_input(
            BenchmarkId::new("load_text_documents", fixture.name),
            fixture,
            |bench, fixture| {
                bench.iter(|| {
                    let documents = load_fixture_documents(&repo_root, fixture);
                    black_box(documents)
                });
            },
        );
    }

    group.finish();
}

fn benchmark_fixture_searches(criterion: &mut Criterion) {
    let mut group = criterion.benchmark_group("fixture_searches");
    let repo_root = repo_root();

    for fixture in SEARCH_FIXTURES {
        let documents = load_fixture_documents(&repo_root, &fixture.corpus);
        let byte_count = documents
            .iter()
            .map(|document| document.text().len() as u64)
            .sum::<u64>();
        let request =
            SearchRequest::new(SearchMode::Search, fixture.query).with_limit(fixture.limit);

        group.throughput(Throughput::Bytes(byte_count));
        group.bench_with_input(
            BenchmarkId::new("lexical_search", fixture.name),
            fixture,
            |bench, _fixture| {
                bench.iter(|| {
                    let hits = lexical_search(black_box(&documents), black_box(&request))
                        .expect("fixture lexical search should succeed");
                    black_box(hits)
                });
            },
        );
    }

    group.finish();
}

fn repo_root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("../..")
        .canonicalize()
        .expect("workspace root should be available for fixture benchmarks")
}

fn load_fixture_documents(repo_root: &Path, fixture: &CorpusFixture) -> Vec<TextDocument> {
    let corpus_root = repo_root.join(fixture.relative_root);
    load_text_documents(&corpus_root, repo_root)
        .unwrap_or_else(|error| panic!("failed to load fixture corpus {}: {error}", fixture.name))
}

fn corpus_bytes(root: &Path) -> u64 {
    fn walk(path: &Path) -> u64 {
        std::fs::read_dir(path)
            .unwrap_or_else(|error| {
                panic!("failed to read benchmark fixture directory {path:?}: {error}")
            })
            .map(|entry| {
                let entry = entry.expect("benchmark fixture directory entry should be readable");
                let path = entry.path();
                if path.is_dir() {
                    walk(&path)
                } else {
                    entry
                        .metadata()
                        .expect("benchmark fixture metadata should be readable")
                        .len()
                }
            })
            .sum()
    }

    walk(root)
}

criterion_group!(benches, benchmark_fixture_loads, benchmark_fixture_searches);
criterion_main!(benches);
