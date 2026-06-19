# Risks — smart-query

1. Retrieval-quality regression versus QMD
   - Impact: smart-query ships, but users trust it less because results feel worse than QMD on real memory queries.
   - Mitigation: Build compatibility fixtures, run side-by-side comparisons, and prioritize the observed quality of raw results over superficial feature parity.

2. Line-range or snippet drift
   - Impact: Results point to the wrong lines or show misleading snippets, which undermines trust quickly.
   - Mitigation: Treat source mapping as a first-class concern and test chunk-to-source projections aggressively.

3. Over-coupling to one downstream system
   - Impact: smart-query stops being a standalone retrieval product and becomes just an internal dependency.
   - Mitigation: Keep CLI and library use cases first-class and evaluate the product on its own merits.

4. Under-scoped vector and reranking work
   - Impact: lexical retrieval works, but hybrid quality remains too weak for the intended memory use cases.
   - Mitigation: plan vector retrieval and reranking explicitly in the MVP path instead of treating them as optional polish.

5. Runtime or embedding-stack complexity
   - Impact: the Rust rewrite improves some things but introduces new operational complexity around embeddings and model integration.
   - Mitigation: keep interfaces pluggable, start with the simplest viable embedding path, and avoid overengineering early.

6. Compatibility overreach
   - Impact: trying to clone every QMD behavior slows the project and muddies the product direction.
   - Mitigation: preserve the behavior contract that matters most for users and integrations, not every legacy implementation detail.

7. Premature daemon/service complexity
   - Impact: too much time goes into network modes before the local engine is excellent.
   - Mitigation: keep CLI and library first, add long-running daemon mode only after core retrieval is strong.

8. Performance surprises on real corpora
   - Impact: indexing or retrieval becomes too slow on large memory corpora.
   - Mitigation: build benchmarks early and test against realistic corpora instead of only toy datasets.

9. Broad corpus support too early
   - Impact: supporting too many file types too soon slows down the core memory use case.
   - Mitigation: focus on Markdown and transcript-heavy text first, then expand.

10. Product-boundary drift
   - Impact: smart-query slowly absorbs modeled-memory responsibilities and becomes confused in scope.
   - Mitigation: keep the retrieval boundary explicit and leave higher-order modeling to downstream systems.
