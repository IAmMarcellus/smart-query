# Architecture — smart-query

## Chosen architecture

smart-query is being built as a standalone local-first Rust retrieval engine with three primary interfaces:
- CLI
- Rust library
- optional daemon/API mode later

In the broader stack:
- orchestration stays outside smart-query
- higher-level systems can import or call smart-query for raw retrieval
- smart-query itself stays focused on retrieval

## Core architectural rule

smart-query must remain a retrieval engine, not a modeled-memory system.

That means it should own:
- indexing
- chunking
- lexical search
- vector search
- reranking
- raw result formatting

And it should not absorb:
- profile modeling
- relationship memory
- context packet synthesis
- dreaming orchestration

## Chosen stack for MVP

- Language: Rust
- Runtime: native binary
- CLI: clap
- Core library: reusable Rust crates
- Storage: local-first on-disk indexes and metadata stores
- Embeddings: pluggable provider strategy, exact implementation to be finalized during scaffold
- Deployment: local CLI/library first, daemon mode later if needed

## System roles

### smart-query owns
- corpus ingestion
- file and document mapping
- chunk generation
- lexical indexing
- vector indexing
- reranking
- result ranking and snippet extraction
- qmd-compatible raw result behavior where required

### Higher-level systems own on top of smart-query
- event ingestion
- observation extraction
- profile materialization
- confidence and contradiction handling
- unified response composition

### Orchestration / host layers own
- memory orchestration
- dreaming
- backend dispatch
- host integration for memory tools

## Core components

1. **Corpus Scanner**
   - walks configured file roots
   - discovers files to index
   - tracks metadata like mtime, size, and content hashes

2. **Chunker**
   - turns source documents into retrieval chunks
   - preserves source mapping for file path and line-range output

3. **Lexical Index**
   - supports fast keyword/BM25-style retrieval
   - serves as the precise literal search channel

4. **Vector Index**
   - stores embeddings for semantic retrieval
   - supports fuzzy and semantically related recall

5. **Reranker**
   - takes candidate hits and improves final ordering
   - optional in some query modes, but part of the target design

6. **Result Formatter**
   - returns qmd-compatible raw hits when needed
   - preserves path, line ranges, scores, and snippet content

7. **Library Interface**
   - exposes retrieval calls to downstream systems without forcing a process shell-out in development mode

8. **CLI Interface**
   - supports indexing, search, diagnostics, and compatibility checks

## High-level data flows

### A. Indexing flow

1. Configure one or more source roots.
2. Scan files and compute metadata.
3. Chunk documents.
4. Update lexical and vector indexes.
5. Record source-to-chunk mappings for later snippet extraction.

### B. Search flow

1. Accept query.
2. Run lexical retrieval, vector retrieval, or both.
3. Merge candidates.
4. Rerank candidates.
5. Format final raw hits with path, line ranges, scores, and snippets.

### C. Downstream integration flow

1. A higher-level system receives a query.
2. It calls smart-query through the library interface or adapter layer.
3. smart-query returns raw retrieval hits.
4. The downstream system adds any higher-level output it owns without altering the raw retrieval channel.

## Suggested repository structure

```text
smart-query/
  Cargo.toml
  README.md
  docs/
    PRD.md
    ARCHITECTURE.md
    INTEGRATIONS.md
    TASKS.md
    RISKS.md
    STATUS.md
    PIPELINE_RUN.md
  crates/
    smart-query-core/
    smart-query-cli/
    smart-query-index/
    smart-query-vector/
    smart-query-rerank/
    smart-query-format/
  examples/
  tests/
```

## Data model

### 1. Documents

Metadata per source file:
- `document_id`
- `path`
- `source_root`
- `mtime`
- `size_bytes`
- `content_hash`
- `document_type`

### 2. Chunks

Per retrieval chunk:
- `chunk_id`
- `document_id`
- `start_offset`
- `end_offset`
- `start_line`
- `end_line`
- `text`
- `chunk_hash`

### 3. Lexical entries

Lexical search structures tied back to chunks.

### 4. Vector entries

Embedding vectors tied back to chunks.

### 5. Query results

Raw retrieval result shape should include:
- `path`
- `startLine`
- `endLine`
- `score`
- `snippet`
- `source`
- optional metadata for debugging or compatibility

## CLI surface

Compatibility-first MVP commands should cover the QMD workflows that matter for migration:
- `smart-query query`
- `smart-query search`
- `smart-query vsearch`
- `smart-query get`
- `smart-query multi-get`
- `smart-query collection ...`
- `smart-query ls`
- `smart-query status`
- `smart-query update`
- `smart-query embed`
- `smart-query cleanup`

Possible later-phase commands:
- `smart-query mcp`
- `smart-query bench`
- `smart-query doctor`
- `smart-query stats`
- `smart-query compat`

## Library surface

MVP functions or traits:
- `index_corpus(...)`
- `search(...)`
- `search_lexical(...)`
- `search_vector(...)`
- `format_results(...)`
- `health_check(...)`

## Compatibility goals

smart-query should preserve the parts of QMD behavior that matter most to the new stack:
- high-quality raw hits
- path and line-range mapping
- predictable snippet formatting
- good hybrid recall

It does not need to copy every QMD implementation detail. It needs to preserve the retrieval contract users and agents depend on.

## Storage design

### MVP
- local metadata store for documents and chunks
- local lexical index
- local vector store
- local settings and compatibility fixtures

### Later
- daemon mode for long-running service use
- alternate index backends if justified
- networked deployment options

## Safety and correctness principles

- raw results must map back to actual source text
- line ranges must be trustworthy
- ranking improvements must not obscure evidence provenance
- retrieval quality must beat or match the baseline in target workflows
- compatibility behavior must be tested, not assumed

## Phased implementation roadmap

### Phase 0
- finalize source and result schemas
- scaffold Rust workspace
- choose lexical/vector/rerank implementation details

### Phase 1
- implement corpus scanner and chunker
- implement lexical retrieval
- implement result formatting with path and line ranges

### Phase 2
- implement vector retrieval
- merge lexical and vector candidates
- add reranking

### Phase 3
- add downstream integration surface
- add qmd-compatibility fixtures and regression tests
- harden CLI and diagnostics

### Phase 4
- optional daemon/API mode
- broader corpus support
- performance tuning and packaging polish
