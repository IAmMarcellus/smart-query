QMD_TEST_FILTER ?=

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
	cargo bench -p smart-query-core --bench fixture_retrieval -- --noplot

check: fmt-check clippy test
