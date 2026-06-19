# Tasks — smart-query

## must-have
- [ ] Finalize the retrieval contract smart-query must satisfy for downstream integrations and patched OpenClaw workflows (owner=DenzBot, priority=P0)
- [ ] Create Rust workspace scaffold for smart-query crates (owner=DenzBot, priority=P0)
- [ ] Implement corpus scanning and source metadata tracking (owner=DenzBot, priority=P0)
- [ ] Implement chunking with reliable file and line-range mapping (owner=DenzBot, priority=P0)
- [ ] Implement lexical retrieval (owner=DenzBot, priority=P0)
- [ ] Implement vector retrieval (owner=DenzBot, priority=P0)
- [ ] Implement candidate merge and reranking pipeline (owner=DenzBot, priority=P0)
- [ ] Implement raw result formatting with qmd-compatible path, line, score, and snippet output (owner=DenzBot, priority=P0)
- [ ] Implement CLI commands for indexing, search, diagnostics, stats, and compatibility checks (owner=DenzBot, priority=P0)
- [ ] Implement a clean Rust library interface for downstream integration (owner=DenzBot, priority=P0)
- [ ] Build qmd-compatibility fixtures and baseline comparisons for key memory-search workflows (owner=DenzBot, priority=P0)
- [ ] Write tests for indexing, retrieval quality, result formatting, and compatibility behavior (owner=DenzBot, priority=P0)

## should-have
- [ ] Add transcript-oriented indexing helpers tuned for agent memory corpora (owner=DenzBot, priority=P1)
- [ ] Add process/daemon mode for long-running service use (owner=DenzBot, priority=P1)
- [ ] Add benchmarking harnesses for retrieval speed and result quality (owner=DenzBot, priority=P1)
- [ ] Add import/export helpers for corpus manifests and fixtures (owner=DenzBot, priority=P1)
- [ ] Add additional corpus-type support beyond Markdown and transcript-heavy text (owner=DenzBot, priority=P1)

## later
- [ ] Add HTTP or MCP server mode if direct service exposure becomes useful (owner=DenzBot, priority=P2)
- [ ] Add alternate index backends if justified by scale or performance (owner=DenzBot, priority=P2)
- [ ] Add broader packaging and cross-platform installer polish (owner=DenzBot, priority=P2)
- [ ] Add optional hosted or remote operation modes (owner=DenzBot, priority=P2)

## risk
- [ ] Prevent line-range drift by testing source-to-chunk mapping aggressively (owner=DenzBot, priority=P0)
- [ ] Prevent retrieval-quality regression versus QMD with compatibility fixtures and side-by-side evaluations (owner=DenzBot, priority=P0)
- [ ] Prevent over-coupling to any one downstream system by keeping smart-query useful and testable on its own (owner=DenzBot, priority=P0)

## phased roadmap

### Phase 0 — Retrieval foundation
- schema and result contract decisions
- Rust workspace layout
- corpus scanner and chunking design

### Phase 1 — Core raw search
- lexical retrieval
- path/line-aware snippet formatting
- CLI skeleton

### Phase 2 — Hybrid retrieval
- vector retrieval
- reranking
- quality tuning

### Phase 3 — Integration hardening
- downstream library interface
- qmd-compatibility fixtures
- diagnostics and benchmarks

### Phase 4 — Productization
- daemon/API mode if needed
- packaging polish
- broader corpus support
