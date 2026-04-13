QMD_TEST_FILTER ?=
BENCH_FILTER ?=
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

bench:
	cargo bench -p smart-query-core --bench fixture_retrieval -- $(BENCH_FILTER) --noplot

bench-watch:
	@for filter in $(BENCH_WATCH_FILTERS); do \
		$(MAKE) bench BENCH_FILTER="$$filter" || exit $$?; \
	done

check: fmt-check clippy test
