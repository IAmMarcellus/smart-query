QMD_TEST_FILTER ?=
BENCH_FILTER ?=
VSEARCH_BROADER_PROBE_RUNS ?= 5
QUERY_BROADER_PROBE_RUNS ?= 3
QUERY_EXPAND_BROADER_PROBE_RUNS ?= 5
BENCH_WATCH_FILTERS = fixture_loads/load_text_documents/blocky-full-output fixture_loads/load_text_documents/inliney-full-output fixture_searches/lexical_search/trust

fmt:
	cargo fmt --all

fmt-check:
	cargo fmt --all --check

clippy:
	cargo clippy --workspace --all-targets -- -D warnings

test:
	cargo test --workspace

test-qmd:
	cargo test -p smart-query-cli --test qmd_side_by_side $(QMD_TEST_FILTER) -- --nocapture

test-qmd-search:
	$(MAKE) test-qmd QMD_TEST_FILTER=search_

test-qmd-full-output:
	$(MAKE) test-qmd QMD_TEST_FILTER=full_output

test-qmd-multi-get:
	$(MAKE) test-qmd QMD_TEST_FILTER=multi_get_

test-vsearch-broader:
	cargo test -p smart-query-core default_vsearch_query_expansion_adds_qmd_observed_multi_term_vec_and_hyde_variants -- --nocapture
	cargo test -p smart-query-cli vsearch_default_variant_selection_stays_split_from_routed_query_breadth -- --nocapture
	cargo test -p smart-query-cli vsearch_all_preserves_primary_ordering_ahead_of_semantic_tail_hits -- --nocapture
	cargo test -p smart-query-cli vsearch_query_shaped_variant_corpus_tracks_qmd_like_default_and_all_order -- --nocapture
	cargo test -p smart-query-cli --test qmd_side_by_side vsearch_json_runtime_contract_on_broader_query_shaped_corpus_matches_live_qmd_collection_scoped_hit_set -- --nocapture
	cargo test -p smart-query-cli --test qmd_side_by_side vsearch_default_output_runtime_contract_on_broader_query_shaped_corpus_matches_live_qmd_hit_set -- --nocapture
	cargo clippy -p smart-query-core --tests -- -D warnings
	cargo clippy -p smart-query-cli --tests -- -D warnings

probe-vsearch-broader-order:
	./scripts/probe_vsearch_broader_order.sh $(VSEARCH_BROADER_PROBE_RUNS)

probe-query-broader-order:
	./scripts/probe_query_vec_broader_order.sh $(QUERY_BROADER_PROBE_RUNS)

probe-query-expand-broader-order:
	./scripts/probe_query_expand_broader_order.sh $(QUERY_EXPAND_BROADER_PROBE_RUNS)

refresh-query-expand-broader-family-live:
	@test -n "$(QUERY_EXPAND_BROADER_PRIOR_FAMILY)" || (echo "set QUERY_EXPAND_BROADER_PRIOR_FAMILY=/tmp/...family.json" && exit 1)
	@test -n "$(QUERY_EXPAND_BROADER_OUTPUT_PREFIX)" || (echo "set QUERY_EXPAND_BROADER_OUTPUT_PREFIX=/tmp/sq-..." && exit 1)
	python3 scripts/refresh_query_expand_broader_family_from_live_guard.py \
		$(QUERY_EXPAND_BROADER_PRIOR_FAMILY) \
		$(QUERY_EXPAND_BROADER_OUTPUT_PREFIX)

rebuild-query-expand-broader-family:
	@test -n "$(QUERY_EXPAND_BROADER_ANCHOR)" || (echo "set QUERY_EXPAND_BROADER_ANCHOR=<bundle-label-or-dir>" && exit 1)
	@test -n "$(QUERY_EXPAND_BROADER_PRIOR_FAMILY)" || (echo "set QUERY_EXPAND_BROADER_PRIOR_FAMILY=/tmp/...family.json" && exit 1)
	@test -n "$(QUERY_EXPAND_BROADER_OUTPUT_PREFIX)" || (echo "set QUERY_EXPAND_BROADER_OUTPUT_PREFIX=/tmp/sq-..." && exit 1)
	python3 scripts/rebuild_query_expand_broader_family_reports.py \
		$(QUERY_EXPAND_BROADER_ANCHOR) \
		$(QUERY_EXPAND_BROADER_PRIOR_FAMILY) \
		$(QUERY_EXPAND_BROADER_OUTPUT_PREFIX)

bench:
	cargo bench -p smart-query-core --bench fixture_retrieval -- $(BENCH_FILTER) --noplot

bench-watch:
	@for filter in $(BENCH_WATCH_FILTERS); do \
		$(MAKE) bench BENCH_FILTER="$$filter" || exit $$?; \
	done

check: fmt-check clippy test
