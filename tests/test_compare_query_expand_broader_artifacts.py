import contextlib
import importlib.util
import io
import json
import pathlib
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock


MODULE_PATH = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "compare_query_expand_broader_artifacts.py"
SPEC = importlib.util.spec_from_file_location("compare_query_expand_broader_artifacts", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


class SummarizeRelationFamilyTests(unittest.TestCase):
    def test_reports_shared_diff_family_when_all_runs_match_same_way(self) -> None:
        summary = MODULE.summarize_relation_family(
            [
                {
                    "run_label": "run-1",
                    "canonical_pre_vector_index_semantics_relation": "different",
                    "canonical_pre_vector_index_semantics_diff_paths": ["active_rowid_signature", "active_rowid_vector_signature"],
                },
                {
                    "run_label": "run-2",
                    "canonical_pre_vector_index_semantics_relation": "different",
                    "canonical_pre_vector_index_semantics_diff_paths": ["active_rowid_signature", "active_rowid_vector_signature"],
                },
            ],
            relation_key="canonical_pre_vector_index_semantics_relation",
            diff_paths_key="canonical_pre_vector_index_semantics_diff_paths",
        )

        self.assertFalse(summary["exact_match_present"])
        self.assertTrue(summary["all_runs_share_same_relation"])
        self.assertTrue(summary["all_runs_share_same_diff_paths"])
        self.assertEqual(summary["relation_groups"], {"different": ["run-1", "run-2"]})
        self.assertEqual(
            summary["diff_path_families"],
            [
                {
                    "run_labels": ["run-1", "run-2"],
                    "diff_paths": ["active_rowid_signature", "active_rowid_vector_signature"],
                    "relation_values": ["different"],
                }
            ],
        )

    def test_prefers_exact_match_when_one_run_matches(self) -> None:
        summary = MODULE.summarize_relation_family(
            [
                {
                    "run_label": "run-1",
                    "canonical_post_vector_index_semantics_relation": "different",
                    "canonical_post_vector_index_semantics_diff_paths": ["active_rowid_signature"],
                },
                {
                    "run_label": "run-2",
                    "canonical_post_vector_index_semantics_relation": "same",
                    "canonical_post_vector_index_semantics_diff_paths": [],
                },
            ],
            relation_key="canonical_post_vector_index_semantics_relation",
            diff_paths_key="canonical_post_vector_index_semantics_diff_paths",
        )

        self.assertTrue(summary["exact_match_present"])
        self.assertEqual(summary["exact_match_labels"], ["run-2"])
        self.assertEqual(
            summary["best_match"],
            {
                "run_label": "run-2",
                "relation": "same",
                "diff_paths": [],
                "diff_path_count": 0,
            },
        )
        self.assertFalse(summary["all_runs_share_same_relation"])
        self.assertFalse(summary["all_runs_share_same_diff_paths"])


class SplitBundleInputCompatibilityTests(unittest.TestCase):
    def test_expands_parent_root_and_filters_incompatible_children(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            compatible = root / "compatible-bundle"
            incompatible = root / "legacy-bundle"
            compatible.joinpath("qmd-state-after-embed-before-query").mkdir(parents=True)
            compatible.joinpath("qmd-state-after-default-query").mkdir(parents=True)
            incompatible.mkdir(parents=True)

            compatible.joinpath("summary.json").write_text("{}", encoding="utf-8")
            compatible.joinpath("qmd-state-after-embed-before-query", "summary.json").write_text("{}", encoding="utf-8")
            compatible.joinpath("qmd-state-after-default-query", "summary.json").write_text("{}", encoding="utf-8")
            incompatible.joinpath("summary.json").write_text("{}", encoding="utf-8")

            summary = MODULE.summarize_multi_split_bundle_input_compatibility([root])

        self.assertEqual(summary["input_path_count"], 1)
        self.assertEqual(summary["provided_bundle_count"], 2)
        self.assertEqual(summary["compatible_bundle_count"], 1)
        self.assertEqual(summary["incompatible_bundle_count"], 1)
        self.assertEqual(
            summary["compatible_bundle_dirs"],
            [str(compatible.resolve(strict=False))],
        )
        self.assertEqual(
            summary["bundle_summaries"][0]["source_kind"],
            "expanded-root",
        )
        self.assertEqual(
            summary["bundle_summaries"][0]["discovered_from"],
            str(root.resolve(strict=False)),
        )
        self.assertEqual(
            summary["incompatible_bundle_summaries"][0]["missing_paths"],
            [
                "qmd-state-after-embed-before-query/summary.json",
                "qmd-state-after-default-query/summary.json",
            ],
        )

    def test_deduplicates_direct_bundle_and_parent_root_discovery(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            compatible = root / "compatible-bundle"
            compatible.joinpath("qmd-state-after-embed-before-query").mkdir(parents=True)
            compatible.joinpath("qmd-state-after-default-query").mkdir(parents=True)
            compatible.joinpath("summary.json").write_text("{}", encoding="utf-8")
            compatible.joinpath("qmd-state-after-embed-before-query", "summary.json").write_text("{}", encoding="utf-8")
            compatible.joinpath("qmd-state-after-default-query", "summary.json").write_text("{}", encoding="utf-8")

            summary = MODULE.summarize_multi_split_bundle_input_compatibility([root, compatible])

        self.assertEqual(summary["input_path_count"], 2)
        self.assertEqual(summary["provided_bundle_count"], 1)
        self.assertEqual(summary["compatible_bundle_count"], 1)
        self.assertEqual(
            summary["compatible_bundle_dirs"],
            [str(compatible.resolve(strict=False))],
        )

    def test_render_summary_reports_skipped_legacy_bundle_origin(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "maintained_report_dir": "/tmp/maintained",
                "bundle_labels": ["compatible-bundle"],
                "input_split_bundle_compatibility": {
                    "compatible_bundle_count": 1,
                    "provided_bundle_count": 2,
                    "incompatible_bundle_summaries": [
                        {
                            "bundle_label": "legacy-bundle",
                            "discovered_from": "/tmp/bundle-root",
                            "missing_paths": [
                                "qmd-state-after-embed-before-query/summary.json",
                                "qmd-state-after-default-query/summary.json",
                            ],
                        }
                    ],
                },
            }
        )

        self.assertIn(
            "input split bundles: using 1/2 bundles with the required qmd-state snapshot layout",
            rendered,
        )
        self.assertIn(
            "legacy-bundle (from /tmp/bundle-root) missing qmd-state-after-embed-before-query/summary.json, qmd-state-after-default-query/summary.json",
            rendered,
        )

    def test_summarize_multi_split_bundle_input_compatibility_tracks_command_capture_subset(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)

            modern = root / "modern-bundle"
            modern.joinpath("qmd-state-after-embed-before-query").mkdir(parents=True)
            modern.joinpath("qmd-state-after-default-query").mkdir(parents=True)
            modern.joinpath("qmd").mkdir(parents=True)
            modern.joinpath("qmd-after-llm-cache-reset").mkdir(parents=True)
            modern.joinpath("summary.json").write_text("{}", encoding="utf-8")
            modern.joinpath("qmd-state-after-embed-before-query", "summary.json").write_text("{}", encoding="utf-8")
            modern.joinpath("qmd-state-after-default-query", "summary.json").write_text("{}", encoding="utf-8")
            modern.joinpath("qmd", "summary.json").write_text("{}", encoding="utf-8")
            modern.joinpath("qmd-after-llm-cache-reset", "summary.json").write_text("{}", encoding="utf-8")

            legacy = root / "legacy-compatible-bundle"
            legacy.joinpath("qmd-state-after-embed-before-query").mkdir(parents=True)
            legacy.joinpath("qmd-state-after-default-query").mkdir(parents=True)
            legacy.joinpath("summary.json").write_text("{}", encoding="utf-8")
            legacy.joinpath("qmd-state-after-embed-before-query", "summary.json").write_text("{}", encoding="utf-8")
            legacy.joinpath("qmd-state-after-default-query", "summary.json").write_text("{}", encoding="utf-8")

            summary = MODULE.summarize_multi_split_bundle_input_compatibility([root])

        self.assertEqual(summary["compatible_bundle_count"], 2)
        self.assertEqual(summary["command_capture_compatible_bundle_count"], 1)
        self.assertEqual(summary["command_capture_incompatible_bundle_count"], 1)
        self.assertEqual(
            summary["command_capture_compatible_bundle_dirs"],
            [str(modern.resolve(strict=False))],
        )
        self.assertEqual(
            summary["command_capture_incompatible_bundle_summaries"][0]["bundle_label"],
            "legacy-compatible-bundle",
        )
        self.assertEqual(
            summary["command_capture_incompatible_bundle_summaries"][0]["missing_command_capture_paths"],
            ["qmd/summary.json", "qmd-after-llm-cache-reset/summary.json"],
        )

    def test_render_summary_reports_command_capture_subset_and_skipped_legacy_compatible_bundles(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "maintained_report_dir": "/tmp/maintained",
                "bundle_labels": ["modern-bundle"],
                "input_split_bundle_compatibility": {
                    "compatible_bundle_count": 2,
                    "provided_bundle_count": 3,
                    "command_capture_compatible_bundle_count": 1,
                    "selection_mode": "prefer-command-capture-compatible",
                    "incompatible_bundle_summaries": [
                        {
                            "bundle_label": "too-old-bundle",
                            "discovered_from": "/tmp/bundle-root",
                            "missing_paths": [
                                "qmd-state-after-embed-before-query/summary.json",
                                "qmd-state-after-default-query/summary.json",
                            ],
                        }
                    ],
                    "command_capture_incompatible_bundle_summaries": [
                        {
                            "bundle_label": "legacy-compatible-bundle",
                            "discovered_from": "/tmp/bundle-root",
                            "missing_command_capture_paths": [
                                "qmd/summary.json",
                                "qmd-after-llm-cache-reset/summary.json",
                            ],
                        }
                    ],
                },
            }
        )

        self.assertIn(
            "selected command-capture-compatible subset: 1/2 compatible bundles",
            rendered,
        )
        self.assertIn(
            "legacy-compatible-bundle (from /tmp/bundle-root) missing qmd/summary.json, qmd-after-llm-cache-reset/summary.json",
            rendered,
        )

    def test_render_summary_reports_required_command_capture_subset(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "maintained_report_dir": "/tmp/maintained",
                "bundle_labels": ["modern-bundle"],
                "input_split_bundle_compatibility": {
                    "compatible_bundle_count": 2,
                    "provided_bundle_count": 2,
                    "command_capture_compatible_bundle_count": 1,
                    "selection_mode": "require-command-capture-compatible",
                    "requested_selection_mode": "require-command-capture-compatible",
                    "command_capture_incompatible_bundle_summaries": [
                        {
                            "bundle_label": "legacy-compatible-bundle",
                            "discovered_from": "/tmp/bundle-root",
                            "missing_command_capture_paths": [
                                "qmd/summary.json",
                                "qmd-after-llm-cache-reset/summary.json",
                            ],
                        }
                    ],
                },
            }
        )

        self.assertIn(
            "required command-capture-compatible subset: 1/2 compatible bundles matched",
            rendered,
        )
        self.assertIn(
            "legacy-compatible-bundle (from /tmp/bundle-root) missing qmd/summary.json, qmd-after-llm-cache-reset/summary.json",
            rendered,
        )

    def test_render_summary_reports_command_capture_subset_fallback_when_requested_subset_is_unavailable(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "maintained_report_dir": "/tmp/maintained",
                "bundle_labels": ["legacy-compatible-bundle-a", "legacy-compatible-bundle-b"],
                "input_split_bundle_compatibility": {
                    "compatible_bundle_count": 2,
                    "provided_bundle_count": 2,
                    "command_capture_compatible_bundle_count": 0,
                    "requested_selection_mode": "prefer-command-capture-compatible",
                    "selection_mode": "required-layout",
                    "selection_fallback_reason": "no-command-capture-compatible-bundles",
                    "command_capture_incompatible_bundle_summaries": [
                        {
                            "bundle_label": "legacy-compatible-bundle-a",
                            "discovered_from": "/tmp/bundle-root",
                            "missing_command_capture_paths": [
                                "qmd/summary.json",
                                "qmd-after-llm-cache-reset/summary.json",
                            ],
                        },
                        {
                            "bundle_label": "legacy-compatible-bundle-b",
                            "discovered_from": "/tmp/bundle-root",
                            "missing_command_capture_paths": [
                                "qmd/summary.json",
                                "qmd-after-llm-cache-reset/summary.json",
                            ],
                        },
                    ],
                },
            }
        )

        self.assertIn(
            "requested command-capture-compatible subset unavailable: 0/2 compatible bundles matched; kept all compatible bundles",
            rendered,
        )
        self.assertIn(
            "command-capture-legacy compatible bundles kept in fallback set: legacy-compatible-bundle-a (from /tmp/bundle-root) missing qmd/summary.json, qmd-after-llm-cache-reset/summary.json; legacy-compatible-bundle-b (from /tmp/bundle-root) missing qmd/summary.json, qmd-after-llm-cache-reset/summary.json",
            rendered,
        )

    def test_render_summary_reports_surface_counts(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "maintained_report_dir": "/tmp/maintained",
                "bundle_labels": ["split-a", "split-b"],
                "tracked_surface_count": 9,
                "stable_surface_count": 0,
                "varying_surface_count": 9,
                "stable_surfaces": [],
                "varying_surfaces": ["default order", "request query #2"],
                "varying_surface_summaries": [
                    {
                        "surface_key": "default_order",
                        "label": "default order",
                        "state_count": 3,
                        "bundle_fanout_counts": [4, 3, 2],
                        "dominant_state_label_preview": "exact maintained default :: epsilon.md, beta.md, zeta.md",
                        "dominant_state_bundle_count": 4,
                        "top_state_bundle_count": 4,
                        "top_state_tie_count": 1,
                    },
                    {
                        "surface_key": "query_document_second_query",
                        "label": "request query #2",
                        "state_count": 2,
                        "bundle_fanout_counts": [5, 5],
                        "dominant_state_label_preview": None,
                        "dominant_state_bundle_count": 0,
                        "top_state_bundle_count": 5,
                        "top_state_tie_count": 2,
                    },
                ],
            }
        )

        self.assertIn("stable surfaces (0/9): <none>", rendered)
        self.assertIn(
            "varying surfaces (9/9): default order (3 states; bundle fanout 4/3/2; dominant state exact maintained default :: epsilon.md, beta.md, zeta.md [4 bundles]), request query #2 (2 states; bundle fanout 5/5; top tie 2 states [5 bundles each])",
            rendered,
        )

    def test_main_prefers_command_capture_subset_for_multi_bundle_summary(self) -> None:
        compatibility = {
            "compatible_bundle_dirs": [
                "/tmp/legacy-compatible-bundle",
                "/tmp/modern-bundle-a",
                "/tmp/modern-bundle-b",
            ],
            "command_capture_compatible_bundle_dirs": [
                "/tmp/modern-bundle-a",
                "/tmp/modern-bundle-b",
            ],
            "compatible_bundle_count": 3,
            "provided_bundle_count": 3,
            "incompatible_bundle_summaries": [],
            "command_capture_incompatible_bundle_summaries": [
                {
                    "bundle_label": "legacy-compatible-bundle",
                    "missing_command_capture_paths": [
                        "qmd/summary.json",
                        "qmd-after-llm-cache-reset/summary.json",
                    ],
                }
            ],
        }

        with mock.patch.object(MODULE, "summarize_multi_split_bundle_input_compatibility", return_value=compatibility), \
             mock.patch.object(MODULE, "build_report", side_effect=lambda maintained, split: {"bundle": split.name}), \
             mock.patch.object(MODULE, "summarize_split_bundle_branch_selector_reports", side_effect=lambda reports: {"bundle_labels": [report["bundle"] for report in reports]}), \
             mock.patch.object(MODULE, "render_split_bundle_branch_selector_summary", return_value="ok") as render_summary:
            stdout = io.StringIO()
            with mock.patch.object(
                sys,
                "argv",
                [
                    "compare_query_expand_broader_artifacts.py",
                    "/tmp/maintained",
                    "/tmp/root",
                    "--prefer-command-capture-compatible",
                ],
            ):
                with contextlib.redirect_stdout(stdout):
                    exit_code = MODULE.main()

        self.assertEqual(exit_code, 0)
        rendered_summary = render_summary.call_args.args[0]
        self.assertEqual(rendered_summary["bundle_labels"], ["modern-bundle-a", "modern-bundle-b"])
        self.assertEqual(
            rendered_summary["input_split_bundle_compatibility"]["selection_mode"],
            "prefer-command-capture-compatible",
        )

    def test_main_requires_command_capture_subset_for_multi_bundle_summary(self) -> None:
        compatibility = {
            "compatible_bundle_dirs": [
                "/tmp/legacy-compatible-bundle",
                "/tmp/modern-bundle-a",
                "/tmp/modern-bundle-b",
            ],
            "command_capture_compatible_bundle_dirs": [
                "/tmp/modern-bundle-a",
                "/tmp/modern-bundle-b",
            ],
            "compatible_bundle_count": 3,
            "provided_bundle_count": 3,
            "incompatible_bundle_summaries": [],
            "command_capture_incompatible_bundle_summaries": [
                {
                    "bundle_label": "legacy-compatible-bundle",
                    "missing_command_capture_paths": [
                        "qmd/summary.json",
                        "qmd-after-llm-cache-reset/summary.json",
                    ],
                }
            ],
        }

        with mock.patch.object(MODULE, "summarize_multi_split_bundle_input_compatibility", return_value=compatibility), \
             mock.patch.object(MODULE, "build_report", side_effect=lambda maintained, split: {"bundle": split.name}), \
             mock.patch.object(MODULE, "summarize_split_bundle_branch_selector_reports", side_effect=lambda reports: {"bundle_labels": [report["bundle"] for report in reports]}), \
             mock.patch.object(MODULE, "render_split_bundle_branch_selector_summary", return_value="ok") as render_summary:
            stdout = io.StringIO()
            with mock.patch.object(
                sys,
                "argv",
                [
                    "compare_query_expand_broader_artifacts.py",
                    "/tmp/maintained",
                    "/tmp/root",
                    "--require-command-capture-compatible",
                ],
            ):
                with contextlib.redirect_stdout(stdout):
                    exit_code = MODULE.main()

        self.assertEqual(exit_code, 0)
        rendered_summary = render_summary.call_args.args[0]
        self.assertEqual(rendered_summary["bundle_labels"], ["modern-bundle-a", "modern-bundle-b"])
        self.assertEqual(
            rendered_summary["input_split_bundle_compatibility"]["selection_mode"],
            "require-command-capture-compatible",
        )
        self.assertEqual(
            rendered_summary["input_split_bundle_compatibility"]["requested_selection_mode"],
            "require-command-capture-compatible",
        )

    def test_main_falls_back_to_all_compatible_bundles_when_requested_command_capture_subset_is_unavailable(self) -> None:
        compatibility = {
            "compatible_bundle_dirs": [
                "/tmp/legacy-compatible-bundle-a",
                "/tmp/legacy-compatible-bundle-b",
            ],
            "command_capture_compatible_bundle_dirs": [],
            "compatible_bundle_count": 2,
            "provided_bundle_count": 2,
            "incompatible_bundle_summaries": [],
            "command_capture_incompatible_bundle_summaries": [
                {
                    "bundle_label": "legacy-compatible-bundle-a",
                    "missing_command_capture_paths": [
                        "qmd/summary.json",
                        "qmd-after-llm-cache-reset/summary.json",
                    ],
                },
                {
                    "bundle_label": "legacy-compatible-bundle-b",
                    "missing_command_capture_paths": [
                        "qmd/summary.json",
                        "qmd-after-llm-cache-reset/summary.json",
                    ],
                },
            ],
        }

        with mock.patch.object(MODULE, "summarize_multi_split_bundle_input_compatibility", return_value=compatibility), \
             mock.patch.object(MODULE, "build_report", side_effect=lambda maintained, split: {"bundle": split.name}), \
             mock.patch.object(MODULE, "summarize_split_bundle_branch_selector_reports", side_effect=lambda reports: {"bundle_labels": [report["bundle"] for report in reports]}), \
             mock.patch.object(MODULE, "render_split_bundle_branch_selector_summary", return_value="ok") as render_summary:
            stdout = io.StringIO()
            with mock.patch.object(
                sys,
                "argv",
                [
                    "compare_query_expand_broader_artifacts.py",
                    "/tmp/maintained",
                    "/tmp/root",
                    "--prefer-command-capture-compatible",
                ],
            ):
                with contextlib.redirect_stdout(stdout):
                    exit_code = MODULE.main()

        self.assertEqual(exit_code, 0)
        rendered_summary = render_summary.call_args.args[0]
        self.assertEqual(
            rendered_summary["bundle_labels"],
            ["legacy-compatible-bundle-a", "legacy-compatible-bundle-b"],
        )
        self.assertEqual(
            rendered_summary["input_split_bundle_compatibility"]["requested_selection_mode"],
            "prefer-command-capture-compatible",
        )
        self.assertEqual(
            rendered_summary["input_split_bundle_compatibility"]["selection_mode"],
            "required-layout",
        )
        self.assertEqual(
            rendered_summary["input_split_bundle_compatibility"]["selection_fallback_reason"],
            "no-command-capture-compatible-bundles",
        )

    def test_main_errors_when_required_command_capture_subset_is_unavailable(self) -> None:
        compatibility = {
            "compatible_bundle_dirs": [
                "/tmp/legacy-compatible-bundle-a",
                "/tmp/legacy-compatible-bundle-b",
            ],
            "command_capture_compatible_bundle_dirs": [],
            "compatible_bundle_count": 2,
            "provided_bundle_count": 2,
            "required_command_capture_paths": [
                "qmd/summary.json",
                "qmd-after-llm-cache-reset/summary.json",
            ],
            "incompatible_bundle_summaries": [],
            "command_capture_incompatible_bundle_summaries": [
                {
                    "bundle_label": "legacy-compatible-bundle-a",
                    "discovered_from": "/tmp/bundle-root",
                    "missing_command_capture_paths": [
                        "qmd/summary.json",
                        "qmd-after-llm-cache-reset/summary.json",
                    ],
                },
                {
                    "bundle_label": "legacy-compatible-bundle-b",
                    "discovered_from": "/tmp/bundle-root",
                    "missing_command_capture_paths": [
                        "qmd/summary.json",
                        "qmd-after-llm-cache-reset/summary.json",
                    ],
                },
            ],
        }

        with mock.patch.object(MODULE, "summarize_multi_split_bundle_input_compatibility", return_value=compatibility):
            stderr = io.StringIO()
            with mock.patch.object(
                sys,
                "argv",
                [
                    "compare_query_expand_broader_artifacts.py",
                    "/tmp/maintained",
                    "/tmp/root",
                    "--require-command-capture-compatible",
                ],
            ):
                with contextlib.redirect_stderr(stderr):
                    with self.assertRaises(SystemExit) as raised:
                        MODULE.main()

        self.assertEqual(raised.exception.code, 2)
        error_output = stderr.getvalue()
        self.assertIn(
            "requested command-capture-compatible bundle subset, but none of the 2 layout-compatible bundles carried the required command-capture artifacts",
            error_output,
        )
        self.assertIn(
            "qmd/summary.json, qmd-after-llm-cache-reset/summary.json",
            error_output,
        )
        self.assertIn(
            "legacy-compatible-bundle-a (from /tmp/bundle-root) missing qmd/summary.json, qmd-after-llm-cache-reset/summary.json",
            error_output,
        )

    def test_main_errors_with_skipped_bundle_details_when_only_incompatible_inputs_found(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            maintained = root / "maintained-report"
            incompatible = root / "legacy-bundle"
            maintained.mkdir()
            incompatible.mkdir()
            incompatible.joinpath("summary.json").write_text("{}", encoding="utf-8")

            stderr = io.StringIO()
            with mock.patch.object(
                sys,
                "argv",
                ["compare_query_expand_broader_artifacts.py", str(maintained), str(root)],
            ):
                with contextlib.redirect_stderr(stderr):
                    with self.assertRaises(SystemExit) as raised:
                        MODULE.main()

        self.assertEqual(raised.exception.code, 2)
        error_output = stderr.getvalue()
        self.assertIn(
            "none of the provided split bundle dirs include the required multi-bundle qmd-state snapshot layout",
            error_output,
        )
        self.assertIn(
            "legacy-bundle (from",
            error_output,
        )
        self.assertIn(
            "qmd-state-after-embed-before-query/summary.json, qmd-state-after-default-query/summary.json",
            error_output,
        )


class SemanticCommandContextTests(unittest.TestCase):
    class _DummySnapshot:
        def __init__(self, *, models_target: str | None = None) -> None:
            self._models_target = models_target

        def canonicalize_text(self, text: str) -> str:
            return text

        def canonicalize_value(self, value):
            if isinstance(value, str):
                return self.canonicalize_text(value)
            if isinstance(value, list):
                return [self.canonicalize_value(item) for item in value]
            if isinstance(value, dict):
                return {
                    self.canonicalize_text(str(key)): self.canonicalize_value(item)
                    for key, item in value.items()
                }
            return value

        def canonical_models_summary(self) -> dict[str, str]:
            if self._models_target is None:
                return {}
            return {"target": self._models_target}

    def test_shared_models_source_falls_back_to_models_target(self) -> None:
        snapshot = self._DummySnapshot(models_target="/home/test/.cache/qmd/models")
        normalized = MODULE.semantic_command_context(
            snapshot,
            {
                "command_argv": ["qmd", "query", "expand: retrieval"],
                "qmd_env": {
                    "home": "/tmp/qmd-home",
                    "shared_models_source": None,
                },
            },
        )

        self.assertEqual(
            normalized["qmd_env"],
            {
                "home": "/tmp/qmd-home",
                "shared_models_source": "/home/test/.cache/qmd/models",
            },
        )

    def test_shared_models_source_uses_models_target_semantically_when_present(self) -> None:
        snapshot = self._DummySnapshot(models_target="/home/test/.cache/qmd/models")
        normalized = MODULE.semantic_command_context(
            snapshot,
            {
                "command_argv": ["qmd", "query", "expand: retrieval"],
                "qmd_env": {
                    "home": "/tmp/qmd-home",
                    "shared_models_source": "/other/captured/path",
                },
            },
        )

        self.assertEqual(normalized["qmd_env"]["shared_models_source"], "/home/test/.cache/qmd/models")
    def test_canonical_command_context_canonicalizes_nested_command_binary_fields(self) -> None:
        snapshot = self._DummySnapshot()
        normalized = MODULE.canonical_command_context(
            snapshot,
            {
                "command_argv": ["qmd", "query"],
                "command_binary": {
                    "resolved_path": "/tmp/qmd",
                    "launcher_targets": [
                        {
                            "path": "/tmp/qmd.js",
                            "source": "exec:2:1",
                        }
                    ],
                },
            },
        )

        self.assertEqual(
            normalized["command_binary"]["launcher_targets"],
            [{"path": "/tmp/qmd.js", "source": "exec:2:1"}],
        )

    def test_maintained_and_split_command_contexts_match_once_models_target_is_applied(self) -> None:
        snapshot = self._DummySnapshot(models_target="/home/test/.cache/qmd/models")
        maintained = MODULE.semantic_command_context(
            snapshot,
            {
                "command_argv": ["qmd", "query", "expand: retrieval", "--collection", "sq-fixtures", "--json"],
                "invocation_cwd": "/tmp/maintained-workdir",
                "qmd_env": {
                    "home": "/tmp/maintained-workdir/qmd-home",
                    "xdg_cache_home": "/tmp/maintained-workdir/qmd-home/.cache",
                    "xdg_config_home": "/tmp/maintained-workdir/qmd-home/.config",
                    "xdg_data_home": "/tmp/maintained-workdir/qmd-home/.local/share",
                    "xdg_state_home": "/tmp/maintained-workdir/qmd-home/.local/state",
                    "shared_models_source": None,
                },
            },
        )
        split = MODULE.semantic_command_context(
            snapshot,
            {
                "command_argv": ["qmd", "query", "expand: retrieval", "--collection", "sq-fixtures", "--json"],
                "invocation_cwd": "/tmp/maintained-workdir",
                "qmd_env": {
                    "home": "/tmp/maintained-workdir/qmd-home",
                    "xdg_cache_home": "/tmp/maintained-workdir/qmd-home/.cache",
                    "xdg_config_home": "/tmp/maintained-workdir/qmd-home/.config",
                    "xdg_data_home": "/tmp/maintained-workdir/qmd-home/.local/share",
                    "xdg_state_home": "/tmp/maintained-workdir/qmd-home/.local/state",
                    "shared_models_source": "/captured/from/split/harness",
                },
            },
        )

        self.assertEqual(MODULE.relation(maintained, split), "same")
        self.assertEqual(MODULE.differing_value_paths(maintained, split), [])

    def test_shared_models_env_presence_remains_semantic_difference(self) -> None:
        snapshot = self._DummySnapshot(models_target="/home/test/.cache/qmd/models")
        maintained = MODULE.semantic_command_context(
            snapshot,
            {
                "command_argv": ["qmd", "query", "expand: retrieval", "--collection", "sq-fixtures", "--json"],
                "qmd_env": {
                    "home": "/tmp/maintained-workdir/qmd-home",
                    "shared_models_source": "/home/test/.cache/qmd/models",
                    "shared_models_env": "/home/test/.cache/qmd/models",
                },
            },
        )
        split = MODULE.semantic_command_context(
            snapshot,
            {
                "command_argv": ["qmd", "query", "expand: retrieval", "--collection", "sq-fixtures", "--json"],
                "qmd_env": {
                    "home": "/tmp/maintained-workdir/qmd-home",
                    "shared_models_source": "/home/test/.cache/qmd/models",
                },
            },
        )

        self.assertEqual(MODULE.relation(maintained, split), "different")
        self.assertEqual(
            MODULE.differing_value_paths(maintained, split),
            ["qmd_env.shared_models_env"],
        )

    def test_semantic_command_context_ignores_launcher_targets_capture_asymmetry(self) -> None:
        snapshot = self._DummySnapshot(models_target="/home/test/.cache/qmd/models")
        maintained = MODULE.semantic_command_context(
            snapshot,
            {
                "command_argv": ["qmd", "query", "expand: retrieval"],
                "command_binary": {
                    "program": "qmd",
                    "resolved_path": "/home/test/.local/bin/qmd",
                    "sha256": "wrapper-sha",
                },
            },
        )
        split = MODULE.semantic_command_context(
            snapshot,
            {
                "command_argv": ["qmd", "query", "expand: retrieval"],
                "command_binary": {
                    "program": "qmd",
                    "resolved_path": "/home/test/.local/bin/qmd",
                    "sha256": "wrapper-sha",
                    "launcher_targets": [
                        {
                            "path": "/home/test/.bun/install/global/node_modules/@tobilu/qmd/dist/cli/qmd.js",
                            "sha256": "launcher-sha",
                            "source": "exec:2:1",
                        }
                    ],
                },
            },
        )

        self.assertEqual(MODULE.relation(maintained, split), "same")
        self.assertEqual(MODULE.differing_value_paths(maintained, split), [])

    def test_semantic_command_context_extracts_run_qmd_isolated_wrapper(self) -> None:
        snapshot = self._DummySnapshot()

        normalized = MODULE.semantic_command_context(
            snapshot,
            {
                "command_argv_raw": [
                    "run_qmd_isolated",
                    "/tmp/qmd-run",
                    "qmd",
                    "query",
                    "expand: retrieval",
                    "--json",
                ],
                "command_argv_effective": ["qmd", "query", "expand: retrieval", "--json"],
            },
        )

        self.assertEqual(
            normalized["invocation_wrapper"],
            {
                "kind": "run_qmd_isolated",
                "wrapper_program": "run_qmd_isolated",
                "wrapped_program": "qmd",
            },
        )

    def test_semantic_command_context_extracts_env_wrapper_assignment_keys(self) -> None:
        snapshot = self._DummySnapshot()
        raw_argv = [
            "env",
            "HOME=/tmp/qmd-home",
            "PWD=/tmp/qmd-run",
            "XDG_CACHE_HOME=/tmp/qmd-home/.cache",
            "qmd",
            "query",
            "expand: retrieval",
            "--json",
        ]

        normalized = MODULE.semantic_command_context(
            snapshot,
            {
                "command_argv_raw": raw_argv,
                "command_argv_effective": raw_argv,
            },
        )

        self.assertEqual(
            normalized["invocation_wrapper"],
            {
                "kind": "env",
                "wrapper_program": "env",
                "wrapped_program": "qmd",
                "assignment_keys": ["HOME", "PWD", "XDG_CACHE_HOME"],
            },
        )

    def test_first_non_assignment_program_handles_direct_and_wrapped_argv(self) -> None:
        self.assertEqual(
            MODULE.first_non_assignment_program(["qmd", "query", "expand: retrieval"]),
            "qmd",
        )
        self.assertEqual(
            MODULE.first_non_assignment_program(["env", "HOME=/tmp/qmd-home", "qmd", "query"]),
            "qmd",
        )
        self.assertEqual(
            MODULE.first_non_assignment_program(["run_qmd_isolated", "/tmp/qmd-run", "qmd", "query"]),
            "qmd",
        )


class WorkspaceManifestSnapshotTests(unittest.TestCase):
    def test_canonical_workspace_manifest_content_prefers_normalized_hashes(self) -> None:
        snapshot = MODULE.Snapshot(
            source="split",
            label="split",
            phase="after-embed-before-query",
            summary_path=pathlib.Path("/tmp/summary.json"),
            summary={
                "workspace_manifest": [
                    {"path": "state", "type": "dir"},
                    {
                        "path": "state/collections.json",
                        "type": "file",
                        "size": 123,
                        "raw_sha256": "raw-digest",
                        "normalized_sha256": "normalized-digest",
                    },
                ]
            },
            raw_config_text=None,
            parsed_config=None,
            normalized_parsed_config=None,
            store_config_rows=[],
            store_collections_rows=[],
            llm_cache_rows=[],
            table_rows={},
            vector_index_semantics=None,
            collection_name="sq-fixtures-side-by-side-1",
            workspace_root="/tmp/workdir",
            qmd_home="/tmp/workdir/qmd-home",
        )

        self.assertEqual(
            snapshot.canonical_workspace_manifest_structure(),
            [
                {"kind": "dir", "path": "state"},
                {"kind": "file", "path": "state/collections.json"},
            ],
        )
        self.assertEqual(
            snapshot.canonical_workspace_manifest_content(),
            [
                {"kind": "dir", "path": "state"},
                {
                    "kind": "file",
                    "path": "state/collections.json",
                    "content_digest": "normalized-digest",
                    "size_bytes": 123,
                },
            ],
        )


class CanonicalWorkspaceSummaryTests(unittest.TestCase):
    _DummySnapshot = SemanticCommandContextTests._DummySnapshot

    def test_preserves_qmd_pwd_field(self) -> None:
        snapshot = MODULE.Snapshot(
            source="split",
            label="run-1",
            phase="post",
            summary_path=pathlib.Path("/tmp/summary.json"),
            summary={
                "workspace": {
                    "workspace_root": "/tmp/run-1",
                    "collection_name": "sq-fixtures",
                    "collection_uri_prefix": "qmd://sq-fixtures",
                    "qmd_env": {
                        "home": "/tmp/run-1/qmd-home",
                        "pwd": "/tmp/run-1",
                    },
                }
            },
            raw_config_text=None,
            parsed_config=None,
            normalized_parsed_config=None,
            store_config_rows=[],
            store_collections_rows=[],
            llm_cache_rows=[],
            table_rows={},
            vector_index_semantics=None,
            collection_name="sq-fixtures",
            workspace_root="/tmp/run-1",
            qmd_home="/tmp/run-1/qmd-home",
        )

        self.assertEqual(
            snapshot.canonical_workspace_summary()["qmd_env"],
            {
                "home": "<qmd-home>",
                "pwd": "<root>",
            },
        )

    def test_semantic_command_context_normalizes_package_dependency_manifest_noise(self) -> None:
        snapshot = self._DummySnapshot(models_target="/home/test/.cache/qmd/models")
        maintained = MODULE.semantic_command_context(
            snapshot,
            {
                "command_argv": ["qmd", "query", "expand: retrieval"],
                "command_binary": {
                    "program": "qmd",
                    "resolved_path": "/home/test/.local/bin/qmd",
                    "sha256": "wrapper-sha",
                    "package_roots": [
                        {
                            "root_path": "/home/test/.bun/install/global/node_modules/@tobilu/qmd",
                            "canonical_root_path": "/home/test/.bun/install/global/node_modules/@tobilu/qmd",
                            "package_name": "@tobilu/qmd",
                            "package_version": "2.1.0",
                            "package_json_sha256": "qmd-package-json",
                            "manifest_signature": "maintained-root-manifest",
                            "manifest": [
                                {"path": "README.md", "kind": "file", "sha256": "readme-a"},
                                {"path": "bin/qmd", "kind": "file", "sha256": "bin-shared"},
                                {"path": "dist/cli/qmd.js", "kind": "file", "sha256": "cli-shared"},
                            ],
                            "dependency_packages": [
                                {
                                    "dependency_name": "node-llama-cpp",
                                    "dependency_group": "dependencies",
                                    "requested_version": "3.18.1",
                                    "resolved": True,
                                    "root_path": "/home/test/.bun/install/global/node_modules/node-llama-cpp",
                                    "canonical_root_path": "/home/test/.bun/install/global/node_modules/node-llama-cpp",
                                    "package_name": "node-llama-cpp",
                                    "package_version": "3.18.1",
                                    "package_json_sha256": "node-llama-package-json",
                                    "manifest_signature": "maintained-dependency-manifest",
                                    "manifest_preview_paths": ["dist/index.js"],
                                }
                            ],
                        }
                    ],
                },
            },
        )
        split = MODULE.semantic_command_context(
            snapshot,
            {
                "command_argv": ["qmd", "query", "expand: retrieval"],
                "command_binary": {
                    "program": "qmd",
                    "resolved_path": "/home/test/.local/bin/qmd",
                    "sha256": "wrapper-sha",
                    "package_roots": [
                        {
                            "root_path": "/home/test/.bun/install/global/node_modules/@tobilu/qmd",
                            "canonical_root_path": "/home/test/.bun/install/global/node_modules/@tobilu/qmd",
                            "package_name": "@tobilu/qmd",
                            "package_version": "2.1.0",
                            "package_json_sha256": "qmd-package-json",
                            "manifest_signature": "split-root-manifest",
                            "manifest": [
                                {"path": "README.md", "kind": "file", "sha256": "readme-b"},
                                {"path": "bin/qmd", "kind": "file", "sha256": "bin-shared"},
                                {"path": "dist/cli/qmd.js", "kind": "file", "sha256": "cli-shared"},
                            ],
                            "dependency_packages": [
                                {
                                    "dependency_name": "node-llama-cpp",
                                    "dependency_group": "dependencies",
                                    "requested_version": "3.18.1",
                                    "resolved": True,
                                    "root_path": "/home/test/.bun/install/global/node_modules/node-llama-cpp",
                                    "canonical_root_path": "/home/test/.bun/install/global/node_modules/node-llama-cpp",
                                    "package_name": "node-llama-cpp",
                                    "package_version": "3.18.1",
                                    "package_json_sha256": "node-llama-package-json",
                                    "manifest_signature": "split-dependency-manifest",
                                    "manifest_preview_paths": ["dist/ChatWrapper.js"],
                                }
                            ],
                        }
                    ],
                },
            },
        )

        self.assertEqual(MODULE.relation(maintained, split), "same")
        self.assertEqual(MODULE.differing_value_paths(maintained, split), [])
        self.assertEqual(
            maintained["command_binary"]["package_roots"][0]["behavior_entries"],
            [
                {"path": "bin/qmd", "kind": "file", "sha256": "bin-shared"},
                {"path": "dist/cli/qmd.js", "kind": "file", "sha256": "cli-shared"},
            ],
        )

    def test_semantic_command_context_surfaces_behavior_entry_drift(self) -> None:
        snapshot = self._DummySnapshot(models_target="/home/test/.cache/qmd/models")
        maintained = MODULE.semantic_command_context(
            snapshot,
            {
                "command_argv": ["qmd", "query", "expand: retrieval"],
                "command_binary": {
                    "program": "qmd",
                    "resolved_path": "/home/test/.local/bin/qmd",
                    "package_roots": [
                        {
                            "root_path": "/home/test/.bun/install/global/node_modules/@tobilu/qmd",
                            "package_name": "@tobilu/qmd",
                            "package_version": "2.1.0",
                            "package_json_sha256": "qmd-package-json",
                            "manifest": [
                                {"path": "bin/qmd", "kind": "file", "sha256": "bin-shared"},
                                {"path": "dist/cli/qmd.js", "kind": "file", "sha256": "cli-a"},
                            ],
                        }
                    ],
                },
            },
        )
        split = MODULE.semantic_command_context(
            snapshot,
            {
                "command_argv": ["qmd", "query", "expand: retrieval"],
                "command_binary": {
                    "program": "qmd",
                    "resolved_path": "/home/test/.local/bin/qmd",
                    "package_roots": [
                        {
                            "root_path": "/home/test/.bun/install/global/node_modules/@tobilu/qmd",
                            "package_name": "@tobilu/qmd",
                            "package_version": "2.1.0",
                            "package_json_sha256": "qmd-package-json",
                            "manifest": [
                                {"path": "bin/qmd", "kind": "file", "sha256": "bin-shared"},
                                {"path": "dist/cli/qmd.js", "kind": "file", "sha256": "cli-b"},
                            ],
                        }
                    ],
                },
            },
        )

        self.assertEqual(MODULE.relation(maintained, split), "different")
        self.assertEqual(
            MODULE.differing_value_paths(maintained, split),
            ["command_binary.package_roots[0].behavior_entries[1].sha256"],
        )

    def test_semantic_command_context_surfaces_runtime_stdio_context_drift(self) -> None:
        snapshot = self._DummySnapshot()
        maintained = MODULE.semantic_command_context(
            snapshot,
            {
                "command_argv": ["qmd", "query", "expand: retrieval"],
                "runtime_env": {
                    "STDIN_CONTEXT": "char-device",
                    "STDOUT_CONTEXT": "file",
                    "STDERR_CONTEXT": "file",
                },
            },
        )
        split = MODULE.semantic_command_context(
            snapshot,
            {
                "command_argv": ["qmd", "query", "expand: retrieval"],
                "runtime_env": {
                    "STDIN_CONTEXT": "null",
                    "STDOUT_CONTEXT": "pipe",
                    "STDERR_CONTEXT": "pipe",
                },
            },
        )

        self.assertEqual(MODULE.relation(maintained, split), "different")
        self.assertEqual(
            MODULE.differing_value_paths(maintained, split),
            [
                "runtime_env.STDERR_CONTEXT",
                "runtime_env.STDIN_CONTEXT",
                "runtime_env.STDOUT_CONTEXT",
            ],
        )

    def test_semantic_command_context_surfaces_qmd_expand_contract_drift(self) -> None:
        snapshot = self._DummySnapshot()
        maintained = MODULE.semantic_command_context(
            snapshot,
            {
                "command_argv": ["qmd", "query", "expand: retrieval"],
                "command_binary": {
                    "qmd_expand_contract": {
                        "sha256": "llm-js-a",
                        "sampling": {"explicit_seed": False},
                    }
                },
            },
        )
        split = MODULE.semantic_command_context(
            snapshot,
            {
                "command_argv": ["qmd", "query", "expand: retrieval"],
                "command_binary": {
                    "qmd_expand_contract": {
                        "sha256": "llm-js-b",
                        "sampling": {"explicit_seed": True},
                    }
                },
            },
        )

        self.assertEqual(MODULE.relation(maintained, split), "different")
        self.assertEqual(
            MODULE.differing_value_paths(maintained, split),
            [
                "command_binary.qmd_expand_contract.sampling.explicit_seed",
                "command_binary.qmd_expand_contract.sha256",
            ],
        )

    def test_semantic_command_context_note_mentions_normalized_non_path_diff(self) -> None:
        note = MODULE.semantic_command_context_note(["qmd_env.shared_models_source"])
        self.assertIn("qmd_env.shared_models_source", note)
        self.assertIn("capture noise", note)

    def test_semantic_command_context_note_mentions_qmd_expand_contract_drift(self) -> None:
        note = MODULE.semantic_command_context_note(
            ["command_binary.qmd_expand_contract.sampling.explicit_seed"]
        )
        self.assertIn("qmd expand-contract fields", note)
        self.assertIn("prompt/sampler settings", note)

    def test_semantic_command_context_note_mentions_behavior_entry_drift(self) -> None:
        note = MODULE.semantic_command_context_note(
            ["command_binary.package_roots[0].behavior_entries[1].sha256"]
        )
        self.assertIn("qmd package behavior files", note)
        self.assertIn("producer-input lead", note)


class CanonicalModelsSummaryTests(unittest.TestCase):
    def test_models_entry_diff_paths_handles_legacy_string_entries(self) -> None:
        self.assertEqual(
            MODULE.models_entry_diff_paths(
                {"entries": ["prompts/bootstrap.txt", {"path": "prompts/system.txt", "sha256": "aaa"}]},
                {"entries": ["prompts/bootstrap.txt", {"path": "prompts/system.txt", "sha256": "bbb"}]},
            ),
            ["prompts/system.txt"],
        )

    def test_canonical_models_summary_preserves_rich_entry_metadata(self) -> None:
        snapshot = MODULE.Snapshot(
            source="split",
            label="run-1",
            phase="after-default-query",
            summary_path=pathlib.Path("summary.json"),
            summary={
                "models": {
                    "kind": "symlink",
                    "target": "/tmp/shared-models",
                    "entries": [
                        {"path": "alpha.gguf", "kind": "file", "size": 5, "sha256": "aaa"},
                        {"path": "prompts", "kind": "dir"},
                        {
                            "path": "prompts/bootstrap.txt",
                            "kind": "file",
                            "size": 16,
                            "sha256": "bbb",
                        },
                    ],
                }
            },
            raw_config_text=None,
            parsed_config=None,
            normalized_parsed_config=None,
            store_config_rows=[],
            store_collections_rows=[],
            llm_cache_rows=[],
            table_rows={},
            vector_index_semantics=None,
            collection_name="sq-fixtures",
            workspace_root="/tmp/workdir",
            qmd_home="/tmp/workdir/qmd-home",
        )

        self.assertEqual(
            snapshot.canonical_models_summary(),
            {
                "kind": "symlink",
                "target": "/tmp/shared-models",
                "entries": [
                    {"path": "alpha.gguf", "kind": "file", "size": 5, "sha256": "aaa"},
                    {"path": "prompts", "kind": "dir"},
                    {
                        "path": "prompts/bootstrap.txt",
                        "kind": "file",
                        "size": 16,
                        "sha256": "bbb",
                    },
                ],
            },
        )

    def test_models_entry_diff_paths_highlights_recursive_bootstrap_prompt_files(self) -> None:
        left = {
            "kind": "symlink",
            "target": "/tmp/shared-models",
            "entries": [
                {"path": "alpha.gguf", "kind": "file", "size": 5, "sha256": "aaa"},
                {
                    "path": "prompts/bootstrap.txt",
                    "kind": "file",
                    "size": 16,
                    "sha256": "bbb",
                },
            ],
        }
        right = {
            "kind": "symlink",
            "target": "/tmp/shared-models",
            "entries": [
                {"path": "alpha.gguf", "kind": "file", "size": 5, "sha256": "aaa"},
                {
                    "path": "prompts/bootstrap.txt",
                    "kind": "file",
                    "size": 16,
                    "sha256": "ccc",
                },
            ],
        }

        self.assertEqual(
            MODULE.models_entry_diff_paths(left, right),
            ["prompts/bootstrap.txt"],
        )


class CacheResetFamilySummaryTests(unittest.TestCase):
    def test_split_reset_can_match_maintained_order_without_matching_typed_plan(self) -> None:
        summary = MODULE.summarize_split_value_against_maintained_families(
            ["epsilon.md", "beta.md"],
            [
                {"run_label": "run-1", "reset_order": ["zeta.md", "epsilon.md"]},
                {"run_label": "run-2", "reset_order": ["epsilon.md", "beta.md"]},
            ],
            family_prefix="reset-order-family",
            value_getter=lambda run: run.get("reset_order") or [],
            preview_getter=lambda value: ", ".join(str(item) for item in value) or "<none>",
        )

        self.assertTrue(summary["split_matches_any_maintained_run"])
        self.assertEqual(summary["exact_match_labels"], ["run-2"])
        self.assertEqual(summary["exact_family_id"], "reset-order-family-2")
        self.assertEqual(
            summary["best_match"],
            {
                "run_label": "run-2",
                "first_divergence": "none",
                "shared_prefix_length": 2,
                "maintained_value_preview": "epsilon.md | beta.md",
                "split_value_preview": "epsilon.md | beta.md",
            },
        )

    def test_split_reset_typed_plan_can_stay_own_family(self) -> None:
        summary = MODULE.summarize_split_value_against_maintained_families(
            ["lex:definition+retrieval", "vec:definition+importance+retrieval"],
            [
                {
                    "run_label": "run-1",
                    "typed_plan_rows": [{"query_signature": ["lex:definition+retrieval", "lex:importance+retrieval"]}],
                },
                {
                    "run_label": "run-2",
                    "typed_plan_rows": [{"query_signature": ["lex:definition+retrieval", "vec:definition+retrieval+data"]}],
                },
            ],
            family_prefix="reset-typed-plan-signature-family",
            value_getter=MODULE.typed_plan_signature_from_run,
            preview_getter=lambda value: " | ".join(str(item) for item in value) or "<none>",
        )

        self.assertFalse(summary["split_matches_any_maintained_run"])
        self.assertIsNone(summary["exact_match_labels"])
        self.assertIsNone(summary["exact_family_id"])
        self.assertEqual(
            summary["best_match"],
            {
                "run_label": "run-1",
                "first_divergence": "#2: lex:importance+retrieval != vec:definition+importance+retrieval",
                "shared_prefix_length": 1,
                "maintained_value_preview": "lex:definition+retrieval | lex:importance+retrieval",
                "split_value_preview": "lex:definition+retrieval | vec:definition+importance+retrieval",
            },
        )


class TypedPlanVsRequestResidualNoteTests(unittest.TestCase):
    def test_default_note_calls_out_when_typed_plan_and_request_side_reopen_together_at_query_four(self) -> None:
        note = MODULE.typed_plan_vs_request_residual_note(
            {
                "split_typed_plan_first_non_hyde_query_matches_any_maintained_run": True,
                "split_typed_plan_second_non_hyde_query_matches_any_maintained_run": True,
                "split_typed_plan_third_non_hyde_query_matches_any_maintained_run": True,
                "split_typed_plan_fourth_non_hyde_query_matches_any_maintained_run": False,
                "split_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                "split_revealed_first_typed_query_matches_any_maintained_run": True,
                "split_revealed_second_typed_query_matches_any_maintained_run": True,
                "split_revealed_third_typed_query_matches_any_maintained_run": True,
                "split_revealed_fourth_typed_query_matches_any_maintained_run": False,
                "split_revealed_typed_query_matches_any_maintained_run": False,
            }
        )

        self.assertEqual(
            note,
            "causal note: the split bundle first reopens at the same step in both the cached non-hyde typed-plan and the revealed request-side typed query (query #4), so this comparison still cannot separate llm_cache typed-plan drift from request/bootstrap drift at that step.",
        )

    def test_cache_reset_note_calls_out_same_step_query_two_when_both_paths_reopen_together(self) -> None:
        note = MODULE.typed_plan_vs_request_residual_note(
            {
                "split_reset_typed_plan_first_non_hyde_query_matches_any_maintained_run": True,
                "split_reset_typed_plan_second_non_hyde_query_matches_any_maintained_run": False,
                "split_reset_typed_plan_third_non_hyde_query_matches_any_maintained_run": True,
                "split_reset_typed_plan_fourth_non_hyde_query_matches_any_maintained_run": True,
                "split_reset_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                "split_reset_revealed_first_typed_query_matches_any_maintained_run": True,
                "split_reset_revealed_second_typed_query_matches_any_maintained_run": False,
                "split_reset_revealed_third_typed_query_matches_any_maintained_run": True,
                "split_reset_revealed_fourth_typed_query_matches_any_maintained_run": True,
                "split_reset_revealed_typed_query_matches_any_maintained_run": False,
            },
            reset=True,
        )

        self.assertEqual(
            note,
            "causal note: the split reset bundle first reopens at the same step in both the cached non-hyde typed-plan and the revealed request-side typed query (query #2), so this comparison still cannot separate llm_cache typed-plan drift from request/bootstrap drift at that step.",
        )

    def test_cache_reset_note_calls_out_request_side_as_earlier_lead_when_it_reopens_before_typed_plan(self) -> None:
        note = MODULE.typed_plan_vs_request_residual_note(
            {
                "split_reset_typed_plan_first_non_hyde_query_matches_any_maintained_run": True,
                "split_reset_typed_plan_second_non_hyde_query_matches_any_maintained_run": True,
                "split_reset_typed_plan_third_non_hyde_query_matches_any_maintained_run": True,
                "split_reset_typed_plan_fourth_non_hyde_query_matches_any_maintained_run": True,
                "split_reset_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                "split_reset_revealed_first_typed_query_matches_any_maintained_run": True,
                "split_reset_revealed_second_typed_query_matches_any_maintained_run": False,
                "split_reset_revealed_third_typed_query_matches_any_maintained_run": False,
                "split_reset_revealed_fourth_typed_query_matches_any_maintained_run": False,
                "split_reset_revealed_typed_query_matches_any_maintained_run": False,
            },
            reset=True,
        )

        self.assertEqual(
            note,
            "causal note: the split reset bundle first reopens in the revealed request-side typed query at query #2, while the cached non-hyde typed-plan does not reopen until later than query #4, so the surviving seam now points downstream of llm_cache typed-plan generation and toward request/bootstrap consumption.",
        )


class CacheResetHashReuseTests(unittest.TestCase):
    def _snapshot(self, rows: list[dict]) -> object:
        return MODULE.Snapshot(
            source="split",
            label="split",
            phase="after-default-query",
            summary_path=pathlib.Path("summary.json"),
            summary={},
            raw_config_text=None,
            parsed_config=None,
            normalized_parsed_config=None,
            store_config_rows=[],
            store_collections_rows=[],
            llm_cache_rows=rows,
            table_rows={},
            vector_index_semantics=None,
            collection_name=None,
            workspace_root=None,
            qmd_home=None,
        )

    def test_summarize_llm_cache_hash_reuse_surfaces_same_hash_new_result(self) -> None:
        default_snapshot = self._snapshot(
            [
                {
                    "rowid": 4,
                    "hash": "typed-plan-hash",
                    "hash_prefix": "typed-plan-h",
                    "preserved_input_columns": ["prompt", "request"],
                    "preserved_input_digest": "input-digest-shared",
                    "result": "[]",
                    "result_digest": "digest-default",
                    "result_summary": {
                        "kind": "typed-query-plan",
                        "query_signature": [
                            "lex:definition+retrieval",
                            "vec:definition+importance+retrieval",
                        ],
                        "preview": "lex: definition of retrieval | vec: definition of retrieval and its importance",
                    },
                },
                {
                    "rowid": 5,
                    "hash": "numeric-hash",
                    "hash_prefix": "numeric-hash",
                    "preserved_input_columns": [],
                    "preserved_input_digest": None,
                    "result": "0.5",
                    "result_digest": "digest-same",
                    "result_summary": {
                        "kind": "numeric-text",
                        "preview": "0.5",
                    },
                },
            ]
        )
        reset_snapshot = self._snapshot(
            [
                {
                    "rowid": 1,
                    "hash": "typed-plan-hash",
                    "hash_prefix": "typed-plan-h",
                    "preserved_input_columns": ["prompt", "request"],
                    "preserved_input_digest": "input-digest-shared",
                    "result": "[]",
                    "result_digest": "digest-reset",
                    "result_summary": {
                        "kind": "typed-query-plan",
                        "query_signature": [
                            "lex:definition+retrieval",
                            "lex:importance+retrieval",
                            "vec:definition+retrieval+data",
                        ],
                        "preview": "lex: definition of retrieval | lex: importance of retrieval | vec: definition of retrieval in data processing",
                    },
                },
                {
                    "rowid": 2,
                    "hash": "numeric-hash",
                    "hash_prefix": "numeric-hash",
                    "preserved_input_columns": [],
                    "preserved_input_digest": None,
                    "result": "0.5",
                    "result_digest": "digest-same",
                    "result_summary": {
                        "kind": "numeric-text",
                        "preview": "0.5",
                    },
                },
                {
                    "rowid": 3,
                    "hash": "new-hash",
                    "hash_prefix": "new-hash",
                    "preserved_input_columns": ["prompt"],
                    "preserved_input_digest": "input-digest-new",
                    "result": "0.7",
                    "result_digest": "digest-new",
                    "result_summary": {
                        "kind": "numeric-text",
                        "preview": "0.7",
                    },
                },
            ]
        )

        summary = MODULE.summarize_llm_cache_hash_reuse(
            default_snapshot,
            reset_snapshot,
        )

        self.assertEqual(summary["shared_hash_count"], 2)
        self.assertEqual(summary["same_hash_same_result_count"], 1)
        self.assertEqual(summary["same_hash_different_result_count"], 1)
        self.assertEqual(summary["new_hash_count"], 1)
        self.assertEqual(summary["removed_hash_count"], 0)
        self.assertEqual(
            summary["same_hash_different_result_rows"],
            [
                {
                    "hash_prefix": "typed-plan-h",
                    "default": {
                        "rowid": 4,
                        "hash_prefix": "typed-plan-h",
                        "result_digest_prefix": "digest-defau",
                        "preserved_input_digest_prefix": "input-digest",
                        "preserved_input_columns": ["prompt", "request"],
                        "kind": "typed-query-plan",
                        "query_signature": [
                            "lex:definition+retrieval",
                            "vec:definition+importance+retrieval",
                        ],
                        "preview": "lex: definition of retrieval | vec: definition of retrieval and its importance",
                    },
                    "reset": {
                        "rowid": 1,
                        "hash_prefix": "typed-plan-h",
                        "result_digest_prefix": "digest-reset",
                        "preserved_input_digest_prefix": "input-digest",
                        "preserved_input_columns": ["prompt", "request"],
                        "kind": "typed-query-plan",
                        "query_signature": [
                            "lex:definition+retrieval",
                            "lex:importance+retrieval",
                            "vec:definition+retrieval+data",
                        ],
                        "preview": "lex: definition of retrieval | lex: importance of retrieval | vec: definition of retrieval in data processing",
                    },
                    "kind_relation": "same",
                    "preserved_input_capture": {
                        "default": True,
                        "reset": True,
                    },
                    "preserved_input_digest_relation": "same",
                    "rowid_relation": "different",
                    "preserved_input_columns_relation": "same",
                    "preserved_input_summary_relation": "same",
                    "result_digest_relation": "different",
                }
            ],
        )

    def test_render_llm_cache_hash_reuse_rows_includes_preserved_input_relations(self) -> None:
        rendered = MODULE.render_llm_cache_hash_reuse_rows(
            {
                "same_hash_different_result_rows": [
                    {
                        "hash_prefix": "typed-plan-h",
                        "preserved_input_capture": {
                            "default": True,
                            "reset": True,
                        },
                        "preserved_input_digest_relation": "same",
                        "rowid_relation": "different",
                        "preserved_input_columns_relation": "same",
                        "default": {
                            "rowid": 7,
                            "kind": "typed-query-plan",
                            "query_signature": ["lex:definition+retrieval"],
                            "preserved_input_columns": ["prompt"],
                            "preserved_input_digest_prefix": "input-digest",
                            "result_digest_prefix": "result-digest",
                        },
                        "reset": {
                            "rowid": 3,
                            "kind": "typed-query-plan",
                            "query_signature": ["lex:importance+retrieval"],
                            "preserved_input_columns": ["prompt"],
                            "preserved_input_digest_prefix": "input-digest",
                            "result_digest_prefix": "reset-digest-",
                        },
                    }
                ]
            }
        )

        self.assertIn("input-capture=present-both", rendered)
        self.assertIn("input=same", rendered)
        self.assertIn("rowid=different", rendered)
        self.assertIn("input-columns=same", rendered)
        self.assertIn("rowid=7", rendered)
        self.assertIn("rowid=3", rendered)
        self.assertIn("input-columns=prompt", rendered)

    def test_summarize_llm_cache_non_typed_row_snapshot_pair_surfaces_shared_numeric_tail(self) -> None:
        maintained_snapshot = self._snapshot(
            [
                {
                    "rowid": 1,
                    "hash": "typed-plan-hash",
                    "result": "[]",
                    "result_digest": "typed-digest-maintained",
                    "result_summary": {
                        "kind": "typed-query-plan",
                        "query_signature": ["lex:definition+retrieval"],
                    },
                },
                {
                    "rowid": 2,
                    "hash": "score-1",
                    "result": "0.5",
                    "result_digest": "score-digest-1",
                    "result_summary": {
                        "kind": "numeric-text",
                        "preview": "0.5",
                    },
                },
                {
                    "rowid": 3,
                    "hash": "score-2",
                    "result": "0.4",
                    "result_digest": "score-digest-2",
                    "result_summary": {
                        "kind": "numeric-text",
                        "preview": "0.4",
                    },
                },
            ]
        )
        split_snapshot = self._snapshot(
            [
                {
                    "rowid": 11,
                    "hash": "typed-plan-hash",
                    "result": "[]",
                    "result_digest": "typed-digest-split",
                    "result_summary": {
                        "kind": "typed-query-plan",
                        "query_signature": ["lex:definition+retrieval", "vec:definition+retrieval+data"],
                    },
                },
                {
                    "rowid": 12,
                    "hash": "score-1",
                    "result": "0.5",
                    "result_digest": "score-digest-1",
                    "result_summary": {
                        "kind": "numeric-text",
                        "preview": "0.5",
                    },
                },
                {
                    "rowid": 13,
                    "hash": "score-2",
                    "result": "0.4",
                    "result_digest": "score-digest-2",
                    "result_summary": {
                        "kind": "numeric-text",
                        "preview": "0.4",
                    },
                },
            ]
        )

        summary = MODULE.summarize_llm_cache_non_typed_row_snapshot_pair(
            maintained_snapshot,
            split_snapshot,
        )

        self.assertEqual(summary["relation"], "same")
        self.assertEqual(summary["shared_count"], 2)
        self.assertEqual(summary["left_only_count"], 0)
        self.assertEqual(summary["right_only_count"], 0)
        self.assertEqual(summary["kind_counts_relation"], "same")
        self.assertEqual(
            summary["kind_counts"],
            {
                "left": {"numeric-text": 2},
                "right": {"numeric-text": 2},
            },
        )


class TypedPlanComponentExtractionTests(unittest.TestCase):
    def test_non_hyde_query_and_hyde_text_are_split_cleanly(self) -> None:
        run_report = {
            "typed_plan_rows": [
                {
                    "query_plan": [
                        "lex: definition of retrieval",
                        "vec: definition of retrieval in data processing",
                        "hyde: Retrieval work benefits from durable implementation notes.",
                    ]
                }
            ]
        }

        self.assertEqual(
            MODULE.typed_plan_non_hyde_query_from_run(run_report),
            [
                "lex: definition of retrieval",
                "vec: definition of retrieval in data processing",
            ],
        )
        self.assertEqual(
            MODULE.typed_plan_hyde_text_from_run(run_report),
            "Retrieval work benefits from durable implementation notes.",
        )

    def test_first_non_hyde_query_pulls_the_first_non_hyde_step(self) -> None:
        run_report = {
            "typed_plan_rows": [
                {
                    "query_plan": [
                        "hyde: Retrieval work benefits from durable implementation notes.",
                        "lex: definition of retrieval",
                        "vec: definition of retrieval in data processing",
                    ]
                }
            ]
        }

        self.assertEqual(
            MODULE.typed_plan_first_non_hyde_query_from_run(run_report),
            "lex: definition of retrieval",
        )

    def test_second_non_hyde_query_pulls_the_second_non_hyde_step(self) -> None:
        run_report = {
            "typed_plan_rows": [
                {
                    "query_plan": [
                        "hyde: Retrieval work benefits from durable implementation notes.",
                        "lex: definition of retrieval",
                        "vec: definition of retrieval in data processing",
                    ]
                }
            ]
        }

        self.assertEqual(
            MODULE.typed_plan_second_non_hyde_query_from_run(run_report),
            "vec: definition of retrieval in data processing",
        )

    def test_revealed_typed_query_steps_filter_expand_hyde_and_duplicates(self) -> None:
        self.assertEqual(
            MODULE.revealed_typed_query_steps_from_prelude(
                [
                    "expand: retrieval",
                    "lex: definition of retrieval",
                    "vec: definition of retrieval in data processing",
                    "hyde: Retrieval work benefits from durable implementation notes.",
                    "vec: definition of retrieval in data processing",
                ]
            ),
            [
                "lex: definition of retrieval",
                "vec: definition of retrieval in data processing",
            ],
        )

    def test_revealed_hyde_text_from_prelude_returns_only_hyde_step(self) -> None:
        self.assertEqual(
            MODULE.revealed_hyde_text_from_prelude(
                [
                    "expand: retrieval",
                    "lex: definition of retrieval",
                    "hyde: Retrieval work benefits from durable implementation notes.",
                    "vec: definition of retrieval in data processing",
                ]
            ),
            "Retrieval work benefits from durable implementation notes.",
        )

    def test_third_non_hyde_query_pulls_the_third_non_hyde_step(self) -> None:
        run_report = {
            "typed_plan_rows": [
                {
                    "query_plan": [
                        "hyde: Retrieval work benefits from durable implementation notes.",
                        "lex: definition of retrieval",
                        "vec: definition of retrieval in data processing",
                        "lex: importance of retrieval",
                    ]
                }
            ]
        }

        self.assertEqual(
            MODULE.typed_plan_third_non_hyde_query_from_run(run_report),
            "lex: importance of retrieval",
        )

    def test_fourth_non_hyde_query_pulls_the_fourth_non_hyde_step(self) -> None:
        run_report = {
            "typed_plan_rows": [
                {
                    "query_plan": [
                        "hyde: Retrieval work benefits from durable implementation notes.",
                        "lex: definition of retrieval",
                        "vec: definition of retrieval in data processing",
                        "lex: importance of retrieval",
                        "vec: importance of retrieval and research",
                    ]
                }
            ]
        }

        self.assertEqual(
            MODULE.typed_plan_fourth_non_hyde_query_from_run(run_report),
            "vec: importance of retrieval and research",
        )


class SnapshotTypedPlanRowsTests(unittest.TestCase):
    def test_uses_result_summary_when_split_row_is_already_enriched(self) -> None:
        snapshot = MODULE.Snapshot(
            source="split",
            label="split",
            phase="after-default-query",
            summary_path=pathlib.Path("summary.json"),
            summary={},
            raw_config_text=None,
            parsed_config=None,
            normalized_parsed_config=None,
            store_config_rows=[],
            store_collections_rows=[],
            llm_cache_rows=[
                {
                    "rowid": 17,
                    "hash": "abc123def4567890",
                    "result": "not-json-anymore",
                    "result_summary": {
                        "kind": "typed-query-plan",
                        "query_plan": [
                            "lex: definition of retrieval",
                            "vec: definition of retrieval in data processing",
                        ],
                        "query_signature": [
                            "lex:definition+retrieval",
                            "vec:definition+retrieval+data",
                        ],
                    },
                    "result_digest": "digest-1",
                }
            ],
            table_rows={},
            vector_index_semantics=None,
            collection_name=None,
            workspace_root=None,
            qmd_home=None,
        )

        self.assertEqual(
            snapshot.typed_plan_rows(),
            [
                {
                    "rowid": 17,
                    "hash": "abc123def4567890",
                    "hash_prefix": "abc123def456",
                    "query_plan": [
                        "lex: definition of retrieval",
                        "vec: definition of retrieval in data processing",
                    ],
                    "query_signature": [
                        "lex:definition+retrieval",
                        "vec:definition+retrieval+data",
                    ],
                    "result_digest": "digest-1",
                }
            ],
        )

    def test_preserves_preserved_input_fields_on_typed_plan_rows(self) -> None:
        snapshot = MODULE.Snapshot(
            source="split",
            label="split",
            phase="after-default-query",
            summary_path=pathlib.Path("summary.json"),
            summary={},
            raw_config_text=None,
            parsed_config=None,
            normalized_parsed_config=None,
            store_config_rows=[],
            store_collections_rows=[],
            llm_cache_rows=[
                {
                    "rowid": 23,
                    "hash": "abc123def4567890",
                    "result": "not-json-anymore",
                    "result_summary": {
                        "kind": "typed-query-plan",
                        "query_plan": [
                            "lex: definition of retrieval",
                            "vec: definition of retrieval in data processing",
                        ],
                        "query_signature": [
                            "lex:definition+retrieval",
                            "vec:definition+retrieval+data",
                        ],
                    },
                    "result_digest": "digest-1",
                    "preserved_input_digest": "input-digest-1",
                    "preserved_input_columns": ["prompt", "request"],
                    "preserved_input_summary": {
                        "prompt": {"kind": "text"},
                        "request": {"kind": "json-text"},
                    },
                }
            ],
            table_rows={},
            vector_index_semantics=None,
            collection_name=None,
            workspace_root=None,
            qmd_home=None,
        )

        self.assertEqual(
            snapshot.typed_plan_rows(),
            [
                {
                    "rowid": 23,
                    "hash": "abc123def4567890",
                    "hash_prefix": "abc123def456",
                    "query_plan": [
                        "lex: definition of retrieval",
                        "vec: definition of retrieval in data processing",
                    ],
                    "query_signature": [
                        "lex:definition+retrieval",
                        "vec:definition+retrieval+data",
                    ],
                    "result_digest": "digest-1",
                    "preserved_input_digest": "input-digest-1",
                    "preserved_input_columns": ["prompt", "request"],
                    "preserved_input_summary": {
                        "prompt": {"kind": "text"},
                        "request": {"kind": "json-text"},
                    },
                }
            ],
        )

    def test_typed_plan_rows_surface_llm_cache_row_and_extra_columns(self) -> None:
        snapshot = MODULE.Snapshot(
            source="split",
            label="split",
            phase="after-default-query",
            summary_path=pathlib.Path("summary.json"),
            summary={
                "sqlite": {
                    "summary": {
                        "llm_cache_columns": [
                            "rowid",
                            "hash",
                            "result",
                            "created_at",
                            "request_json",
                        ]
                    }
                }
            },
            raw_config_text=None,
            parsed_config=None,
            normalized_parsed_config=None,
            store_config_rows=[],
            store_collections_rows=[],
            llm_cache_rows=[
                {
                    "rowid": 29,
                    "hash": "abc123def4567890",
                    "result": "not-json-anymore",
                    "result_summary": {
                        "kind": "typed-query-plan",
                        "query_plan": ["lex: definition of retrieval"],
                        "query_signature": ["lex:definition+retrieval"],
                    },
                    "result_digest": "digest-1",
                }
            ],
            table_rows={},
            vector_index_semantics=None,
            collection_name=None,
            workspace_root=None,
            qmd_home=None,
        )

        self.assertEqual(
            snapshot.typed_plan_rows(),
            [
                {
                    "rowid": 29,
                    "hash": "abc123def4567890",
                    "hash_prefix": "abc123def456",
                    "query_plan": ["lex: definition of retrieval"],
                    "query_signature": ["lex:definition+retrieval"],
                    "result_digest": "digest-1",
                    "llm_cache_row_columns": [
                        "created_at",
                        "hash",
                        "request_json",
                        "result",
                        "rowid",
                    ],
                    "llm_cache_extra_columns": ["request_json"],
                }
            ],
        )


class TypedPlanComparisonTests(unittest.TestCase):
    def test_summarize_typed_plan_pair_surfaces_preserved_input_relations(self) -> None:
        summary = MODULE.summarize_typed_plan_pair(
            {
                "rowid": 11,
                "hash": "shared-hash",
                "query_plan": ["lex: definition of retrieval", "hyde: Understanding retrieval"],
                "result_digest": "digest-left",
                "llm_cache_row_columns": ["created_at", "hash", "result", "rowid"],
                "llm_cache_extra_columns": [],
                "preserved_input_digest": "input-digest-shared",
                "preserved_input_columns": ["prompt", "request"],
                "preserved_input_summary": {
                    "prompt": {"kind": "text"},
                    "request": {"kind": "json-text"},
                },
            },
            {
                "rowid": 19,
                "hash": "shared-hash",
                "query_plan": ["lex: importance of retrieval", "hyde: Understanding retrieval"],
                "result_digest": "digest-right",
                "llm_cache_row_columns": ["created_at", "hash", "result", "rowid"],
                "llm_cache_extra_columns": [],
                "preserved_input_digest": "input-digest-shared",
                "preserved_input_columns": ["prompt", "request"],
                "preserved_input_summary": {
                    "prompt": {"kind": "text"},
                    "request": {"kind": "json-text"},
                },
            },
        )

        self.assertEqual(summary["hash_relation"], "same")
        self.assertEqual(summary["rowid_relation"], "different")
        self.assertEqual(summary["rowids"], {"left": 11, "right": 19})
        self.assertEqual(summary["preserved_input_capture"], {"left": True, "right": True})
        self.assertEqual(summary["preserved_input_capture_relation"], "same")
        self.assertEqual(summary["preserved_input_digest_relation"], "same")
        self.assertEqual(summary["preserved_input_columns_relation"], "same")
        self.assertEqual(summary["preserved_input_summary_relation"], "same")
        self.assertEqual(summary["llm_cache_row_columns_relation"], "same")
        self.assertEqual(summary["llm_cache_extra_columns_relation"], "same")
        self.assertEqual(
            summary["preserved_input_briefs"],
            {
                "left": {"prompt": "text", "request": "json-text"},
                "right": {"prompt": "text", "request": "json-text"},
            },
        )


class SnapshotColumnInventoryComparisonTests(unittest.TestCase):
    def _snapshot(self, *, summary: dict, rows: list[dict]) -> object:
        return MODULE.Snapshot(
            source="split",
            label="split",
            phase="after-default-query",
            summary_path=pathlib.Path("summary.json"),
            summary=summary,
            raw_config_text=None,
            parsed_config=None,
            normalized_parsed_config=None,
            store_config_rows=[],
            store_collections_rows=[],
            llm_cache_rows=rows,
            table_rows={},
            vector_index_semantics=None,
            collection_name=None,
            workspace_root=None,
            qmd_home=None,
        )

    def test_snapshot_pair_surfaces_llm_cache_row_and_extra_column_relations(self) -> None:
        default_snapshot = self._snapshot(
            summary={
                "sqlite": {
                    "summary": {
                        "llm_cache_columns": ["rowid", "hash", "result", "created_at", "request_json"]
                    }
                }
            },
            rows=[{"hash": "hash-1", "result": "[]"}],
        )
        reset_snapshot = self._snapshot(
            summary={
                "sqlite": {
                    "summary": {
                        "llm_cache_columns": [
                            "rowid",
                            "hash",
                            "result",
                            "created_at",
                            "request_json",
                            "response_headers_json",
                        ]
                    }
                }
            },
            rows=[{"hash": "hash-2", "result": "[]"}],
        )

        summary = MODULE.summarize_llm_cache_column_inventory_snapshot_pair(
            default_snapshot,
            reset_snapshot,
        )

        self.assertEqual(summary["llm_cache_row_columns_relation"], "different")
        self.assertEqual(
            summary["llm_cache_row_columns"],
            {
                "left": ["created_at", "hash", "request_json", "result", "rowid"],
                "right": [
                    "created_at",
                    "hash",
                    "request_json",
                    "response_headers_json",
                    "result",
                    "rowid",
                ],
            },
        )
        self.assertEqual(summary["llm_cache_extra_columns_relation"], "different")
        self.assertEqual(
            summary["llm_cache_extra_columns"],
            {
                "left": ["request_json"],
                "right": ["request_json", "response_headers_json"],
            },
        )


class LoadSplitSnapshotTests(unittest.TestCase):
    def test_prefers_enriched_llm_cache_rows_when_present(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            summary_path = pathlib.Path(tmp_dir) / "summary.json"
            summary_path.write_text(
                json.dumps(
                    {
                        "workspace": {
                            "collection_name": "collection",
                            "workspace_root": "/tmp/workspace",
                            "qmd_env": {"home": "/tmp/qmd-home"},
                        },
                        "sqlite": {
                            "summary": {
                                "store_config": [],
                                "store_collections": [],
                                "llm_cache": [{"hash": "raw-row", "result": "[]"}],
                                "llm_cache_rows": [{"hash": "enriched-row", "result": "[]"}],
                            }
                        },
                        "paths": {
                            "config_path": "/tmp/config.yml",
                            "sqlite_path": "/tmp/index.sqlite",
                        },
                    }
                ),
                encoding="utf-8",
            )

            snapshot = MODULE.load_split_snapshot(
                summary_path,
                label="split",
                phase="after-default-query",
            )

        self.assertEqual(snapshot.llm_cache_rows, [{"hash": "enriched-row", "result": "[]"}])


class TypedPlanSequenceSummaryTests(unittest.TestCase):
    def test_best_match_surfaces_first_later_non_hyde_divergence(self) -> None:
        summary = MODULE.summarize_split_sequence_against_maintained_runs(
            [
                "lex: definition of retrieval",
                "vec: definition of retrieval in data processing",
            ],
            [
                {
                    "run_label": "run-1",
                    "typed_plan_rows": [
                        {
                            "query_plan": [
                                "lex: definition of retrieval",
                                "vec: definition of retrieval and its importance",
                            ]
                        }
                    ],
                },
                {
                    "run_label": "run-2",
                    "typed_plan_rows": [
                        {
                            "query_plan": [
                                "lex: importance of retrieval",
                                "vec: definition of retrieval in data processing",
                            ]
                        }
                    ],
                },
            ],
            value_getter=MODULE.typed_plan_non_hyde_query_from_run,
        )

        self.assertEqual(
            summary["best_match"],
            {
                "run_label": "run-1",
                "first_divergence": "#2: vec: definition of retrieval and its importance != vec: definition of retrieval in data processing",
                "shared_prefix_length": 1,
                "maintained_value_preview": "lex: definition of retrieval | vec: definition of retrieval and its importance",
                "split_value_preview": "lex: definition of retrieval | vec: definition of retrieval in data processing",
            },
        )


class TypedPlanTextSummaryTests(unittest.TestCase):
    def test_best_match_prefers_highest_token_similarity_for_hyde_text(self) -> None:
        summary = MODULE.summarize_split_text_against_maintained_runs(
            "Understanding retrieval systems helps users find relevant information quickly.",
            [
                {
                    "run_label": "run-1",
                    "typed_plan_rows": [
                        {
                            "query_plan": [
                                "hyde: Retrieval systems can improve search quality for people.",
                            ],
                        }
                    ],
                },
                {
                    "run_label": "run-2",
                    "typed_plan_rows": [
                        {
                            "query_plan": [
                                "hyde: Understanding retrieval systems helps users find relevant information.",
                            ],
                        }
                    ],
                },
            ],
            value_getter=MODULE.typed_plan_hyde_text_from_run,
        )

        self.assertEqual(
            summary["best_match"],
            {
                "run_label": "run-2",
                "first_divergence": "length: left=8 right=9",
                "shared_prefix_length": 8,
                "similarity_ratio": 0.941,
            },
        )


class RenderHumanReportTests(unittest.TestCase):
    def test_query_document_helpers_fall_back_to_split_replay_query_text(self) -> None:
        run = {
            "replay_query": "intent: retrieval\nlex: definition of retrieval\nvec: retrieval meaning",
        }

        self.assertEqual(
            MODULE.query_document_signature_from_run(run),
            [
                "intent:retrieval",
                "lex:definition+retrieval",
                "vec:retrieval",
            ],
        )
        self.assertEqual(MODULE.query_document_first_query_from_run(run), "intent:retrieval")
        self.assertEqual(MODULE.query_document_second_query_from_run(run), "lex:definition+retrieval")
        self.assertEqual(MODULE.query_document_third_query_from_run(run), "vec:retrieval")

    def test_query_document_run_report_prefers_maintained_replay_record(self) -> None:
        maintained_run = SimpleNamespace(
            record={"query_document_text": None},
            replay_record={"query_document_text": "lex: definition of retrieval\nvec: retrieval meaning"},
        )

        self.assertEqual(
            MODULE.query_document_signature_from_run(MODULE.query_document_run_report(maintained_run)),
            [
                "lex:definition+retrieval",
                "vec:retrieval",
            ],
        )

    def test_render_human_report_surfaces_when_replay_source_seam_is_closed(self) -> None:
        report = {
            "split_bundle_dir": "split-bundle",
            "maintained_report_dir": "maintained-report",
            "split": {
                "order": [],
                "replay_order": [],
                "order_vs_replay_first_divergence": "none",
                "query_count": None,
                "expansion_signature": [],
                "query_document_source": "qmd-state-typed-plan",
                "query_document_signature": [
                    "intent: retrieval",
                    "lex: definition of retrieval",
                    "vec: retrieval meaning",
                ],
                "revealed_typed_query": [],
                "store_config_hash_match": None,
                "canonical_pre_workspace_digest": "a",
                "canonical_post_workspace_digest": "b",
                "canonical_pre_paths_digest": "c",
                "canonical_post_paths_digest": "d",
                "canonical_pre_manifest_structure_digest": "e",
                "canonical_post_manifest_structure_digest": "f",
                "canonical_pre_workspace_manifest_structure_digest": "e2",
                "canonical_post_workspace_manifest_structure_digest": "f2",
                "canonical_pre_manifest_content_digest": "g",
                "canonical_post_manifest_content_digest": "h",
                "canonical_pre_workspace_manifest_content_digest": "g2",
                "canonical_post_workspace_manifest_content_digest": "h2",
                "canonical_pre_models_digest": "i",
                "canonical_post_models_digest": "j",
                "canonical_command_context_digest": "k",
                "semantic_command_context_digest": "l",
                "canonical_pre_parsed_config_digest": "m",
                "canonical_post_parsed_config_digest": "n",
                "canonical_pre_store_collections_digest": "o",
                "canonical_post_store_collections_digest": "p",
                "typed_plan_rows": [],
            },
            "maintained_runs": [],
            "best_matches": {
                "order": {},
                "expansion_signature": {},
                "typed_plan_signature": {},
                "query_document_signature": {
                    "run_label": "run-2",
                    "first_divergence": "#2: lex: definition of retrieval != lex: retrieval definition",
                },
                "query_document_first_query": {
                    "run_label": "run-1",
                    "first_divergence": "none",
                    "maintained_value_preview": "intent: retrieval",
                },
                "query_document_second_query": {
                    "run_label": "run-2",
                    "first_divergence": "#1: lex: definition of retrieval != lex: retrieval definition",
                    "maintained_value_preview": "lex: retrieval definition",
                },
                "query_document_third_query": {
                    "run_label": "run-2",
                    "first_divergence": "#1: vec: retrieval meaning != vec: retrieval semantics",
                    "maintained_value_preview": "vec: retrieval semantics",
                },
                "query_document_fourth_query": {},
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "exact_matches": {
                "query_document_source": ["run-1"],
                "query_document_signature": None,
            },
            "cache_reset": {
                "split": {"typed_plan_rows": []},
                "maintained_runs": [],
                "best_matches": {},
                "maintained_family_summary": {},
                "family_summary": {},
            },
            "family_summary": {
                "split_order_matches_any_maintained_run": False,
                "split_expansion_signature_matches_any_maintained_run": False,
                "split_typed_plan_signature_matches_any_maintained_run": False,
                "split_query_document_source_matches_any_maintained_run": True,
                "split_query_document_source_exact_match_labels": ["run-1"],
                "split_query_document_source_exact_family_id": "query-document-source-family-1",
                "split_query_document_signature_matches_any_maintained_run": False,
                "split_query_document_signature_exact_match_labels": None,
                "split_query_document_signature_exact_family_id": None,
                "split_query_document_first_query_matches_any_maintained_run": True,
                "split_query_document_first_query_exact_match_labels": ["run-1"],
                "split_query_document_first_query_exact_family_id": "query-document-first-query-family-1",
                "split_query_document_second_query_matches_any_maintained_run": False,
                "split_query_document_second_query_exact_match_labels": None,
                "split_query_document_second_query_exact_family_id": None,
                "split_query_document_third_query_matches_any_maintained_run": False,
                "split_query_document_third_query_exact_match_labels": None,
                "split_query_document_third_query_exact_family_id": None,
                "split_query_document_fourth_query_matches_any_maintained_run": False,
                "split_query_document_fourth_query_exact_match_labels": None,
                "split_query_document_fourth_query_exact_family_id": None,
                "split_revealed_typed_query_matches_any_maintained_run": False,
                "split_revealed_first_typed_query_matches_any_maintained_run": False,
                "split_revealed_second_typed_query_matches_any_maintained_run": False,
                "split_revealed_third_typed_query_matches_any_maintained_run": False,
                "split_revealed_fourth_typed_query_matches_any_maintained_run": False,
                "split_revealed_hyde_text_matches_any_maintained_run": False,
                "split_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                "split_typed_plan_first_non_hyde_query_matches_any_maintained_run": False,
                "split_typed_plan_second_non_hyde_query_matches_any_maintained_run": False,
                "split_typed_plan_third_non_hyde_query_matches_any_maintained_run": False,
                "split_typed_plan_fourth_non_hyde_query_matches_any_maintained_run": False,
                "split_typed_plan_hyde_text_matches_any_maintained_run": False,
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "maintained_family_summary": {
                "order": {"families": []},
                "expansion_signature": {"families": []},
                "typed_plan_signature": {"families": []},
                "typed_plan_non_hyde_query": {"families": []},
                "typed_plan_first_non_hyde_query": {"families": []},
                "typed_plan_second_non_hyde_query": {"families": []},
                "typed_plan_third_non_hyde_query": {"families": []},
                "typed_plan_fourth_non_hyde_query": {"families": []},
                "typed_plan_hyde_text": {"families": []},
                "query_document_signature": {
                    "families": [
                        {
                            "family_id": "query-document-signature-family-1",
                            "run_labels": ["run-2"],
                            "value_preview": "intent: retrieval | lex: retrieval definition | vec: retrieval semantics",
                        }
                    ]
                },
                "query_document_first_query": {
                    "families": [
                        {
                            "family_id": "query-document-first-query-family-1",
                            "run_labels": ["run-1"],
                            "value_preview": "intent: retrieval",
                        }
                    ]
                },
                "query_document_second_query": {
                    "families": [
                        {
                            "family_id": "query-document-second-query-family-1",
                            "run_labels": ["run-2"],
                            "value_preview": "lex: retrieval definition",
                        }
                    ]
                },
                "query_document_third_query": {
                    "families": [
                        {
                            "family_id": "query-document-third-query-family-1",
                            "run_labels": ["run-2"],
                            "value_preview": "vec: retrieval semantics",
                        }
                    ]
                },
                "query_document_fourth_query": {"families": []},
                "revealed_typed_query": {"families": []},
                "revealed_first_typed_query": {"families": []},
                "revealed_second_typed_query": {"families": []},
                "revealed_third_typed_query": {"families": []},
                "revealed_fourth_typed_query": {"families": []},
                "revealed_hyde_text": {"families": []},
                "query_document_source": {
                    "families": [
                        {
                            "family_id": "query-document-source-family-1",
                            "run_labels": ["run-1"],
                            "value_preview": "qmd-state-typed-plan",
                        }
                    ]
                },
            },
        }

        rendered = MODULE.render_human_report(report)

        self.assertIn("split replay query source: qmd-state-typed-plan", rendered)
        self.assertIn("split replay query: intent: retrieval | lex: definition of retrieval | vec: retrieval meaning", rendered)
        self.assertIn("best replay-query match: run-2 (#2: lex: definition of retrieval != lex: retrieval definition)", rendered)
        self.assertIn(
            "replay source evidence: split=qmd-state-typed-plan; maintained-family[query-document-source-family-1 | run-1]=qmd-state-typed-plan",
            rendered,
        )
        self.assertIn(
            "raw replay-query query-#2 evidence: split=lex: definition of retrieval; best-maintained[run-2]=lex: retrieval definition",
            rendered,
        )
        self.assertIn(
            "active residual query evidence: replay-query query-#2=split=lex: definition of retrieval; best-maintained[run-2]=lex: retrieval definition",
            rendered,
        )
        self.assertIn("exact replay query source match present: yes", rendered)
        self.assertIn("exact replay-query match present: no", rendered)
        self.assertIn(
            "family note: the split bundle replay query source already matches maintained replay-source family query-document-source-family-1 [run-1], so replay provenance is no longer the active maintained-versus-split seam on this comparison.",
            rendered,
        )
        self.assertIn(
            "family note: replay provenance and replay query #1 now match maintained, but replay query #2 is still its own family, so the active residual has narrowed to the second request/bootstrap-produced replay query line.",
            rendered,
        )

    def test_render_human_report_marks_exact_order_and_replay_source_overlap_as_non_closing(self) -> None:
        report = {
            "split_bundle_dir": "split-bundle",
            "maintained_report_dir": "maintained-report",
            "split": {
                "order": ["beta.md", "epsilon.md"],
                "replay_order": ["beta.md", "epsilon.md"],
                "order_vs_replay_first_divergence": "none",
                "query_count": 4,
                "expansion_signature": [
                    "lex: definition of retrieval",
                    "vec: definition of retrieval and its importance",
                ],
                "query_document_source": "qmd-state-typed-plan",
                "query_document_signature": [
                    "lex: definition of retrieval",
                    "vec: definition of retrieval and its importance",
                ],
                "revealed_typed_query": [],
                "store_config_hash_match": None,
                "canonical_pre_workspace_digest": "a",
                "canonical_post_workspace_digest": "b",
                "canonical_pre_paths_digest": "c",
                "canonical_post_paths_digest": "d",
                "canonical_pre_manifest_structure_digest": "e",
                "canonical_post_manifest_structure_digest": "f",
                "canonical_pre_workspace_manifest_structure_digest": "e2",
                "canonical_post_workspace_manifest_structure_digest": "f2",
                "canonical_pre_manifest_content_digest": "g",
                "canonical_post_manifest_content_digest": "h",
                "canonical_pre_workspace_manifest_content_digest": "g2",
                "canonical_post_workspace_manifest_content_digest": "h2",
                "canonical_pre_models_digest": "i",
                "canonical_post_models_digest": "j",
                "canonical_command_context_digest": "k",
                "semantic_command_context_digest": "l",
                "canonical_pre_parsed_config_digest": "m",
                "canonical_post_parsed_config_digest": "n",
                "canonical_pre_store_collections_digest": "o",
                "canonical_post_store_collections_digest": "p",
                "typed_plan_rows": [],
            },
            "maintained_runs": [],
            "best_matches": {
                "order": {"run_label": "run-1", "order_first_divergence": "none"},
                "expansion_signature": {
                    "run_label": "run-2",
                    "expansion_signature_first_divergence": "#2: vec: definition of retrieval and its significance != vec: definition of retrieval and its importance",
                },
                "typed_plan_signature": {},
                "query_document_signature": {
                    "run_label": "run-2",
                    "first_divergence": "#2: vec: definition of retrieval and its significance != vec: definition of retrieval and its importance",
                },
                "query_document_second_query": {
                    "run_label": "run-2",
                    "first_divergence": "#1: vec: definition of retrieval and its significance != vec: definition of retrieval and its importance",
                    "maintained_value_preview": "vec: definition of retrieval and its significance",
                },
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "exact_matches": {
                "order": ["run-1"],
                "expansion_signature": None,
                "typed_plan_signature": None,
                "query_document_source": ["run-1"],
                "query_document_signature": None,
            },
            "cache_reset": {
                "split": {"typed_plan_rows": []},
                "maintained_runs": [],
                "best_matches": {},
                "maintained_family_summary": {},
                "family_summary": {},
            },
            "family_summary": {
                "split_order_matches_any_maintained_run": True,
                "split_expansion_signature_matches_any_maintained_run": False,
                "split_typed_plan_signature_matches_any_maintained_run": False,
                "split_query_document_source_matches_any_maintained_run": True,
                "split_query_document_source_exact_match_labels": ["run-1"],
                "split_query_document_source_exact_family_id": "query-document-source-family-1",
                "split_query_document_signature_matches_any_maintained_run": False,
                "split_query_document_second_query_matches_any_maintained_run": False,
                "split_revealed_typed_query_matches_any_maintained_run": False,
                "split_revealed_first_typed_query_matches_any_maintained_run": False,
                "split_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                "split_typed_plan_first_non_hyde_query_matches_any_maintained_run": False,
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "maintained_family_summary": {
                "order": {"families": []},
                "expansion_signature": {"families": []},
                "typed_plan_signature": {"families": []},
                "typed_plan_non_hyde_query": {"families": []},
                "typed_plan_first_non_hyde_query": {"families": []},
                "query_document_signature": {"families": []},
                "query_document_second_query": {"families": []},
                "query_document_source": {"families": []},
                "revealed_typed_query": {"families": []},
                "revealed_first_typed_query": {"families": []},
            },
        }

        rendered = MODULE.render_human_report(report)

        self.assertIn(
            "family note: even though the split bundle final qmd order already matches maintained run-1 and replay provenance already matches maintained replay-source family query-document-source-family-1 [run-1], the expansion signature is still its own family and replay-query text is still its own family, so exact order/provenance overlap is non-closing evidence on this comparison.",
            rendered,
        )
        self.assertEqual(
            rendered.count(
                "family note: the split bundle qmd expansion signature is currently its own family, not an exact match for any maintained run."
            ),
            1,
        )

    def test_render_human_report_marks_exact_qmd_replay_overlap_as_non_closing(self) -> None:
        report = {
            "split_bundle_dir": "split-bundle",
            "maintained_report_dir": "maintained-report",
            "split": {
                "order": ["beta.md", "zeta.md", "epsilon.md"],
                "smart_query_order": ["zeta.md", "epsilon.md", "beta.md"],
                "order_vs_smart_query_first_divergence": "#1: beta.md != zeta.md",
                "replay_order": ["beta.md", "zeta.md", "epsilon.md"],
                "order_vs_replay_first_divergence": "none",
                "query_count": 4,
                "expansion_signature": [
                    "lex: definition of retrieval",
                    "vec: definition of retrieval and its importance",
                ],
                "query_document_signature": [
                    "lex: definition of retrieval",
                    "vec: definition of retrieval and its importance",
                ],
                "revealed_typed_query": [],
                "store_config_hash_match": None,
                "canonical_pre_workspace_digest": "a",
                "canonical_post_workspace_digest": "b",
                "canonical_pre_paths_digest": "c",
                "canonical_post_paths_digest": "d",
                "canonical_pre_manifest_structure_digest": "e",
                "canonical_post_manifest_structure_digest": "f",
                "canonical_pre_workspace_manifest_structure_digest": "e2",
                "canonical_post_workspace_manifest_structure_digest": "f2",
                "canonical_pre_manifest_content_digest": "g",
                "canonical_post_manifest_content_digest": "h",
                "canonical_pre_workspace_manifest_content_digest": "g2",
                "canonical_post_workspace_manifest_content_digest": "h2",
                "canonical_pre_models_digest": "i",
                "canonical_post_models_digest": "j",
                "canonical_command_context_digest": "k",
                "semantic_command_context_digest": "l",
                "canonical_pre_parsed_config_digest": "m",
                "canonical_post_parsed_config_digest": "n",
                "canonical_pre_store_collections_digest": "o",
                "canonical_post_store_collections_digest": "p",
                "typed_plan_rows": [],
            },
            "maintained_runs": [],
            "best_matches": {
                "order": {"run_label": "run-1", "order_first_divergence": "#1: beta.md != epsilon.md"},
                "query_document_signature": {
                    "run_label": "run-2",
                    "first_divergence": "#2: vec: definition of retrieval and its significance != vec: definition of retrieval and its importance",
                },
                "query_document_second_query": {
                    "run_label": "run-2",
                    "first_divergence": "#1: vec: definition of retrieval and its significance != vec: definition of retrieval and its importance",
                    "maintained_value_preview": "vec: definition of retrieval and its significance",
                },
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "exact_matches": {},
            "cache_reset": {
                "split": {"typed_plan_rows": []},
                "maintained_runs": [],
                "best_matches": {},
                "maintained_family_summary": {},
                "family_summary": {},
            },
            "family_summary": {
                "split_order_matches_any_maintained_run": False,
                "split_query_document_signature_matches_any_maintained_run": False,
                "split_query_document_second_query_matches_any_maintained_run": False,
                "split_revealed_typed_query_matches_any_maintained_run": False,
                "split_revealed_first_typed_query_matches_any_maintained_run": False,
                "split_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                "split_typed_plan_first_non_hyde_query_matches_any_maintained_run": False,
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "maintained_family_summary": {
                "order": {"families": []},
                "query_document_signature": {"families": []},
                "query_document_second_query": {"families": []},
                "revealed_typed_query": {"families": []},
                "revealed_first_typed_query": {"families": []},
            },
        }

        rendered = MODULE.render_human_report(report)

        self.assertIn(
            "family note: the split bundle final qmd order already exact-matches qmd replay, but smart-query default still diverges, maintained final order still diverges, and the maintained replay/query #2 seam is still open, so exact qmd replay overlap is also non-closing evidence on this comparison.",
            rendered,
        )

    def test_render_human_report_marks_qmd_default_replay_reset_collapse_with_isolated_smart_query_replay_drift(self) -> None:
        report = {
            "split_bundle_dir": "split-bundle",
            "maintained_report_dir": "maintained-report",
            "split": {
                "order": ["epsilon.md", "beta.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                "smart_query_order": ["epsilon.md", "beta.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                "smart_query_replay_order": ["beta.md", "epsilon.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                "order_vs_smart_query_first_divergence": "none",
                "replay_order": ["epsilon.md", "beta.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                "order_vs_replay_first_divergence": "none",
                "replay_vs_smart_query_replay_first_divergence": "#1: epsilon.md != beta.md",
                "replay_vs_smart_query_replay_shared_prefix_length": 0,
                "query_count": 4,
                "expansion_signature": [
                    "lex: definition of retrieval",
                    "vec: definition of retrieval and its importance",
                ],
                "query_document_signature": [
                    "lex: definition of retrieval",
                    "vec: definition of retrieval and its importance",
                ],
                "revealed_typed_query": [],
                "store_config_hash_match": None,
                "canonical_pre_workspace_digest": "a",
                "canonical_post_workspace_digest": "b",
                "canonical_pre_paths_digest": "c",
                "canonical_post_paths_digest": "d",
                "canonical_pre_manifest_structure_digest": "e",
                "canonical_post_manifest_structure_digest": "f",
                "canonical_pre_workspace_manifest_structure_digest": "e2",
                "canonical_post_workspace_manifest_structure_digest": "f2",
                "canonical_pre_manifest_content_digest": "g",
                "canonical_post_manifest_content_digest": "h",
                "canonical_pre_workspace_manifest_content_digest": "g2",
                "canonical_post_workspace_manifest_content_digest": "h2",
                "canonical_pre_models_digest": "i",
                "canonical_post_models_digest": "j",
                "canonical_command_context_digest": "k",
                "semantic_command_context_digest": "l",
                "canonical_pre_parsed_config_digest": "m",
                "canonical_post_parsed_config_digest": "n",
                "canonical_pre_store_collections_digest": "o",
                "canonical_post_store_collections_digest": "p",
                "typed_plan_rows": [],
            },
            "maintained_runs": [],
            "best_matches": {
                "order": {"run_label": "run-1", "order_first_divergence": "none"},
                "query_document_signature": {
                    "run_label": "run-2",
                    "first_divergence": "#2: vec: definition of retrieval and its significance != vec: definition of retrieval and its importance",
                },
                "query_document_second_query": {
                    "run_label": "run-2",
                    "first_divergence": "#1: vec: definition of retrieval and its significance != vec: definition of retrieval and its importance",
                    "maintained_value_preview": "vec: definition of retrieval and its significance",
                },
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "exact_matches": {},
            "cache_reset": {
                "split": {
                    "typed_plan_rows": [],
                    "reset_order": ["epsilon.md", "beta.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                    "order_first_divergence": "none",
                },
                "maintained_runs": [],
                "best_matches": {},
                "maintained_family_summary": {},
                "family_summary": {},
            },
            "family_summary": {
                "split_order_matches_any_maintained_run": True,
                "split_query_document_signature_matches_any_maintained_run": False,
                "split_query_document_second_query_matches_any_maintained_run": False,
                "split_revealed_typed_query_matches_any_maintained_run": False,
                "split_revealed_first_typed_query_matches_any_maintained_run": False,
                "split_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                "split_typed_plan_first_non_hyde_query_matches_any_maintained_run": False,
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "maintained_family_summary": {
                "order": {"families": []},
                "query_document_signature": {"families": []},
                "query_document_second_query": {"families": []},
                "revealed_typed_query": {"families": []},
                "revealed_first_typed_query": {"families": []},
            },
        }

        rendered = MODULE.render_human_report(report)

        self.assertIn(
            "family note: the split bundle qmd default, qmd replay, qmd-after-reset, and smart-query default already all exact-match on this checked row, but smart-query replay still diverges at #1: epsilon.md != beta.md; the maintained replay/query #2 seam is still open, so this row narrows the active local mismatch to smart-query replay rather than closing the checked family.",
            rendered,
        )

    def test_render_human_report_marks_smart_query_replay_near_match_as_non_closing(self) -> None:
        report = {
            "split_bundle_dir": "split-bundle",
            "maintained_report_dir": "maintained-report",
            "split": {
                "order": ["epsilon.md", "beta.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                "smart_query_order": ["zeta.md", "epsilon.md", "beta.md", "alpha.md", "delta.md", "gamma.md"],
                "smart_query_replay_order": ["beta.md", "epsilon.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                "order_vs_smart_query_first_divergence": "#1: epsilon.md != zeta.md",
                "replay_order": ["beta.md", "epsilon.md", "zeta.md", "delta.md", "alpha.md", "gamma.md"],
                "order_vs_replay_first_divergence": "#1: epsilon.md != beta.md",
                "replay_vs_smart_query_replay_first_divergence": "#4: delta.md != alpha.md",
                "replay_vs_smart_query_replay_shared_prefix_length": 3,
                "query_count": 4,
                "expansion_signature": [
                    "lex: definition of retrieval",
                    "vec: definition of retrieval and its importance",
                ],
                "query_document_signature": [
                    "lex: definition of retrieval",
                    "vec: definition of retrieval and its importance",
                ],
                "revealed_typed_query": [],
                "store_config_hash_match": None,
                "canonical_pre_workspace_digest": "a",
                "canonical_post_workspace_digest": "b",
                "canonical_pre_paths_digest": "c",
                "canonical_post_paths_digest": "d",
                "canonical_pre_manifest_structure_digest": "e",
                "canonical_post_manifest_structure_digest": "f",
                "canonical_pre_workspace_manifest_structure_digest": "e2",
                "canonical_post_workspace_manifest_structure_digest": "f2",
                "canonical_pre_manifest_content_digest": "g",
                "canonical_post_manifest_content_digest": "h",
                "canonical_pre_workspace_manifest_content_digest": "g2",
                "canonical_post_workspace_manifest_content_digest": "h2",
                "canonical_pre_models_digest": "i",
                "canonical_post_models_digest": "j",
                "canonical_command_context_digest": "k",
                "semantic_command_context_digest": "l",
                "canonical_pre_parsed_config_digest": "m",
                "canonical_post_parsed_config_digest": "n",
                "canonical_pre_store_collections_digest": "o",
                "canonical_post_store_collections_digest": "p",
                "typed_plan_rows": [],
            },
            "maintained_runs": [],
            "best_matches": {
                "order": {"run_label": "run-1", "order_first_divergence": "none"},
                "query_document_signature": {
                    "run_label": "run-2",
                    "first_divergence": "#2: vec: definition of retrieval and its significance != vec: definition of retrieval and its importance",
                },
                "query_document_second_query": {
                    "run_label": "run-2",
                    "first_divergence": "#1: vec: definition of retrieval and its significance != vec: definition of retrieval and its importance",
                    "maintained_value_preview": "vec: definition of retrieval and its significance",
                },
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "exact_matches": {},
            "cache_reset": {
                "split": {"typed_plan_rows": []},
                "maintained_runs": [],
                "best_matches": {},
                "maintained_family_summary": {},
                "family_summary": {},
            },
            "family_summary": {
                "split_order_matches_any_maintained_run": True,
                "split_query_document_signature_matches_any_maintained_run": False,
                "split_query_document_second_query_matches_any_maintained_run": False,
                "split_revealed_typed_query_matches_any_maintained_run": False,
                "split_revealed_first_typed_query_matches_any_maintained_run": False,
                "split_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                "split_typed_plan_first_non_hyde_query_matches_any_maintained_run": False,
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "maintained_family_summary": {
                "order": {"families": []},
                "query_document_signature": {"families": []},
                "query_document_second_query": {"families": []},
                "revealed_typed_query": {"families": []},
                "revealed_first_typed_query": {"families": []},
            },
        }

        rendered = MODULE.render_human_report(report)

        self.assertIn(
            "split smart-query replay order: beta.md, epsilon.md, zeta.md, alpha.md, delta.md, gamma.md",
            rendered,
        )
        self.assertIn(
            "split qmd-replay vs smart-query-replay shared prefix length: 3",
            rendered,
        )
        self.assertIn(
            "family note: the split bundle smart-query replay already shares the first 3 qmd replay ranks, but it still diverges at #4: delta.md != alpha.md; smart-query default still diverges and the maintained replay/query #2 seam is still open, so replay-aware smart-query near-match is also non-closing evidence on this comparison.",
            rendered,
        )

    def test_render_human_report_marks_exact_smart_query_replay_overlap_as_non_closing(self) -> None:
        report = {
            "split_bundle_dir": "split-bundle",
            "maintained_report_dir": "maintained-report",
            "split": {
                "order": ["beta.md", "epsilon.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                "smart_query_order": ["zeta.md", "epsilon.md", "beta.md", "alpha.md", "delta.md", "gamma.md"],
                "smart_query_replay_order": ["beta.md", "epsilon.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                "order_vs_smart_query_first_divergence": "#1: beta.md != zeta.md",
                "replay_order": ["beta.md", "epsilon.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                "order_vs_replay_first_divergence": "none",
                "replay_vs_smart_query_replay_first_divergence": "none",
                "replay_vs_smart_query_replay_shared_prefix_length": 6,
                "query_count": 4,
                "expansion_signature": [
                    "lex: definition of retrieval",
                    "vec: definition of retrieval and its importance",
                ],
                "query_document_signature": [
                    "lex: definition of retrieval",
                    "vec: definition of retrieval and its importance",
                ],
                "revealed_typed_query": [],
                "store_config_hash_match": None,
                "canonical_pre_workspace_digest": "a",
                "canonical_post_workspace_digest": "b",
                "canonical_pre_paths_digest": "c",
                "canonical_post_paths_digest": "d",
                "canonical_pre_manifest_structure_digest": "e",
                "canonical_post_manifest_structure_digest": "f",
                "canonical_pre_workspace_manifest_structure_digest": "e2",
                "canonical_post_workspace_manifest_structure_digest": "f2",
                "canonical_pre_manifest_content_digest": "g",
                "canonical_post_manifest_content_digest": "h",
                "canonical_pre_workspace_manifest_content_digest": "g2",
                "canonical_post_workspace_manifest_content_digest": "h2",
                "canonical_pre_models_digest": "i",
                "canonical_post_models_digest": "j",
                "canonical_command_context_digest": "k",
                "semantic_command_context_digest": "l",
                "canonical_pre_parsed_config_digest": "m",
                "canonical_post_parsed_config_digest": "n",
                "canonical_pre_store_collections_digest": "o",
                "canonical_post_store_collections_digest": "p",
                "typed_plan_rows": [],
            },
            "maintained_runs": [],
            "best_matches": {
                "order": {"run_label": "run-1", "order_first_divergence": "none"},
                "query_document_signature": {
                    "run_label": "run-2",
                    "first_divergence": "#2: vec: definition of retrieval and its significance != vec: definition of retrieval and its importance",
                },
                "query_document_second_query": {
                    "run_label": "run-2",
                    "first_divergence": "#1: vec: definition of retrieval and its significance != vec: definition of retrieval and its importance",
                    "maintained_value_preview": "vec: definition of retrieval and its significance",
                },
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "exact_matches": {},
            "cache_reset": {
                "split": {
                    "reset_order": ["beta.md", "epsilon.md", "alpha.md", "zeta.md", "delta.md", "gamma.md"],
                    "typed_plan_rows": [],
                },
                "maintained_runs": [],
                "best_matches": {},
                "maintained_family_summary": {},
                "family_summary": {},
            },
            "family_summary": {
                "split_order_matches_any_maintained_run": True,
                "split_query_document_signature_matches_any_maintained_run": False,
                "split_query_document_second_query_matches_any_maintained_run": False,
                "split_revealed_typed_query_matches_any_maintained_run": False,
                "split_revealed_first_typed_query_matches_any_maintained_run": False,
                "split_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                "split_typed_plan_first_non_hyde_query_matches_any_maintained_run": False,
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "maintained_family_summary": {
                "order": {"families": []},
                "query_document_signature": {"families": []},
                "query_document_second_query": {"families": []},
                "revealed_typed_query": {"families": []},
                "revealed_first_typed_query": {"families": []},
            },
        }

        rendered = MODULE.render_human_report(report)

        self.assertIn(
            "family note: the split bundle final qmd order, qmd replay, and smart-query replay already all exact-match on this checked row, but smart-query default still diverges, qmd-after-reset order still diverges, and the maintained replay/query #2 seam is still open, so even the local qmd-default/qmd-replay/smart-query-replay overlap is non-closing evidence on this comparison.",
            rendered,
        )

    def test_render_human_report_keeps_exact_local_default_and_replay_lockstep_note_when_reset_and_maintained_still_differ(self) -> None:
        report = {
            "split_bundle_dir": "split-bundle",
            "maintained_report_dir": "maintained-report",
            "split": {
                "order": ["epsilon.md", "beta.md", "zeta.md", "alpha.md"],
                "smart_query_order": ["epsilon.md", "beta.md", "zeta.md", "alpha.md"],
                "smart_query_replay_order": ["beta.md", "epsilon.md", "zeta.md", "alpha.md"],
                "order_vs_smart_query_first_divergence": "none",
                "replay_order": ["beta.md", "epsilon.md", "zeta.md", "alpha.md"],
                "order_vs_replay_first_divergence": "#1: epsilon.md != beta.md",
                "replay_vs_smart_query_replay_first_divergence": "none",
                "replay_vs_smart_query_replay_shared_prefix_length": 4,
                "query_count": 4,
                "expansion_signature": [
                    "lex: definition of retrieval",
                    "vec: definition of retrieval and its importance",
                ],
                "query_document_signature": [
                    "lex: definition of retrieval",
                    "vec: definition of retrieval and its importance",
                ],
                "revealed_typed_query": [],
                "store_config_hash_match": None,
                "canonical_pre_workspace_digest": "a",
                "canonical_post_workspace_digest": "b",
                "canonical_pre_paths_digest": "c",
                "canonical_post_paths_digest": "d",
                "canonical_pre_manifest_structure_digest": "e",
                "canonical_post_manifest_structure_digest": "f",
                "canonical_pre_workspace_manifest_structure_digest": "e2",
                "canonical_post_workspace_manifest_structure_digest": "f2",
                "canonical_pre_manifest_content_digest": "g",
                "canonical_post_manifest_content_digest": "h",
                "canonical_pre_workspace_manifest_content_digest": "g2",
                "canonical_post_workspace_manifest_content_digest": "h2",
                "canonical_pre_models_digest": "i",
                "canonical_post_models_digest": "j",
                "canonical_command_context_digest": "k",
                "semantic_command_context_digest": "l",
                "canonical_pre_parsed_config_digest": "m",
                "canonical_post_parsed_config_digest": "n",
                "canonical_pre_store_collections_digest": "o",
                "canonical_post_store_collections_digest": "p",
                "typed_plan_rows": [],
            },
            "maintained_runs": [],
            "best_matches": {
                "order": {"run_label": "run-1", "order_first_divergence": "#1: epsilon.md != beta.md"},
                "query_document_signature": {
                    "run_label": "run-2",
                    "first_divergence": "#2: vec: definition of retrieval and its significance != vec: definition of retrieval and its importance",
                },
                "query_document_second_query": {
                    "run_label": "run-2",
                    "first_divergence": "#1: vec: definition of retrieval and its significance != vec: definition of retrieval and its importance",
                    "maintained_value_preview": "vec: definition of retrieval and its significance",
                },
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "exact_matches": {},
            "cache_reset": {
                "split": {
                    "reset_order": ["alpha.md", "epsilon.md", "beta.md", "zeta.md"],
                    "typed_plan_rows": [],
                },
                "maintained_runs": [],
                "best_matches": {},
                "maintained_family_summary": {},
                "family_summary": {},
            },
            "family_summary": {
                "split_order_matches_any_maintained_run": False,
                "split_query_document_signature_matches_any_maintained_run": False,
                "split_query_document_second_query_matches_any_maintained_run": False,
                "split_revealed_typed_query_matches_any_maintained_run": False,
                "split_revealed_first_typed_query_matches_any_maintained_run": False,
                "split_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                "split_typed_plan_first_non_hyde_query_matches_any_maintained_run": False,
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "maintained_family_summary": {
                "order": {"families": []},
                "query_document_signature": {"families": []},
                "query_document_second_query": {"families": []},
                "revealed_typed_query": {"families": []},
                "revealed_first_typed_query": {"families": []},
            },
        }

        rendered = MODULE.render_human_report(report)

        self.assertIn(
            "family note: the split bundle qmd default already exact-matches smart-query default and qmd replay already exact-matches smart-query replay on this checked row, but qmd-after-reset order still diverges, maintained final order still diverges, and the maintained replay/query #2 seam is still open, so even that local default/replay lockstep is non-closing evidence on this comparison.",
            rendered,
        )
        self.assertIn(
            "family note: because the split bundle already closes local smart-query/qmd default+replay on this checked row, the remaining active residual has narrowed past deterministic smart-query replay loss to qmd-after-reset order fanout plus the maintained replay/query #2 seam.",
            rendered,
        )

    def test_render_human_report_reports_maintained_only_residual_when_reset_snaps_back_to_split_default(self) -> None:
        report = {
            "split_bundle_dir": "split-bundle",
            "maintained_report_dir": "maintained-report",
            "split": {
                "order": ["epsilon.md", "beta.md", "zeta.md", "alpha.md"],
                "smart_query_order": ["epsilon.md", "beta.md", "zeta.md", "alpha.md"],
                "smart_query_replay_order": ["beta.md", "epsilon.md", "zeta.md", "alpha.md"],
                "order_vs_smart_query_first_divergence": "none",
                "replay_order": ["beta.md", "epsilon.md", "zeta.md", "alpha.md"],
                "order_vs_replay_first_divergence": "#1: epsilon.md != beta.md",
                "replay_vs_smart_query_replay_first_divergence": "none",
                "replay_vs_smart_query_replay_shared_prefix_length": 4,
                "query_count": 4,
                "expansion_signature": [
                    "lex: definition of retrieval",
                    "vec: definition of retrieval and its importance",
                ],
                "query_document_signature": [
                    "lex: definition of retrieval",
                    "vec: definition of retrieval and its importance",
                ],
                "revealed_typed_query": [],
                "store_config_hash_match": None,
                "canonical_pre_workspace_digest": "a",
                "canonical_post_workspace_digest": "b",
                "canonical_pre_paths_digest": "c",
                "canonical_post_paths_digest": "d",
                "canonical_pre_manifest_structure_digest": "e",
                "canonical_post_manifest_structure_digest": "f",
                "canonical_pre_workspace_manifest_structure_digest": "e2",
                "canonical_post_workspace_manifest_structure_digest": "f2",
                "canonical_pre_manifest_content_digest": "g",
                "canonical_post_manifest_content_digest": "h",
                "canonical_pre_workspace_manifest_content_digest": "g2",
                "canonical_post_workspace_manifest_content_digest": "h2",
                "canonical_pre_models_digest": "i",
                "canonical_post_models_digest": "j",
                "canonical_command_context_digest": "k",
                "semantic_command_context_digest": "l",
                "canonical_pre_parsed_config_digest": "m",
                "canonical_post_parsed_config_digest": "n",
                "canonical_pre_store_collections_digest": "o",
                "canonical_post_store_collections_digest": "p",
                "typed_plan_rows": [],
            },
            "maintained_runs": [],
            "best_matches": {
                "order": {"run_label": "run-1", "order_first_divergence": "#1: epsilon.md != beta.md"},
                "query_document_signature": {
                    "run_label": "run-2",
                    "first_divergence": "#2: vec: definition of retrieval and its significance != vec: definition of retrieval and its importance",
                },
                "query_document_second_query": {
                    "run_label": "run-2",
                    "first_divergence": "#1: vec: definition of retrieval and its significance != vec: definition of retrieval and its importance",
                    "maintained_value_preview": "vec: definition of retrieval and its significance",
                },
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "exact_matches": {},
            "cache_reset": {
                "split": {
                    "reset_order": ["epsilon.md", "beta.md", "zeta.md", "alpha.md"],
                    "typed_plan_rows": [],
                },
                "maintained_runs": [],
                "best_matches": {},
                "maintained_family_summary": {},
                "family_summary": {
                    "split_reset_order_matches_any_maintained_run": False,
                },
            },
            "family_summary": {
                "split_order_matches_any_maintained_run": True,
                "split_query_document_signature_matches_any_maintained_run": False,
                "split_query_document_second_query_matches_any_maintained_run": False,
                "split_revealed_typed_query_matches_any_maintained_run": False,
                "split_revealed_first_typed_query_matches_any_maintained_run": False,
                "split_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                "split_typed_plan_first_non_hyde_query_matches_any_maintained_run": False,
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "maintained_family_summary": {
                "order": {"families": []},
                "query_document_signature": {"families": []},
                "query_document_second_query": {"families": []},
                "revealed_typed_query": {"families": []},
                "revealed_first_typed_query": {"families": []},
            },
        }

        rendered = MODULE.render_human_report(report)

        self.assertIn(
            "family note: the split bundle already closes local smart-query/qmd default+replay on this checked row and qmd-after-reset already snaps back to that same split-default row, but maintained reset order is still its own family and the maintained replay/query #2 seam is still open, so the remaining active residual has narrowed further to maintained-branch selection rather than a local smart-query or local qmd reset mismatch.",
            rendered,
        )

    def test_render_human_report_reports_reset_snapback_as_maintained_reset_only_residual_when_order_and_query_text_already_match(self) -> None:
        report = {
            "split_bundle_dir": "split-bundle",
            "maintained_report_dir": "maintained-report",
            "split": {
                "order": ["epsilon.md", "beta.md", "zeta.md", "alpha.md"],
                "smart_query_order": ["epsilon.md", "beta.md", "zeta.md", "alpha.md"],
                "smart_query_replay_order": ["beta.md", "epsilon.md", "zeta.md", "alpha.md"],
                "order_vs_smart_query_first_divergence": "none",
                "replay_order": ["beta.md", "epsilon.md", "zeta.md", "alpha.md"],
                "order_vs_replay_first_divergence": "#1: epsilon.md != beta.md",
                "replay_vs_smart_query_replay_first_divergence": "none",
                "replay_vs_smart_query_replay_shared_prefix_length": 4,
                "query_count": 4,
                "expansion_signature": [
                    "lex: definition of retrieval",
                    "vec: definition of retrieval and its importance",
                ],
                "query_document_signature": [
                    "lex: definition of retrieval",
                    "vec: definition of retrieval and its importance",
                ],
                "revealed_typed_query": [],
                "store_config_hash_match": None,
                "canonical_pre_workspace_digest": "a",
                "canonical_post_workspace_digest": "b",
                "canonical_pre_paths_digest": "c",
                "canonical_post_paths_digest": "d",
                "canonical_pre_manifest_structure_digest": "e",
                "canonical_post_manifest_structure_digest": "f",
                "canonical_pre_workspace_manifest_structure_digest": "e2",
                "canonical_post_workspace_manifest_structure_digest": "f2",
                "canonical_pre_manifest_content_digest": "g",
                "canonical_post_manifest_content_digest": "h",
                "canonical_pre_workspace_manifest_content_digest": "g2",
                "canonical_post_workspace_manifest_content_digest": "h2",
                "canonical_pre_models_digest": "i",
                "canonical_post_models_digest": "j",
                "canonical_command_context_digest": "k",
                "semantic_command_context_digest": "l",
                "canonical_pre_parsed_config_digest": "m",
                "canonical_post_parsed_config_digest": "n",
                "canonical_pre_store_collections_digest": "o",
                "canonical_post_store_collections_digest": "p",
                "typed_plan_rows": [],
            },
            "maintained_runs": [],
            "best_matches": {
                "order": {"run_label": "run-1", "order_first_divergence": "none"},
                "query_document_signature": {
                    "run_label": "run-1",
                    "first_divergence": "none",
                },
                "query_document_second_query": {
                    "run_label": "run-1",
                    "first_divergence": "none",
                    "maintained_value_preview": "vec: definition of retrieval and its importance",
                },
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "exact_matches": {},
            "cache_reset": {
                "split": {
                    "reset_order": ["epsilon.md", "beta.md", "zeta.md", "alpha.md"],
                    "typed_plan_rows": [],
                },
                "maintained_runs": [],
                "best_matches": {},
                "maintained_family_summary": {},
                "family_summary": {
                    "split_reset_order_matches_any_maintained_run": False,
                },
            },
            "family_summary": {
                "split_order_matches_any_maintained_run": True,
                "split_query_document_signature_matches_any_maintained_run": True,
                "split_query_document_second_query_matches_any_maintained_run": True,
                "split_revealed_typed_query_matches_any_maintained_run": False,
                "split_revealed_first_typed_query_matches_any_maintained_run": False,
                "split_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                "split_typed_plan_first_non_hyde_query_matches_any_maintained_run": False,
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "maintained_family_summary": {
                "order": {"families": []},
                "query_document_signature": {"families": []},
                "query_document_second_query": {"families": []},
                "revealed_typed_query": {"families": []},
                "revealed_first_typed_query": {"families": []},
            },
        }

        rendered = MODULE.render_human_report(report)

        self.assertIn(
            "family note: the split bundle already closes local smart-query/qmd default+replay on this checked row, qmd-after-reset already snaps back to that same split-default row, and both maintained final order and replay-query text already share a maintained family, but maintained reset order is still its own family, so the remaining reset-side residual is maintained reset-family drift rather than a local qmd-after-reset mismatch.",
            rendered,
        )

    def test_render_human_report_keeps_exact_smart_query_replay_overlap_note_when_qmd_default_still_differs(self) -> None:
        report = {
            "split_bundle_dir": "split-bundle",
            "maintained_report_dir": "maintained-report",
            "split": {
                "order": ["epsilon.md", "beta.md", "zeta.md", "alpha.md"],
                "smart_query_order": ["zeta.md", "epsilon.md", "beta.md", "alpha.md"],
                "smart_query_replay_order": ["beta.md", "epsilon.md", "zeta.md", "alpha.md"],
                "order_vs_smart_query_first_divergence": "#1: epsilon.md != zeta.md",
                "replay_order": ["beta.md", "epsilon.md", "zeta.md", "alpha.md"],
                "order_vs_replay_first_divergence": "#1: epsilon.md != beta.md",
                "replay_vs_smart_query_replay_first_divergence": "none",
                "replay_vs_smart_query_replay_shared_prefix_length": 4,
                "query_count": 4,
                "expansion_signature": [
                    "lex: definition of retrieval",
                    "vec: definition of retrieval and its importance",
                ],
                "query_document_signature": [
                    "lex: definition of retrieval",
                    "vec: definition of retrieval and its importance",
                ],
                "revealed_typed_query": [],
                "store_config_hash_match": None,
                "canonical_pre_workspace_digest": "a",
                "canonical_post_workspace_digest": "b",
                "canonical_pre_paths_digest": "c",
                "canonical_post_paths_digest": "d",
                "canonical_pre_manifest_structure_digest": "e",
                "canonical_post_manifest_structure_digest": "f",
                "canonical_pre_workspace_manifest_structure_digest": "e2",
                "canonical_post_workspace_manifest_structure_digest": "f2",
                "canonical_pre_manifest_content_digest": "g",
                "canonical_post_manifest_content_digest": "h",
                "canonical_pre_workspace_manifest_content_digest": "g2",
                "canonical_post_workspace_manifest_content_digest": "h2",
                "canonical_pre_models_digest": "i",
                "canonical_post_models_digest": "j",
                "canonical_command_context_digest": "k",
                "semantic_command_context_digest": "l",
                "canonical_pre_parsed_config_digest": "m",
                "canonical_post_parsed_config_digest": "n",
                "canonical_pre_store_collections_digest": "o",
                "canonical_post_store_collections_digest": "p",
                "typed_plan_rows": [],
            },
            "maintained_runs": [],
            "best_matches": {
                "order": {"run_label": "run-1", "order_first_divergence": "#1: epsilon.md != beta.md"},
                "query_document_signature": {
                    "run_label": "run-2",
                    "first_divergence": "#2: vec: definition of retrieval and its significance != vec: definition of retrieval and its importance",
                },
                "query_document_second_query": {
                    "run_label": "run-2",
                    "first_divergence": "#1: vec: definition of retrieval and its significance != vec: definition of retrieval and its importance",
                    "maintained_value_preview": "vec: definition of retrieval and its significance",
                },
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "exact_matches": {},
            "cache_reset": {
                "split": {"typed_plan_rows": []},
                "maintained_runs": [],
                "best_matches": {},
                "maintained_family_summary": {},
                "family_summary": {},
            },
            "family_summary": {
                "split_order_matches_any_maintained_run": False,
                "split_query_document_signature_matches_any_maintained_run": False,
                "split_query_document_second_query_matches_any_maintained_run": False,
                "split_revealed_typed_query_matches_any_maintained_run": False,
                "split_revealed_first_typed_query_matches_any_maintained_run": False,
                "split_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                "split_typed_plan_first_non_hyde_query_matches_any_maintained_run": False,
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "maintained_family_summary": {
                "order": {"families": []},
                "query_document_signature": {"families": []},
                "query_document_second_query": {"families": []},
                "revealed_typed_query": {"families": []},
                "revealed_first_typed_query": {"families": []},
            },
        }

        rendered = MODULE.render_human_report(report)

        self.assertIn(
            "family note: the split bundle smart-query replay already exact-matches qmd replay, but smart-query default still diverges, maintained final order still diverges, and the maintained replay/query #2 seam is still open, so even exact smart-query/qmd-replay overlap is also non-closing evidence on this comparison.",
            rendered,
        )

    def test_render_human_report_surfaces_branch_selector_family_conflicts(self) -> None:
        report = {
            "split_bundle_dir": "split-bundle",
            "maintained_report_dir": "maintained-report",
            "split": {
                "order": ["beta.md", "epsilon.md"],
                "replay_order": ["beta.md", "epsilon.md"],
                "order_vs_replay_first_divergence": "none",
                "query_count": 4,
                "expansion_signature": ["lex: definition of retrieval"],
                "revealed_typed_query": [],
                "typed_plan_rows": [],
                "store_config_hash_match": None,
                "canonical_pre_workspace_digest": "a",
                "canonical_post_workspace_digest": "b",
                "canonical_pre_paths_digest": "c",
                "canonical_post_paths_digest": "d",
                "canonical_pre_manifest_structure_digest": "e",
                "canonical_post_manifest_structure_digest": "f",
                "canonical_pre_workspace_manifest_structure_digest": "e2",
                "canonical_post_workspace_manifest_structure_digest": "f2",
                "canonical_pre_manifest_content_digest": "g",
                "canonical_post_manifest_content_digest": "h",
                "canonical_pre_workspace_manifest_content_digest": "g2",
                "canonical_post_workspace_manifest_content_digest": "h2",
                "canonical_pre_models_digest": "i",
                "canonical_post_models_digest": "j",
                "canonical_command_context_digest": "k",
                "semantic_command_context_digest": "l",
                "canonical_pre_parsed_config_digest": "m",
                "canonical_post_parsed_config_digest": "n",
                "canonical_pre_store_collections_digest": "o",
                "canonical_post_store_collections_digest": "p",
            },
            "maintained_runs": [],
            "best_matches": {
                "order": {"run_label": "run-1", "order_first_divergence": "none"},
                "query_document_signature": {"run_label": "run-2", "first_divergence": "#2: ..."},
                "typed_plan_signature": {"run_label": "run-2", "typed_plan_signature_first_divergence": "#2: ..."},
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "exact_matches": {},
            "cache_reset": {
                "split": {"typed_plan_rows": []},
                "maintained_runs": [],
                "best_matches": {
                    "reset_order": {"run_label": "run-3", "first_divergence": "none"},
                    "reset_typed_plan_signature": {"run_label": "run-3", "first_divergence": "#1: ..."},
                },
                "maintained_family_summary": {
                    "reset_order": {
                        "families": [
                            {
                                "family_id": "reset-order-family-1",
                                "run_labels": ["run-3"],
                                "value_preview": "epsilon.md, beta.md",
                            }
                        ],
                        "run_to_family_id": {"run-3": "reset-order-family-1"},
                    },
                    "reset_typed_plan_signature": {
                        "families": [
                            {
                                "family_id": "reset-typed-plan-family-1",
                                "run_labels": ["run-3"],
                                "value_preview": "lex: retrieval | vec: retrieval importance",
                            }
                        ],
                        "run_to_family_id": {"run-3": "reset-typed-plan-family-1"},
                    },
                },
                "family_summary": {},
            },
            "family_summary": {
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "maintained_family_summary": {
                "order": {
                    "families": [
                        {
                            "family_id": "order-family-1",
                            "run_labels": ["run-1"],
                            "value_preview": "beta.md, epsilon.md",
                        }
                    ],
                    "run_to_family_id": {"run-1": "order-family-1"},
                },
                "query_document_signature": {
                    "families": [
                        {
                            "family_id": "replay-query-family-1",
                            "run_labels": ["run-2"],
                            "value_preview": "lex: retrieval | vec: retrieval importance",
                        }
                    ],
                    "run_to_family_id": {"run-2": "replay-query-family-1"},
                },
                "typed_plan_signature": {
                    "families": [
                        {
                            "family_id": "typed-plan-family-1",
                            "run_labels": ["run-2"],
                            "value_preview": "lex: retrieval | vec: retrieval importance",
                        }
                    ],
                    "run_to_family_id": {"run-2": "typed-plan-family-1"},
                },
            },
        }

        rendered = MODULE.render_human_report(report)

        self.assertIn("best cache-reset order match: run-3 (none)", rendered)
        self.assertIn("best cache-reset typed-plan-signature match: run-3 (#1: ...)", rendered)
        self.assertIn(
            "branch-selector note: the split bundle's best maintained matches still fan out across conflicting default/replay/reset families — default-order=order-family-1 [run-1]; replay-query=replay-query-family-1 [run-2]; default-typed-plan=typed-plan-family-1 [run-2]; cache-reset-order=reset-order-family-1 [run-3]; cache-reset-typed-plan=reset-typed-plan-family-1 [run-3] — so the active seam is still family selection across those paths rather than one coherent maintained branch.",
            rendered,
        )

    def test_render_human_report_surfaces_revealed_typed_query_matches(self) -> None:
        report = {
            "split_bundle_dir": "split-bundle",
            "maintained_report_dir": "maintained-report",
            "split": {
                "order": [],
                "replay_order": [],
                "order_vs_replay_first_divergence": "none",
                "query_count": None,
                "expansion_signature": [],
                "revealed_typed_query": [
                    "lex: definition of retrieval",
                    "vec: definition of retrieval in data processing",
                ],
                "store_config_hash_match": None,
                "canonical_pre_workspace_digest": "a",
                "canonical_post_workspace_digest": "b",
                "canonical_pre_paths_digest": "c",
                "canonical_post_paths_digest": "d",
                "canonical_pre_manifest_structure_digest": "e",
                "canonical_post_manifest_structure_digest": "f",
                "canonical_pre_manifest_content_digest": "g",
                "canonical_post_manifest_content_digest": "h",
                "canonical_pre_models_digest": "i",
                "canonical_post_models_digest": "j",
                "canonical_command_context_digest": "k",
                "semantic_command_context_digest": "l",
                "canonical_pre_parsed_config_digest": "m",
                "canonical_post_parsed_config_digest": "n",
                "canonical_pre_store_collections_digest": "o",
                "canonical_post_store_collections_digest": "p",
                "typed_plan_rows": [],
            },
            "maintained_runs": [
                {
                    "run_label": "run-1",
                    "order_first_divergence": "none",
                    "query_count": None,
                    "expansion_signature_first_divergence": "none",
                    "revealed_typed_query_first_divergence": "#2: vec: definition of retrieval and its importance != vec: definition of retrieval in data processing",
                    "typed_plan_signature_first_divergence": "none",
                    "typed_plan_hashes": [],
                    "typed_plan_comparison": {},
                    "canonical_pre_workspace_relation": "same",
                    "canonical_post_workspace_relation": "same",
                    "canonical_pre_paths_relation": "same",
                    "canonical_post_paths_relation": "same",
                    "canonical_pre_manifest_structure_relation": "same",
                    "canonical_post_manifest_structure_relation": "same",
                    "canonical_pre_manifest_content_relation": "same",
                    "canonical_post_manifest_content_relation": "same",
                    "canonical_pre_manifest_content_diff_paths": [],
                    "canonical_post_manifest_content_diff_paths": [],
                    "canonical_post_models_relation": "same",
                    "canonical_command_context_relation": "same",
                    "semantic_command_context_relation": "same",
                    "store_config_hash_match": None,
                    "canonical_pre_parsed_config_relation": "same",
                    "canonical_post_parsed_config_relation": "same",
                    "canonical_post_store_collections_relation": "same",
                    "pre_vector_index_table_relations": {},
                    "post_vector_index_table_relations": {},
                    "post_content_vectors_table_relation": {},
                    "semantic_command_context_normalizes_canonical_diff": False,
                }
            ],
            "best_matches": {
                "order": {},
                "expansion_signature": {},
                "typed_plan_signature": {},
                "revealed_typed_query": {
                    "run_label": "run-1",
                    "first_divergence": "#2: vec: definition of retrieval and its importance != vec: definition of retrieval in data processing",
                },
                "typed_plan_non_hyde_query": {},
                "typed_plan_second_non_hyde_query": {},
                "typed_plan_third_non_hyde_query": {},
                "typed_plan_hyde_text": {},
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "exact_matches": {
                "revealed_typed_query": None,
            },
            "cache_reset": {
                "split": {
                    "typed_plan_rows": [
                        {
                            "query_plan": [
                                "lex: definition of retrieval",
                                "lex: importance of retrieval",
                                "hyde: Understanding retrieval",
                            ]
                        }
                    ]
                },
                "maintained_runs": [],
                "best_matches": {
                    "reset_revealed_typed_query": {
                        "run_label": "run-2",
                        "first_divergence": "#1: lex: definition of retrieval != lex: importance of retrieval",
                    }
                },
                "maintained_family_summary": {
                    "reset_order": {"families": []},
                    "reset_typed_plan_signature": {"families": []},
                    "reset_typed_plan_non_hyde_query": {"families": []},
                    "reset_typed_plan_first_non_hyde_query": {"families": []},
                    "reset_typed_plan_second_non_hyde_query": {"families": []},
                    "reset_typed_plan_third_non_hyde_query": {"families": []},
                    "reset_typed_plan_hyde_text": {"families": []},
                    "reset_revealed_typed_query": {"families": []},
                },
                "family_summary": {
                    "split_reset_order_matches_any_maintained_run": False,
                    "split_reset_typed_plan_signature_matches_any_maintained_run": False,
                    "split_reset_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_first_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_second_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_third_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_hyde_text_matches_any_maintained_run": False,
                    "split_reset_revealed_first_typed_query_matches_any_maintained_run": False,
                    "split_reset_revealed_typed_query_matches_any_maintained_run": False,
                },
            },
            "family_summary": {
                "split_order_matches_any_maintained_run": True,
                "split_expansion_signature_matches_any_maintained_run": True,
                "split_typed_plan_signature_matches_any_maintained_run": True,
                "split_revealed_first_typed_query_matches_any_maintained_run": True,
                "split_revealed_second_typed_query_matches_any_maintained_run": False,
                "split_revealed_typed_query_matches_any_maintained_run": False,
                "split_typed_plan_non_hyde_query_matches_any_maintained_run": True,
                "split_typed_plan_first_non_hyde_query_matches_any_maintained_run": True,
                "split_typed_plan_second_non_hyde_query_matches_any_maintained_run": True,
                "split_typed_plan_third_non_hyde_query_matches_any_maintained_run": True,
                "split_typed_plan_hyde_text_matches_any_maintained_run": True,
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "maintained_family_summary": {
                "order": {"families": []},
                "expansion_signature": {"families": []},
                "typed_plan_signature": {"families": []},
                "typed_plan_non_hyde_query": {"families": []},
                "typed_plan_first_non_hyde_query": {"families": []},
                "typed_plan_second_non_hyde_query": {"families": []},
                "typed_plan_third_non_hyde_query": {"families": []},
                "typed_plan_hyde_text": {"families": []},
                "revealed_typed_query": {"families": []},
            },
        }

        rendered = MODULE.render_human_report(report)

        self.assertIn("split revealed typed query: lex: definition of retrieval | vec: definition of retrieval in data processing", rendered)
        self.assertIn("best revealed typed-query match: run-1 (#2: vec: definition of retrieval and its importance != vec: definition of retrieval in data processing)", rendered)
        self.assertIn("best cache-reset revealed typed-query match: run-2 (#1: lex: definition of retrieval != lex: importance of retrieval)", rendered)
        self.assertIn("exact revealed typed-query match present: no", rendered)
        self.assertIn("cache-reset exact maintained revealed typed-query match present: no", rendered)
        self.assertIn(
            "family note: the split bundle revealed request-side first typed query now matches a maintained family, but the second typed query is still its own family, so the maintained-versus-split residual is isolated to typed query #2 before HYDE text and before the cached typed-plan result is consumed.",
            rendered,
        )
        self.assertIn(
            "cache-reset family note: the split reset revealed request-side first typed query is currently its own family, so the post-reset residual is already visible at typed query #1 before HYDE text and before the cached typed-plan result is consumed.",
            rendered,
        )

    def test_render_human_report_surfaces_request_side_fourth_query_residual_when_first_three_queries_match(self) -> None:
        report = {
            "split_bundle_dir": "split-bundle",
            "maintained_report_dir": "maintained-report",
            "split": {
                "order": [],
                "replay_order": [],
                "order_vs_replay_first_divergence": "none",
                "query_count": None,
                "expansion_signature": [],
                "revealed_typed_query": [
                    "intent: retrieval",
                    "lex: definition of retrieval",
                    "vec: importance of retrieval",
                    "vec: use cases for retrieval",
                ],
                "store_config_hash_match": None,
                "canonical_pre_workspace_digest": "a",
                "canonical_post_workspace_digest": "b",
                "canonical_pre_paths_digest": "c",
                "canonical_post_paths_digest": "d",
                "canonical_pre_manifest_structure_digest": "e",
                "canonical_post_manifest_structure_digest": "f",
                "canonical_pre_manifest_content_digest": "g",
                "canonical_post_manifest_content_digest": "h",
                "canonical_pre_models_digest": "i",
                "canonical_post_models_digest": "j",
                "canonical_command_context_digest": "k",
                "semantic_command_context_digest": "l",
                "canonical_pre_parsed_config_digest": "m",
                "canonical_post_parsed_config_digest": "n",
                "canonical_pre_store_collections_digest": "o",
                "canonical_post_store_collections_digest": "p",
                "typed_plan_rows": [],
            },
            "maintained_runs": [],
            "best_matches": {
                "order": {},
                "expansion_signature": {},
                "typed_plan_signature": {},
                "revealed_typed_query": {
                    "run_label": "run-3",
                    "first_divergence": "#4: vec: use cases for retrieval != vec: retrieval in practice",
                },
                "revealed_fourth_typed_query": {
                    "run_label": "run-3",
                    "first_divergence": "#1: vec: use cases for retrieval != vec: retrieval in practice",
                },
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "exact_matches": {
                "revealed_typed_query": None,
            },
            "cache_reset": {
                "split": {},
                "maintained_runs": [],
                "best_matches": {},
                "maintained_family_summary": {
                    "reset_order": {"families": []},
                    "reset_typed_plan_signature": {"families": []},
                    "reset_typed_plan_non_hyde_query": {"families": []},
                    "reset_typed_plan_first_non_hyde_query": {"families": []},
                    "reset_typed_plan_second_non_hyde_query": {"families": []},
                    "reset_typed_plan_third_non_hyde_query": {"families": []},
                    "reset_typed_plan_fourth_non_hyde_query": {"families": []},
                    "reset_typed_plan_hyde_text": {"families": []},
                    "reset_revealed_typed_query": {"families": []},
                    "reset_revealed_hyde_text": {"families": []},
                },
                "family_summary": {
                    "split_reset_order_matches_any_maintained_run": False,
                    "split_reset_typed_plan_signature_matches_any_maintained_run": False,
                    "split_reset_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_first_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_second_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_third_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_fourth_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_hyde_text_matches_any_maintained_run": False,
                    "split_reset_revealed_typed_query_matches_any_maintained_run": False,
                    "split_reset_revealed_hyde_text_matches_any_maintained_run": False,
                },
            },
            "family_summary": {
                "split_order_matches_any_maintained_run": True,
                "split_expansion_signature_matches_any_maintained_run": True,
                "split_typed_plan_signature_matches_any_maintained_run": True,
                "split_revealed_first_typed_query_matches_any_maintained_run": True,
                "split_revealed_second_typed_query_matches_any_maintained_run": True,
                "split_revealed_third_typed_query_matches_any_maintained_run": True,
                "split_revealed_fourth_typed_query_matches_any_maintained_run": False,
                "split_revealed_typed_query_matches_any_maintained_run": False,
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "maintained_family_summary": {
                "order": {"families": []},
                "expansion_signature": {"families": []},
                "typed_plan_signature": {"families": []},
                "revealed_typed_query": {"families": []},
                "revealed_first_typed_query": {"families": []},
                "revealed_second_typed_query": {"families": []},
                "revealed_third_typed_query": {"families": []},
                "revealed_fourth_typed_query": {"families": []},
                "revealed_hyde_text": {"families": []},
            },
        }

        rendered = MODULE.render_human_report(report)

        self.assertIn(
            "best revealed fourth typed-query match: run-3 (#1: vec: use cases for retrieval != vec: retrieval in practice)",
            rendered,
        )
        self.assertIn("exact revealed fourth typed-query match present: no", rendered)
        self.assertIn(
            "family note: the split bundle revealed request-side third typed query now matches a maintained family, but the fourth typed query is still its own family, so the maintained-versus-split residual is isolated to typed query #4 before HYDE text and before the cached typed-plan result is consumed.",
            rendered,
        )

    def test_render_human_report_surfaces_semantic_command_context_family_summary(self) -> None:
        report = {
            "split_bundle_dir": "split-bundle",
            "maintained_report_dir": "maintained-report",
            "split": {
                "order": [],
                "replay_order": [],
                "order_vs_replay_first_divergence": "none",
                "query_count": None,
                "expansion_signature": [],
                "store_config_hash_match": None,
                "canonical_pre_workspace_digest": "a",
                "canonical_post_workspace_digest": "b",
                "canonical_pre_paths_digest": "c",
                "canonical_post_paths_digest": "d",
                "canonical_pre_manifest_structure_digest": "e",
                "canonical_post_manifest_structure_digest": "f",
                "canonical_pre_manifest_content_digest": "g",
                "canonical_post_manifest_content_digest": "h",
                "canonical_pre_models_digest": "i",
                "canonical_post_models_digest": "j",
                "canonical_command_context_digest": "k",
                "semantic_command_context_digest": "l",
                "canonical_pre_parsed_config_digest": "m",
                "canonical_post_parsed_config_digest": "n",
                "canonical_pre_store_collections_digest": "o",
                "canonical_post_store_collections_digest": "p",
                "typed_plan_rows": [],
            },
            "maintained_runs": [],
            "best_matches": {
                "order": {"run_label": "run-1", "order_first_divergence": "none"},
                "expansion_signature": {"run_label": "run-1", "expansion_signature_first_divergence": "none"},
                "typed_plan_signature": {"run_label": "run-1", "typed_plan_signature_first_divergence": "none"},
                "typed_plan_hyde_text": {
                    "run_label": "run-2",
                    "first_divergence": "#3: search != users",
                    "shared_prefix_length": 2,
                    "similarity_ratio": 0.625,
                },
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {
                    "run_label": "run-1",
                    "relation": "same",
                    "diff_path_count": 0,
                    "order_family_id": "order-family-1",
                    "expansion_signature_family_id": "expansion-signature-family-1",
                    "typed_plan_signature_family_id": "typed-plan-signature-family-1",
                },
            },
            "exact_matches": {
                "order": ["run-1"],
                "expansion_signature": ["run-1"],
                "typed_plan_signature": ["run-1"],
                "pre_vector_index_semantics": None,
                "post_vector_index_semantics": None,
                "semantic_command_context": ["run-1"],
            },
            "cache_reset": {
                "split": {},
                "maintained_runs": [],
                "maintained_family_summary": {
                    "reset_order": {"families": []},
                    "reset_typed_plan_signature": {"families": []},
                },
                "family_summary": {
                    "split_reset_order_matches_any_maintained_run": False,
                    "split_reset_typed_plan_signature_matches_any_maintained_run": False,
                },
            },
            "family_summary": {
                "split_order_matches_any_maintained_run": True,
                "split_expansion_signature_matches_any_maintained_run": True,
                "split_typed_plan_signature_matches_any_maintained_run": True,
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {
                    "all_runs_share_same_relation": True,
                    "all_runs_share_same_diff_paths": True,
                    "relation_groups": {"same": ["run-1"]},
                    "diff_path_families": [],
                },
            },
            "maintained_family_summary": {
                "order": {"families": []},
                "expansion_signature": {"families": []},
                "typed_plan_signature": {"families": []},
            },
        }

        rendered = MODULE.render_human_report(report)

        self.assertIn("best semantic qmd command-context match: run-1 (same; diff-paths=0", rendered)
        self.assertIn("exact semantic qmd command-context match present: yes", rendered)
        self.assertIn(
            "semantic command-context family note: every maintained run has the same semantic qmd command-context relation to split (same)",
            rendered,
        )
        self.assertIn("cache-reset exact maintained order match present: no", rendered)
        self.assertIn("cache-reset exact maintained typed-plan-signature match present: no", rendered)

    def test_render_human_report_surfaces_manifest_and_models_family_summary(self) -> None:
        report = {
            "split_bundle_dir": "split-bundle",
            "maintained_report_dir": "maintained-report",
            "split": {
                "order": [],
                "replay_order": [],
                "order_vs_replay_first_divergence": "none",
                "query_count": None,
                "expansion_signature": [],
                "store_config_hash_match": None,
                "canonical_pre_workspace_digest": "a",
                "canonical_post_workspace_digest": "b",
                "canonical_pre_paths_digest": "c",
                "canonical_post_paths_digest": "d",
                "canonical_pre_manifest_structure_digest": "e",
                "canonical_post_manifest_structure_digest": "f",
                "canonical_pre_manifest_content_digest": "g",
                "canonical_post_manifest_content_digest": "h",
                "canonical_pre_models_digest": "i",
                "canonical_post_models_digest": "j",
                "canonical_command_context_digest": "k",
                "semantic_command_context_digest": "l",
                "canonical_pre_parsed_config_digest": "m",
                "canonical_post_parsed_config_digest": "n",
                "canonical_pre_store_collections_digest": "o",
                "canonical_post_store_collections_digest": "p",
                "typed_plan_rows": [],
            },
            "maintained_runs": [],
            "best_matches": {
                "order": {"run_label": "run-1", "order_first_divergence": "none"},
                "expansion_signature": {"run_label": "run-1", "expansion_signature_first_divergence": "none"},
                "typed_plan_signature": {"run_label": "run-1", "typed_plan_signature_first_divergence": "none"},
                "typed_plan_hyde_text": {
                    "run_label": "run-2",
                    "first_divergence": "#3: search != users",
                    "shared_prefix_length": 2,
                    "similarity_ratio": 0.625,
                },
                "pre_manifest_content": {
                    "run_label": "run-2",
                    "relation": "same",
                    "diff_path_count": 0,
                    "order_family_id": "order-family-1",
                    "expansion_signature_family_id": "expansion-signature-family-1",
                    "typed_plan_signature_family_id": "typed-plan-signature-family-1",
                },
                "post_manifest_content": {
                    "run_label": "run-3",
                    "relation": "different",
                    "diff_path_count": 1,
                    "order_family_id": "order-family-2",
                    "expansion_signature_family_id": "expansion-signature-family-2",
                    "typed_plan_signature_family_id": "typed-plan-signature-family-2",
                },
                "pre_workspace_manifest_content": {
                    "run_label": "run-2",
                    "relation": "same",
                    "diff_path_count": 0,
                    "order_family_id": "order-family-1",
                    "expansion_signature_family_id": "expansion-signature-family-1",
                    "typed_plan_signature_family_id": "typed-plan-signature-family-1",
                },
                "post_workspace_manifest_content": {
                    "run_label": "run-3",
                    "relation": "different",
                    "diff_path_count": 1,
                    "order_family_id": "order-family-2",
                    "expansion_signature_family_id": "expansion-signature-family-2",
                    "typed_plan_signature_family_id": "typed-plan-signature-family-2",
                },
                "pre_models": {
                    "run_label": "run-2",
                    "relation": "same",
                    "diff_path_count": 0,
                    "order_family_id": "order-family-1",
                    "expansion_signature_family_id": "expansion-signature-family-1",
                    "typed_plan_signature_family_id": "typed-plan-signature-family-1",
                },
                "post_models": {
                    "run_label": "run-3",
                    "relation": "different",
                    "diff_path_count": 1,
                    "order_family_id": "order-family-2",
                    "expansion_signature_family_id": "expansion-signature-family-2",
                    "typed_plan_signature_family_id": "typed-plan-signature-family-2",
                },
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "exact_matches": {
                "order": ["run-1"],
                "expansion_signature": ["run-1"],
                "typed_plan_signature": ["run-1"],
                "pre_manifest_content": ["run-2"],
                "post_manifest_content": None,
                "pre_workspace_manifest_content": ["run-2"],
                "post_workspace_manifest_content": None,
                "pre_models": ["run-2"],
                "post_models": None,
                "pre_vector_index_semantics": None,
                "post_vector_index_semantics": None,
                "semantic_command_context": None,
            },
            "cache_reset": {
                "split": {},
                "maintained_runs": [],
                "maintained_family_summary": {
                    "reset_order": {"families": []},
                    "reset_typed_plan_signature": {"families": []},
                },
                "family_summary": {
                    "split_reset_order_matches_any_maintained_run": False,
                    "split_reset_typed_plan_signature_matches_any_maintained_run": False,
                },
            },
            "family_summary": {
                "split_order_matches_any_maintained_run": True,
                "split_expansion_signature_matches_any_maintained_run": True,
                "split_typed_plan_signature_matches_any_maintained_run": True,
                "pre_manifest_content": {
                    "all_runs_share_same_relation": True,
                    "all_runs_share_same_diff_paths": True,
                    "relation_groups": {"same": ["run-2", "run-3"]},
                    "maintained_family_alignment": {
                        "order": {"exact_one_to_one": True},
                        "expansion_signature": {"exact_one_to_one": False},
                        "typed_plan_signature": {"exact_one_to_one": False},
                    },
                    "diff_path_families": [],
                },
                "post_manifest_content": {
                    "all_runs_share_same_relation": False,
                    "all_runs_share_same_diff_paths": False,
                    "relation_groups": {},
                    "maintained_family_alignment": {},
                    "diff_path_families": [
                        {
                            "family_id": "manifest-family-1",
                            "run_labels": ["run-3"],
                            "diff_paths": ["prompts/default.txt"],
                            "order_family_ids": ["order-family-2"],
                            "expansion_signature_family_ids": ["expansion-signature-family-2"],
                            "typed_plan_signature_family_ids": ["typed-plan-signature-family-2"],
                        }
                    ],
                },
                "pre_workspace_manifest_content": {
                    "all_runs_share_same_relation": True,
                    "all_runs_share_same_diff_paths": True,
                    "relation_groups": {"same": ["run-2", "run-3"]},
                    "maintained_family_alignment": {
                        "order": {"exact_one_to_one": True},
                        "expansion_signature": {"exact_one_to_one": True},
                        "typed_plan_signature": {"exact_one_to_one": False},
                    },
                    "diff_path_families": [],
                },
                "post_workspace_manifest_content": {
                    "all_runs_share_same_relation": False,
                    "all_runs_share_same_diff_paths": False,
                    "relation_groups": {},
                    "maintained_family_alignment": {},
                    "diff_path_families": [
                        {
                            "family_id": "workspace-manifest-family-1",
                            "run_labels": ["run-3"],
                            "diff_paths": ["fixtures/corpus-vsearch-query-shaped/zeta.md"],
                            "order_family_ids": ["order-family-2"],
                            "expansion_signature_family_ids": ["expansion-signature-family-2"],
                            "typed_plan_signature_family_ids": ["typed-plan-signature-family-2"],
                        }
                    ],
                },
                "pre_models": {
                    "all_runs_share_same_relation": True,
                    "all_runs_share_same_diff_paths": True,
                    "relation_groups": {"same": ["run-2", "run-3"]},
                    "maintained_family_alignment": {},
                    "diff_path_families": [],
                },
                "post_models": {
                    "all_runs_share_same_relation": False,
                    "all_runs_share_same_diff_paths": False,
                    "relation_groups": {},
                    "maintained_family_alignment": {
                        "order": {"exact_one_to_one": False},
                        "expansion_signature": {"exact_one_to_one": True},
                        "typed_plan_signature": {"exact_one_to_one": True},
                    },
                    "diff_path_families": [
                        {
                            "family_id": "models-family-1",
                            "run_labels": ["run-3"],
                            "diff_paths": ["models/summary.json"],
                            "order_family_ids": ["order-family-2"],
                            "expansion_signature_family_ids": ["expansion-signature-family-2"],
                            "typed_plan_signature_family_ids": ["typed-plan-signature-family-2"],
                        }
                    ],
                },
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "maintained_family_summary": {
                "order": {"families": []},
                "expansion_signature": {"families": []},
                "typed_plan_signature": {"families": []},
            },
        }

        rendered = MODULE.render_human_report(report)

        self.assertIn("best pre-query qmd-home manifest-content match: run-2 (same; diff-paths=0", rendered)
        self.assertIn("best pre-query workspace-manifest-content match: run-2 (same; diff-paths=0", rendered)
        self.assertIn("best post-query workspace-manifest-content match: run-3 (different; diff-paths=1", rendered)
        self.assertIn("best post-query models-summary match: run-3 (different; diff-paths=1", rendered)
        self.assertIn("exact pre-query manifest-content match present: yes", rendered)
        self.assertIn("exact post-query manifest-content match present: no", rendered)
        self.assertIn("exact pre-query workspace-manifest-content match present: yes", rendered)
        self.assertIn("exact post-query workspace-manifest-content match present: no", rendered)
        self.assertIn("exact pre-query models-summary match present: yes", rendered)
        self.assertIn("exact post-query models-summary match present: no", rendered)
        self.assertIn(
            "workspace-manifest family note: every maintained run has the same pre-query workspace-manifest content relation to split (same)",
            rendered,
        )
        self.assertIn(
            "pre-query workspace-manifest family alignment: final-order=yes; expansion-signature=yes; typed-plan-signature=no",
            rendered,
        )
        self.assertIn(
            "post-query workspace-manifest diff-path families: workspace-manifest-family-1 [run-3]: fixtures/corpus-vsearch-query-shaped/zeta.md [order=order-family-2; expansion=expansion-signature-family-2; typed-plan=typed-plan-signature-family-2]",
            rendered,
        )
        self.assertIn(
            "manifest-content family note: every maintained run has the same pre-query qmd-home manifest-content relation to split (same)",
            rendered,
        )
        self.assertIn(
            "pre-query qmd-home manifest-content family alignment: final-order=yes; expansion-signature=no; typed-plan-signature=no",
            rendered,
        )
        self.assertIn(
            "post-query qmd-home manifest-content diff-path families: manifest-family-1 [run-3]: prompts/default.txt [order=order-family-2; expansion=expansion-signature-family-2; typed-plan=typed-plan-signature-family-2]",
            rendered,
        )
        self.assertIn(
            "models family note: every maintained run has the same pre-query models summary relation to split (same)",
            rendered,
        )
        self.assertIn(
            "post-query models family alignment: final-order=no; expansion-signature=yes; typed-plan-signature=yes",
            rendered,
        )
        self.assertIn(
            "post-query models diff-path families: models-family-1 [run-3]: models/summary.json [order=order-family-2; expansion=expansion-signature-family-2; typed-plan=typed-plan-signature-family-2]",
            rendered,
        )

    def test_render_human_report_surfaces_same_hash_new_result_cache_rows(self) -> None:
        report = {
            "split_bundle_dir": "split-bundle",
            "maintained_report_dir": "maintained-report",
            "split": {
                "order": [],
                "replay_order": [],
                "order_vs_replay_first_divergence": "none",
                "query_count": None,
                "expansion_signature": [],
                "store_config_hash_match": None,
                "canonical_pre_workspace_digest": "a",
                "canonical_post_workspace_digest": "b",
                "canonical_pre_paths_digest": "c",
                "canonical_post_paths_digest": "d",
                "canonical_pre_manifest_structure_digest": "e",
                "canonical_post_manifest_structure_digest": "f",
                "canonical_pre_manifest_content_digest": "g",
                "canonical_post_manifest_content_digest": "h",
                "canonical_pre_models_digest": "i",
                "canonical_post_models_digest": "j",
                "canonical_command_context_digest": "k",
                "semantic_command_context_digest": "l",
                "canonical_pre_parsed_config_digest": "m",
                "canonical_post_parsed_config_digest": "n",
                "canonical_pre_store_collections_digest": "o",
                "canonical_post_store_collections_digest": "p",
                "typed_plan_rows": [],
            },
            "maintained_runs": [],
            "best_matches": {
                "order": {},
                "expansion_signature": {},
                "typed_plan_signature": {},
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "exact_matches": {},
            "cache_reset": {
                "split": {
                    "order_first_divergence": "#2: beta.md != gamma.md",
                    "revealed_typed_query_first_divergence": "#2: vec:a != vec:b",
                    "reset_revealed_hyde_text": None,
                    "typed_plan_signature_first_divergence": "#2: vec:a != vec:b",
                    "typed_plan_source": "llm-cache-first-row",
                    "llm_cache_column_inventory_comparison": {
                        "llm_cache_row_columns_relation": "different",
                        "llm_cache_row_columns": {
                            "left": ["created_at", "hash", "result"],
                            "right": ["created_at", "hash", "request_json", "result", "rowid"],
                        },
                        "llm_cache_extra_columns_relation": "different",
                        "llm_cache_extra_columns": {
                            "left": [],
                            "right": ["request_json"],
                        },
                    },
                    "typed_plan_comparison": {
                        "same_hash_different_result_digest": True,
                        "llm_cache_row_columns_relation": "different",
                        "llm_cache_row_columns": {
                            "left": ["created_at", "hash", "result"],
                            "right": ["created_at", "hash", "result", "rowid"],
                        },
                        "llm_cache_extra_columns_relation": "same",
                        "llm_cache_extra_columns": {"left": [], "right": []},
                        "hyde_query_previews": {},
                    },
                    "llm_cache_row_counts": {
                        "after_default_query": 7,
                        "after_reset_before_query": 0,
                        "after_reset_query": 13,
                    },
                    "llm_cache_result_delta": {
                        "removed_after_reset": 7,
                        "new_after_reset_post_snapshot": 13,
                    },
                    "llm_cache_hash_reuse": {
                        "shared_hash_count": 7,
                        "same_hash_different_result_count": 1,
                        "same_hash_different_result_rows": [
                            {
                                "hash_prefix": "55e6a4cc06cf",
                                "default": {
                                    "kind": "typed-query-plan",
                                    "query_signature": [
                                        "lex:definition+retrieval",
                                        "vec:definition+importance+retrieval",
                                    ],
                                    "result_digest_prefix": "e853d1b86b40",
                                },
                                "reset": {
                                    "kind": "typed-query-plan",
                                    "query_signature": [
                                        "lex:definition+retrieval",
                                        "lex:importance+retrieval",
                                        "vec:definition+retrieval+data",
                                    ],
                                    "result_digest_prefix": "90e2400a00cf",
                                },
                            }
                        ],
                    },
                    "canonical_manifest_structure_relation": "same",
                    "canonical_models_relation": "same",
                    "canonical_command_context_digest": "cmd",
                    "semantic_command_context_digest": "sem",
                    "canonical_parsed_config_relation": "same",
                    "canonical_store_config_relation": "same",
                    "store_config_hash_match": "same",
                },
                "maintained_runs": [],
                "maintained_family_summary": {
                    "reset_order": {"families": []},
                    "reset_typed_plan_signature": {"families": []},
                },
                "family_summary": {
                    "split_reset_order_matches_any_maintained_run": False,
                    "split_reset_typed_plan_signature_matches_any_maintained_run": False,
                    "split_reset_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_first_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_second_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_third_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_fourth_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_hyde_text_matches_any_maintained_run": False,
                    "split_reset_revealed_hyde_text_matches_any_maintained_run": False,
                },
            },
            "family_summary": {
                "split_order_matches_any_maintained_run": True,
                "split_expansion_signature_matches_any_maintained_run": True,
                "split_typed_plan_signature_matches_any_maintained_run": True,
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "maintained_family_summary": {
                "order": {"families": []},
                "expansion_signature": {"families": []},
                "typed_plan_signature": {"families": []},
            },
        }

        rendered = MODULE.render_human_report(report)

        self.assertIn("shared-hashes=7; shared-hash-different-result=1", rendered)
        self.assertIn("split llm-cache row columns inventory: different; default=['created_at', 'hash', 'result'] | reset=['created_at', 'hash', 'request_json', 'result', 'rowid']", rendered)
        self.assertIn("split llm-cache extra columns inventory: different; default=<none> | reset=['request_json']", rendered)
        self.assertIn("split typed-plan llm-cache row columns: different; default=['created_at', 'hash', 'result'] | reset=['created_at', 'hash', 'result', 'rowid']", rendered)
        self.assertIn("split typed-plan llm-cache extra columns: same; default=<none> | reset=<none>", rendered)
        self.assertIn("split same-hash/new-result rows: 55e6a4cc06cf [input-capture=missing-both]: default=typed-query-plan; signature=lex:definition+retrieval | vec:definition+importance+retrieval; digest=e853d1b86b40 -> reset=typed-query-plan; signature=lex:definition+retrieval | lex:importance+retrieval | vec:definition+retrieval+data; digest=90e2400a00cf", rendered)

    def test_render_human_report_surfaces_cache_reset_family_note_for_order_only_match(self) -> None:
        report = {
            "split_bundle_dir": "split-bundle",
            "maintained_report_dir": "maintained-report",
            "split": {
                "order": [],
                "replay_order": [],
                "order_vs_replay_first_divergence": "none",
                "query_count": None,
                "expansion_signature": [],
                "store_config_hash_match": None,
                "canonical_pre_workspace_digest": "a",
                "canonical_post_workspace_digest": "b",
                "canonical_pre_paths_digest": "c",
                "canonical_post_paths_digest": "d",
                "canonical_pre_manifest_structure_digest": "e",
                "canonical_post_manifest_structure_digest": "f",
                "canonical_pre_manifest_content_digest": "g",
                "canonical_post_manifest_content_digest": "h",
                "canonical_pre_models_digest": "i",
                "canonical_post_models_digest": "j",
                "canonical_command_context_digest": "k",
                "semantic_command_context_digest": "l",
                "canonical_pre_parsed_config_digest": "m",
                "canonical_post_parsed_config_digest": "n",
                "canonical_pre_store_collections_digest": "o",
                "canonical_post_store_collections_digest": "p",
                "typed_plan_rows": [],
            },
            "maintained_runs": [],
            "best_matches": {
                "order": {},
                "expansion_signature": {},
                "typed_plan_signature": {},
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "exact_matches": {},
            "cache_reset": {
                "split": {},
                "maintained_runs": [],
                "maintained_family_summary": {
                    "reset_order": {
                        "families": [
                            {
                                "family_id": "reset-order-family-1",
                                "run_labels": ["run-2"],
                                "value_preview": "epsilon.md, beta.md",
                            }
                        ]
                    },
                    "reset_typed_plan_signature": {"families": []},
                    "reset_typed_plan_non_hyde_query": {"families": []},
                    "reset_typed_plan_first_non_hyde_query": {"families": []},
                    "reset_typed_plan_second_non_hyde_query": {"families": []},
                    "reset_typed_plan_hyde_text": {"families": []},
                },
                "family_summary": {
                    "split_reset_order_matches_any_maintained_run": True,
                    "split_reset_typed_plan_signature_matches_any_maintained_run": False,
                    "split_reset_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_first_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_second_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_hyde_text_matches_any_maintained_run": False,
                },
            },
            "family_summary": {
                "split_order_matches_any_maintained_run": True,
                "split_expansion_signature_matches_any_maintained_run": True,
                "split_typed_plan_signature_matches_any_maintained_run": True,
                "split_typed_plan_first_non_hyde_query_matches_any_maintained_run": True,
                "split_typed_plan_second_non_hyde_query_matches_any_maintained_run": False,
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "maintained_family_summary": {
                "order": {"families": []},
                "expansion_signature": {"families": []},
                "typed_plan_signature": {"families": []},
                "typed_plan_first_non_hyde_query": {"families": []},
                "typed_plan_second_non_hyde_query": {"families": []},
            },
        }

        rendered = MODULE.render_human_report(report)

        self.assertIn("maintained cache-reset order families: reset-order-family-1 [run-2]: epsilon.md, beta.md", rendered)
        self.assertIn("cache-reset exact maintained order match present: yes", rendered)
        self.assertIn("cache-reset exact maintained typed-plan-signature match present: no", rendered)
        self.assertIn("cache-reset exact maintained typed-plan non-hyde-query match present: no", rendered)
        self.assertIn("cache-reset exact maintained typed-plan first non-hyde-query match present: no", rendered)
        self.assertIn("cache-reset exact maintained typed-plan second non-hyde-query match present: no", rendered)
        self.assertIn("cache-reset exact maintained typed-plan hyde-text match present: no", rendered)
        self.assertIn(
            "cache-reset family note: the split reset order now matches a maintained reset family, but the split reset typed-plan signature is still its own family.",
            rendered,
        )
        self.assertIn(
            "cache-reset family note: even when the split reset order overlaps a maintained reset family, the split reset first non-hyde typed query is still its own family, so the surviving residual already starts at the very first typed query.",
            rendered,
        )
        self.assertIn(
            "cache-reset family note: even when the split reset order overlaps a maintained reset family, the split reset non-hyde typed-query text is still its own family, so the remaining residual starts before hyde prose.",
            rendered,
        )

    def test_render_human_report_surfaces_order_and_cache_reset_evidence(self) -> None:
        report = {
            "split_bundle_dir": "split-bundle",
            "maintained_report_dir": "maintained-report",
            "split": {
                "order": ["zeta.md", "epsilon.md"],
                "replay_order": [],
                "order_vs_replay_first_divergence": "none",
                "query_count": None,
                "expansion_signature": [],
                "store_config_hash_match": None,
                "canonical_pre_workspace_digest": "a",
                "canonical_post_workspace_digest": "b",
                "canonical_pre_paths_digest": "c",
                "canonical_post_paths_digest": "d",
                "canonical_pre_manifest_structure_digest": "e",
                "canonical_post_manifest_structure_digest": "f",
                "canonical_pre_manifest_content_digest": "g",
                "canonical_post_manifest_content_digest": "h",
                "canonical_pre_models_digest": "i",
                "canonical_post_models_digest": "j",
                "canonical_command_context_digest": "k",
                "semantic_command_context_digest": "l",
                "canonical_pre_parsed_config_digest": "m",
                "canonical_post_parsed_config_digest": "n",
                "canonical_pre_store_collections_digest": "o",
                "canonical_post_store_collections_digest": "p",
                "typed_plan_rows": [],
            },
            "maintained_runs": [],
            "best_matches": {
                "order": {
                    "run_label": "run-1",
                    "order_first_divergence": "#1: epsilon.md != zeta.md",
                    "maintained_value_preview": "epsilon.md, beta.md",
                },
                "expansion_signature": {},
                "typed_plan_signature": {},
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "cache_reset": {
                "split": {
                    "reset_order": ["epsilon.md", "beta.md"],
                    "order_first_divergence": "#1: zeta.md != epsilon.md",
                    "typed_plan_rows": [
                        {
                            "query_signature": [
                                "lex:definition+retrieval",
                                "vec:definition+importance+retrieval",
                            ]
                        }
                    ],
                },
                "best_matches": {
                    "reset_order": {
                        "run_label": "run-2",
                        "first_divergence": "none",
                        "maintained_value_preview": "epsilon.md, beta.md",
                    },
                    "reset_typed_plan_signature": {
                        "run_label": "run-3",
                        "first_divergence": "#2: vec:definition+retrieval+data != vec:definition+importance+retrieval",
                        "maintained_value_preview": "lex:definition+retrieval | vec:definition+retrieval+data",
                    },
                },
                "maintained_runs": [],
                "maintained_family_summary": {"reset_order": {"families": []}},
                "family_summary": {},
            },
            "exact_matches": {},
            "family_summary": {
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "maintained_family_summary": {
                "order": {"families": []},
                "expansion_signature": {"families": []},
                "typed_plan_signature": {"families": []},
            },
        }

        rendered = MODULE.render_human_report(report)

        self.assertIn("best order match: run-1 (#1: epsilon.md != zeta.md)", rendered)
        self.assertIn(
            "order evidence: split=zeta.md | epsilon.md; best-maintained[run-1]=epsilon.md, beta.md",
            rendered,
        )
        self.assertIn("split qmd-after-reset order: epsilon.md, beta.md", rendered)
        self.assertIn("split qmd vs qmd-after-reset divergence: #1: zeta.md != epsilon.md", rendered)
        self.assertIn("best cache-reset order match: run-2 (none)", rendered)
        self.assertIn(
            "cache-reset order evidence: split=epsilon.md | beta.md; best-maintained[run-2]=epsilon.md, beta.md",
            rendered,
        )
        self.assertIn(
            "best cache-reset typed-plan-signature match: run-3 (#2: vec:definition+retrieval+data != vec:definition+importance+retrieval)",
            rendered,
        )
        self.assertIn(
            "cache-reset typed-plan-signature evidence: split=lex:definition+retrieval | vec:definition+importance+retrieval; best-maintained[run-3]=lex:definition+retrieval | vec:definition+retrieval+data",
            rendered,
        )

    def test_render_human_report_surfaces_later_non_hyde_residual_when_first_query_matches(self) -> None:
        report = {
            "split_bundle_dir": "split-bundle",
            "maintained_report_dir": "maintained-report",
            "split": {
                "order": [],
                "replay_order": [],
                "order_vs_replay_first_divergence": "none",
                "query_count": None,
                "expansion_signature": [],
                "store_config_hash_match": None,
                "canonical_pre_workspace_digest": "a",
                "canonical_post_workspace_digest": "b",
                "canonical_pre_paths_digest": "c",
                "canonical_post_paths_digest": "d",
                "canonical_pre_manifest_structure_digest": "e",
                "canonical_post_manifest_structure_digest": "f",
                "canonical_pre_manifest_content_digest": "g",
                "canonical_post_manifest_content_digest": "h",
                "canonical_pre_models_digest": "i",
                "canonical_post_models_digest": "j",
                "canonical_command_context_digest": "k",
                "semantic_command_context_digest": "l",
                "canonical_pre_parsed_config_digest": "m",
                "canonical_post_parsed_config_digest": "n",
                "canonical_pre_store_collections_digest": "o",
                "canonical_post_store_collections_digest": "p",
                "typed_plan_rows": [],
            },
            "maintained_runs": [],
            "best_matches": {
                "order": {},
                "expansion_signature": {},
                "typed_plan_signature": {},
                "typed_plan_non_hyde_query": {
                    "run_label": "run-1",
                    "first_divergence": "#2: vec: definition of retrieval and its importance != vec: definition of retrieval in data processing",
                },
                "typed_plan_hyde_text": {
                    "run_label": "run-2",
                    "first_divergence": "#2: retrieval != ranking",
                    "shared_prefix_length": 1,
                    "similarity_ratio": 0.167,
                },
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "exact_matches": {},
            "cache_reset": {
                "split": {
                    "typed_plan_rows": [
                        {
                            "query_plan": [
                                "lex: definition of retrieval",
                                "lex: importance of retrieval",
                                "hyde: Understanding retrieval",
                            ]
                        }
                    ]
                },
                "maintained_runs": [],
                "best_matches": {
                    "reset_typed_plan_non_hyde_query": {
                        "run_label": "run-2",
                        "first_divergence": "#2: vec: definition of retrieval in data processing != lex: importance of retrieval",
                    },
                    "reset_typed_plan_second_non_hyde_query": {
                        "run_label": "run-2",
                        "first_divergence": "#1: vec: definition of retrieval in data processing != lex: importance of retrieval",
                        "maintained_value_preview": "vec: definition of retrieval in data processing",
                    },
                    "reset_typed_plan_hyde_text": {
                        "run_label": "run-1",
                        "first_divergence": "#2: retrieval != ranking",
                        "shared_prefix_length": 1,
                        "similarity_ratio": 0.471,
                    },
                },
                "maintained_family_summary": {
                    "reset_order": {"families": []},
                    "reset_typed_plan_signature": {"families": []},
                    "reset_typed_plan_non_hyde_query": {"families": []},
                    "reset_typed_plan_first_non_hyde_query": {"families": []},
                    "reset_typed_plan_second_non_hyde_query": {"families": []},
                    "reset_typed_plan_hyde_text": {"families": []},
                },
                "family_summary": {
                    "split_reset_order_matches_any_maintained_run": False,
                    "split_reset_typed_plan_signature_matches_any_maintained_run": False,
                    "split_reset_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_first_non_hyde_query_matches_any_maintained_run": True,
                    "split_reset_typed_plan_second_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_hyde_text_matches_any_maintained_run": False,
                },
            },
            "family_summary": {
                "split_order_matches_any_maintained_run": True,
                "split_expansion_signature_matches_any_maintained_run": True,
                "split_typed_plan_signature_matches_any_maintained_run": False,
                "split_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                "split_typed_plan_first_non_hyde_query_matches_any_maintained_run": True,
                "split_typed_plan_second_non_hyde_query_matches_any_maintained_run": False,
                "split_typed_plan_hyde_text_matches_any_maintained_run": False,
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "maintained_family_summary": {
                "order": {"families": []},
                "expansion_signature": {"families": []},
                "typed_plan_signature": {"families": []},
                "typed_plan_non_hyde_query": {"families": []},
                "typed_plan_first_non_hyde_query": {"families": []},
                "typed_plan_second_non_hyde_query": {"families": []},
                "typed_plan_hyde_text": {"families": []},
            },
        }

        rendered = MODULE.render_human_report(report)

        self.assertIn("best cache-reset typed-plan non-hyde-query match: run-2 (#2: vec: definition of retrieval in data processing != lex: importance of retrieval)", rendered)
        self.assertIn("best cache-reset typed-plan second non-hyde-query match: run-2 (#1: vec: definition of retrieval in data processing != lex: importance of retrieval)", rendered)
        self.assertIn(
            "cache-reset raw typed-plan query-#2 evidence: split=lex: importance of retrieval; best-maintained[run-2]=vec: definition of retrieval in data processing",
            rendered,
        )
        self.assertIn("best cache-reset typed-plan hyde-text match: run-1 (ratio=0.471; prefix=1; divergence=#2: retrieval != ranking)", rendered)
        self.assertIn("best typed-plan non-hyde-query match: run-1 (#2: vec: definition of retrieval and its importance != vec: definition of retrieval in data processing)", rendered)
        self.assertIn("best typed-plan second non-hyde-query match: <none> (<none>)", rendered)
        self.assertIn("best typed-plan hyde-text match: run-2 (ratio=0.167; prefix=1; divergence=#2: retrieval != ranking)", rendered)
        self.assertIn("exact typed-plan first non-hyde-query match present: yes", rendered)
        self.assertIn("exact typed-plan second non-hyde-query match present: no", rendered)
        self.assertIn(
            "family note: the split bundle first non-hyde typed query now matches a maintained family, but the second non-hyde typed query is still its own family, so the surviving residual is isolated to typed query #2.",
            rendered,
        )

    def test_render_human_report_surfaces_raw_query_two_evidence_for_request_and_typed_plan(self) -> None:
        report = {
            "split_bundle_dir": "split-bundle",
            "maintained_report_dir": "maintained-report",
            "split": {
                "order": [],
                "replay_order": [],
                "order_vs_replay_first_divergence": "none",
                "query_count": None,
                "expansion_signature": [],
                "revealed_typed_query": [
                    "lex: definition of retrieval",
                    "lex: importance of retrieval",
                ],
                "store_config_hash_match": None,
                "canonical_pre_workspace_digest": "a",
                "canonical_post_workspace_digest": "b",
                "canonical_pre_paths_digest": "c",
                "canonical_post_paths_digest": "d",
                "canonical_pre_manifest_structure_digest": "e",
                "canonical_post_manifest_structure_digest": "f",
                "canonical_pre_manifest_content_digest": "g",
                "canonical_post_manifest_content_digest": "h",
                "canonical_pre_models_digest": "i",
                "canonical_post_models_digest": "j",
                "canonical_command_context_digest": "k",
                "semantic_command_context_digest": "l",
                "canonical_pre_parsed_config_digest": "m",
                "canonical_post_parsed_config_digest": "n",
                "canonical_pre_store_collections_digest": "o",
                "canonical_post_store_collections_digest": "p",
                "typed_plan_rows": [
                    {
                        "query_plan": [
                            "lex: definition of retrieval",
                            "vec: definition of retrieval in data processing",
                            "hyde: Understanding retrieval",
                        ]
                    }
                ],
            },
            "maintained_runs": [],
            "best_matches": {
                "order": {},
                "expansion_signature": {},
                "typed_plan_signature": {},
                "revealed_second_typed_query": {
                    "run_label": "run-1",
                    "first_divergence": "#1: vec: definition of retrieval in data processing != lex: importance of retrieval",
                    "maintained_value_preview": "vec: definition of retrieval in data processing",
                    "split_value_preview": "lex: importance of retrieval",
                },
                "typed_plan_second_non_hyde_query": {
                    "run_label": "run-2",
                    "first_divergence": "#1: lex: importance of retrieval and research != vec: definition of retrieval in data processing",
                    "maintained_value_preview": "lex: importance of retrieval and research",
                    "split_value_preview": "vec: definition of retrieval in data processing",
                },
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "exact_matches": {},
            "cache_reset": {
                "split": {
                    "reset_revealed_typed_query": [
                        "lex: definition of retrieval",
                        "vec: importance of retrieval",
                    ],
                    "typed_plan_rows": [
                        {
                            "query_plan": [
                                "lex: definition of retrieval",
                                "lex: importance of retrieval",
                                "hyde: Understanding retrieval",
                            ]
                        }
                    ],
                },
                "maintained_runs": [],
                "best_matches": {
                    "reset_revealed_second_typed_query": {
                        "run_label": "run-3",
                        "first_divergence": "#1: vec: definition of retrieval in data processing != vec: importance of retrieval",
                        "maintained_value_preview": "vec: definition of retrieval in data processing",
                        "split_value_preview": "vec: importance of retrieval",
                    },
                    "reset_typed_plan_second_non_hyde_query": {
                        "run_label": "run-4",
                        "first_divergence": "#1: vec: importance of retrieval and research != lex: importance of retrieval",
                        "maintained_value_preview": "vec: importance of retrieval and research",
                        "split_value_preview": "lex: importance of retrieval",
                    },
                },
                "maintained_family_summary": {
                    "reset_order": {"families": []},
                    "reset_typed_plan_signature": {"families": []},
                    "reset_typed_plan_non_hyde_query": {"families": []},
                    "reset_typed_plan_first_non_hyde_query": {"families": []},
                    "reset_typed_plan_second_non_hyde_query": {"families": []},
                    "reset_typed_plan_third_non_hyde_query": {"families": []},
                    "reset_typed_plan_fourth_non_hyde_query": {"families": []},
                    "reset_typed_plan_hyde_text": {"families": []},
                    "reset_revealed_typed_query": {"families": []},
                    "reset_revealed_hyde_text": {"families": []},
                },
                "family_summary": {
                    "split_reset_order_matches_any_maintained_run": False,
                    "split_reset_typed_plan_signature_matches_any_maintained_run": False,
                    "split_reset_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_first_non_hyde_query_matches_any_maintained_run": True,
                    "split_reset_typed_plan_second_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_third_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_fourth_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_hyde_text_matches_any_maintained_run": False,
                    "split_reset_revealed_first_typed_query_matches_any_maintained_run": True,
                    "split_reset_revealed_second_typed_query_matches_any_maintained_run": False,
                    "split_reset_revealed_typed_query_matches_any_maintained_run": False,
                    "split_reset_revealed_hyde_text_matches_any_maintained_run": False,
                },
            },
            "family_summary": {
                "split_order_matches_any_maintained_run": True,
                "split_expansion_signature_matches_any_maintained_run": True,
                "split_typed_plan_signature_matches_any_maintained_run": False,
                "split_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                "split_typed_plan_first_non_hyde_query_matches_any_maintained_run": True,
                "split_typed_plan_second_non_hyde_query_matches_any_maintained_run": False,
                "split_revealed_first_typed_query_matches_any_maintained_run": True,
                "split_revealed_second_typed_query_matches_any_maintained_run": False,
                "split_revealed_typed_query_matches_any_maintained_run": False,
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "maintained_family_summary": {
                "order": {"families": []},
                "expansion_signature": {"families": []},
                "typed_plan_signature": {"families": []},
                "typed_plan_non_hyde_query": {"families": []},
                "typed_plan_first_non_hyde_query": {"families": []},
                "typed_plan_second_non_hyde_query": {"families": []},
                "revealed_typed_query": {"families": []},
                "revealed_first_typed_query": {"families": []},
                "revealed_second_typed_query": {"families": []},
            },
        }

        rendered = MODULE.render_human_report(report)

        self.assertIn(
            "raw request query-#2 evidence: split=lex: importance of retrieval; best-maintained[run-1]=vec: definition of retrieval in data processing",
            rendered,
        )
        self.assertIn(
            "raw typed-plan query-#2 evidence: split=vec: definition of retrieval in data processing; best-maintained[run-2]=lex: importance of retrieval and research",
            rendered,
        )
        self.assertIn(
            "cache-reset raw request query-#2 evidence: split=vec: importance of retrieval; best-maintained[run-3]=vec: definition of retrieval in data processing",
            rendered,
        )
        self.assertIn(
            "cache-reset raw typed-plan query-#2 evidence: split=lex: importance of retrieval; best-maintained[run-4]=vec: importance of retrieval and research",
            rendered,
        )
        self.assertIn(
            "active residual query evidence: request query-#2=split=lex: importance of retrieval; best-maintained[run-1]=vec: definition of retrieval in data processing | typed-plan query-#2=split=vec: definition of retrieval in data processing; best-maintained[run-2]=lex: importance of retrieval and research | cache-reset request query-#2=split=vec: importance of retrieval; best-maintained[run-3]=vec: definition of retrieval in data processing | cache-reset typed-plan query-#2=split=lex: importance of retrieval; best-maintained[run-4]=vec: importance of retrieval and research",
            rendered,
        )

    def test_render_human_report_surfaces_first_typed_plan_best_matches_and_same_hash_notes(self) -> None:
        report = {
            "split_bundle_dir": "split-bundle",
            "maintained_report_dir": "maintained-report",
            "split": {
                "order": [],
                "replay_order": [],
                "order_vs_replay_first_divergence": "none",
                "query_count": None,
                "expansion_signature": [],
                "revealed_typed_query": [],
                "store_config_hash_match": None,
                "canonical_pre_workspace_digest": "a",
                "canonical_post_workspace_digest": "b",
                "canonical_pre_paths_digest": "c",
                "canonical_post_paths_digest": "d",
                "canonical_pre_manifest_structure_digest": "e",
                "canonical_post_manifest_structure_digest": "f",
                "canonical_pre_manifest_content_digest": "g",
                "canonical_post_manifest_content_digest": "h",
                "canonical_pre_models_digest": "i",
                "canonical_post_models_digest": "j",
                "canonical_command_context_digest": "k",
                "semantic_command_context_digest": "l",
                "canonical_pre_parsed_config_digest": "m",
                "canonical_post_parsed_config_digest": "n",
                "canonical_pre_store_collections_digest": "o",
                "canonical_post_store_collections_digest": "p",
                "typed_plan_rows": [
                    {
                        "hash": "shared-hash",
                        "hash_prefix": "shared-hash",
                        "query_plan": [
                            "lex: definition of retrieval",
                            "vec: importance of retrieval",
                            "hyde: Understanding retrieval",
                        ],
                        "query_signature": ["lex:def", "vec:importance", "hyde:understanding"],
                        "result_digest": "split-result",
                    }
                ],
            },
            "maintained_runs": [
                {
                    "run_label": "run-1",
                    "order_first_divergence": "none",
                    "query_count": None,
                    "expansion_signature_first_divergence": "none",
                    "revealed_typed_query_first_divergence": "none",
                    "revealed_hyde_text_relation": "same",
                    "typed_plan_signature_first_divergence": "#1: lex != vec",
                    "typed_plan_hashes": ["shared-hash"],
                    "typed_plan_comparison": {
                        "same_hash_different_result_digest": True,
                        "query_plan_first_divergence": "#1: lex != vec",
                        "hyde_query_relation": "same",
                    },
                    "non_typed_llm_cache_rows_comparison": {
                        "relation": "same",
                        "shared_count": 6,
                        "left_only_count": 0,
                        "right_only_count": 0,
                        "kind_counts_relation": "same",
                        "kind_counts": {
                            "left": {"numeric-text": 6},
                            "right": {"numeric-text": 6},
                        },
                    },
                    "canonical_pre_workspace_relation": "same",
                    "canonical_post_workspace_relation": "same",
                    "canonical_pre_paths_relation": "same",
                    "canonical_post_paths_relation": "same",
                    "canonical_pre_manifest_structure_relation": "same",
                    "canonical_post_manifest_structure_relation": "same",
                    "canonical_pre_manifest_content_relation": "same",
                    "canonical_post_manifest_content_relation": "same",
                    "canonical_post_models_relation": "same",
                    "canonical_command_context_relation": "same",
                    "semantic_command_context_relation": "same",
                    "store_config_hash_match": None,
                    "canonical_pre_parsed_config_relation": "same",
                    "canonical_post_parsed_config_relation": "same",
                    "canonical_post_store_collections_relation": "same",
                }
            ],
            "best_matches": {
                "order": {},
                "expansion_signature": {},
                "typed_plan_signature": {},
                "typed_plan_first_non_hyde_query": {
                    "run_label": "run-1",
                    "first_divergence": "none",
                },
                "typed_plan_second_non_hyde_query": {
                    "run_label": "run-1",
                    "first_divergence": "#1: lex: use cases for retrieval != vec: importance of retrieval",
                },
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "exact_matches": {},
            "cache_reset": {
                "split": {
                    "reset_revealed_typed_query": [],
                    "typed_plan_rows": [
                        {
                            "hash": "shared-reset-hash",
                            "hash_prefix": "shared-reset",
                            "query_plan": [
                                "lex: reset retrieval",
                                "vec: reset importance",
                                "hyde: Reset retrieval understanding",
                            ],
                            "query_signature": ["lex:reset", "vec:reset", "hyde:reset"],
                            "result_digest": "split-reset-result",
                        }
                    ],
                },
                "maintained_runs": [
                    {
                        "run_label": "run-2",
                        "order_first_divergence": "none",
                        "revealed_typed_query_first_divergence": "none",
                        "reset_revealed_hyde_text_relation": "same",
                        "typed_plan_signature_first_divergence": "#1: lex != vec",
                        "typed_plan_source": "llm-cache-first-row",
                        "typed_plan_comparison": {
                            "same_hash_different_result_digest": True,
                        },
                        "llm_cache_row_counts": {
                            "after_default_query": 1,
                            "after_reset_before_query": 0,
                            "after_reset_query": 1,
                        },
                        "llm_cache_result_delta": {
                            "removed_after_reset": 1,
                            "new_after_reset_post_snapshot": 1,
                        },
                        "llm_cache_hash_reuse": {
                            "shared_hash_count": 1,
                            "same_hash_different_result_count": 1,
                        },
                        "canonical_manifest_structure_relation": "same",
                        "canonical_models_relation": "same",
                        "canonical_command_context_relation": "same",
                        "semantic_command_context_relation": "same",
                        "canonical_parsed_config_relation": "same",
                        "canonical_store_config_relation": "same",
                        "store_config_hash_match": None,
                    }
                ],
                "best_matches": {
                    "reset_typed_plan_first_non_hyde_query": {
                        "run_label": "run-2",
                        "first_divergence": "none",
                    },
                    "reset_typed_plan_second_non_hyde_query": {
                        "run_label": "run-2",
                        "first_divergence": "#1: lex: reset use cases != vec: reset importance",
                    },
                },
                "maintained_family_summary": {
                    "reset_order": {"families": []},
                    "reset_typed_plan_signature": {"families": []},
                    "reset_typed_plan_non_hyde_query": {"families": []},
                    "reset_typed_plan_first_non_hyde_query": {"families": []},
                    "reset_typed_plan_second_non_hyde_query": {"families": []},
                    "reset_typed_plan_third_non_hyde_query": {"families": []},
                    "reset_typed_plan_fourth_non_hyde_query": {"families": []},
                    "reset_typed_plan_hyde_text": {"families": []},
                    "reset_revealed_typed_query": {"families": []},
                    "reset_revealed_first_typed_query": {"families": []},
                    "reset_revealed_second_typed_query": {"families": []},
                    "reset_revealed_third_typed_query": {"families": []},
                    "reset_revealed_fourth_typed_query": {"families": []},
                    "reset_revealed_hyde_text": {"families": []},
                },
                "family_summary": {
                    "split_reset_order_matches_any_maintained_run": False,
                    "split_reset_typed_plan_signature_matches_any_maintained_run": False,
                    "split_reset_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_first_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_second_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_third_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_fourth_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_hyde_text_matches_any_maintained_run": False,
                    "split_reset_revealed_first_typed_query_matches_any_maintained_run": False,
                    "split_reset_revealed_second_typed_query_matches_any_maintained_run": False,
                    "split_reset_revealed_third_typed_query_matches_any_maintained_run": False,
                    "split_reset_revealed_fourth_typed_query_matches_any_maintained_run": False,
                    "split_reset_revealed_typed_query_matches_any_maintained_run": False,
                    "split_reset_revealed_hyde_text_matches_any_maintained_run": False,
                },
            },
            "family_summary": {
                "split_order_matches_any_maintained_run": False,
                "split_expansion_signature_matches_any_maintained_run": False,
                "split_typed_plan_signature_matches_any_maintained_run": False,
                "split_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                "split_typed_plan_first_non_hyde_query_matches_any_maintained_run": False,
                "split_typed_plan_second_non_hyde_query_matches_any_maintained_run": False,
                "split_typed_plan_third_non_hyde_query_matches_any_maintained_run": False,
                "split_typed_plan_fourth_non_hyde_query_matches_any_maintained_run": False,
                "split_typed_plan_hyde_text_matches_any_maintained_run": False,
                "split_revealed_first_typed_query_matches_any_maintained_run": False,
                "split_revealed_second_typed_query_matches_any_maintained_run": False,
                "split_revealed_third_typed_query_matches_any_maintained_run": False,
                "split_revealed_fourth_typed_query_matches_any_maintained_run": False,
                "split_revealed_typed_query_matches_any_maintained_run": False,
                "split_revealed_hyde_text_matches_any_maintained_run": False,
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "maintained_family_summary": {
                "order": {"families": []},
                "expansion_signature": {"families": []},
                "typed_plan_signature": {"families": []},
                "typed_plan_non_hyde_query": {"families": []},
                "typed_plan_first_non_hyde_query": {"families": []},
                "typed_plan_second_non_hyde_query": {"families": []},
                "typed_plan_third_non_hyde_query": {"families": []},
                "typed_plan_fourth_non_hyde_query": {"families": []},
                "typed_plan_hyde_text": {"families": []},
                "revealed_typed_query": {"families": []},
                "revealed_first_typed_query": {"families": []},
                "revealed_second_typed_query": {"families": []},
                "revealed_third_typed_query": {"families": []},
                "revealed_fourth_typed_query": {"families": []},
                "revealed_hyde_text": {"families": []},
            },
        }

        rendered = MODULE.render_human_report(report)

        self.assertIn("best typed-plan first non-hyde-query match: run-1 (none)", rendered)
        self.assertIn("best cache-reset typed-plan first non-hyde-query match: run-2 (none)", rendered)
        self.assertIn(
            "family note: the split bundle already shares an llm_cache typed-plan hash with maintained runs run-1, but the cached typed-plan result digest still differs",
            rendered,
        )
        self.assertIn(
            "family note: maintained runs run-1 already exact-match the split bundle across the non-typed llm_cache tail, so downstream score-row reuse is also non-closing evidence and the surviving seam remains inside typed-plan generation or result materialization.",
            rendered,
        )
        self.assertIn(
            "cache-reset family note: the split reset bundle already shares an llm_cache typed-plan hash with maintained reset runs run-2, but the cached typed-plan result digest still differs",
            rendered,
        )

    def test_render_human_report_surfaces_third_query_residual_when_first_two_queries_match(self) -> None:
        report = {
            "split_bundle_dir": "split-bundle",
            "maintained_report_dir": "maintained-report",
            "split": {
                "order": [],
                "replay_order": [],
                "order_vs_replay_first_divergence": "none",
                "query_count": None,
                "expansion_signature": [],
                "store_config_hash_match": None,
                "canonical_pre_workspace_digest": "a",
                "canonical_post_workspace_digest": "b",
                "canonical_pre_paths_digest": "c",
                "canonical_post_paths_digest": "d",
                "canonical_pre_manifest_structure_digest": "e",
                "canonical_post_manifest_structure_digest": "f",
                "canonical_pre_manifest_content_digest": "g",
                "canonical_post_manifest_content_digest": "h",
                "canonical_pre_models_digest": "i",
                "canonical_post_models_digest": "j",
                "canonical_command_context_digest": "k",
                "semantic_command_context_digest": "l",
                "canonical_pre_parsed_config_digest": "m",
                "canonical_post_parsed_config_digest": "n",
                "canonical_pre_store_collections_digest": "o",
                "canonical_post_store_collections_digest": "p",
                "typed_plan_rows": [],
            },
            "maintained_runs": [],
            "best_matches": {
                "order": {},
                "expansion_signature": {},
                "typed_plan_signature": {},
                "typed_plan_non_hyde_query": {
                    "run_label": "run-2",
                    "first_divergence": "#3: vec: importance of retrieval and research != lex: importance of retrieval",
                },
                "typed_plan_second_non_hyde_query": {
                    "run_label": "run-2",
                    "first_divergence": "none",
                },
                "typed_plan_third_non_hyde_query": {
                    "run_label": "run-2",
                    "first_divergence": "#1: vec: importance of retrieval and research != lex: importance of retrieval",
                },
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "exact_matches": {},
            "cache_reset": {
                "split": {},
                "maintained_runs": [],
                "best_matches": {},
                "maintained_family_summary": {
                    "reset_order": {"families": []},
                    "reset_typed_plan_signature": {"families": []},
                    "reset_typed_plan_non_hyde_query": {"families": []},
                    "reset_typed_plan_first_non_hyde_query": {"families": []},
                    "reset_typed_plan_second_non_hyde_query": {"families": []},
                    "reset_typed_plan_third_non_hyde_query": {"families": []},
                    "reset_typed_plan_hyde_text": {"families": []},
                },
                "family_summary": {
                    "split_reset_order_matches_any_maintained_run": False,
                    "split_reset_typed_plan_signature_matches_any_maintained_run": False,
                    "split_reset_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_first_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_second_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_third_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_hyde_text_matches_any_maintained_run": False,
                },
            },
            "family_summary": {
                "split_order_matches_any_maintained_run": True,
                "split_expansion_signature_matches_any_maintained_run": True,
                "split_typed_plan_signature_matches_any_maintained_run": False,
                "split_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                "split_typed_plan_first_non_hyde_query_matches_any_maintained_run": True,
                "split_typed_plan_second_non_hyde_query_matches_any_maintained_run": True,
                "split_typed_plan_third_non_hyde_query_matches_any_maintained_run": False,
                "split_typed_plan_hyde_text_matches_any_maintained_run": False,
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "maintained_family_summary": {
                "order": {"families": []},
                "expansion_signature": {"families": []},
                "typed_plan_signature": {"families": []},
                "typed_plan_non_hyde_query": {"families": []},
                "typed_plan_first_non_hyde_query": {"families": []},
                "typed_plan_second_non_hyde_query": {"families": []},
                "typed_plan_third_non_hyde_query": {"families": []},
                "typed_plan_hyde_text": {"families": []},
            },
        }

        rendered = MODULE.render_human_report(report)

        self.assertIn("best typed-plan second non-hyde-query match: run-2 (none)", rendered)
        self.assertIn(
            "best typed-plan third non-hyde-query match: run-2 (#1: vec: importance of retrieval and research != lex: importance of retrieval)",
            rendered,
        )
        self.assertIn("exact typed-plan third non-hyde-query match present: no", rendered)
        self.assertIn(
            "family note: the split bundle second non-hyde typed query now matches a maintained family, but the third non-hyde typed query is still its own family, so the surviving residual is isolated to typed query #3.",
            rendered,
        )

    def test_render_human_report_surfaces_fourth_query_residual_when_first_three_queries_match(self) -> None:
        report = {
            "split_bundle_dir": "split-bundle",
            "maintained_report_dir": "maintained-report",
            "split": {
                "order": [],
                "replay_order": [],
                "order_vs_replay_first_divergence": "none",
                "query_count": None,
                "expansion_signature": [],
                "store_config_hash_match": None,
                "canonical_pre_workspace_digest": "a",
                "canonical_post_workspace_digest": "b",
                "canonical_pre_paths_digest": "c",
                "canonical_post_paths_digest": "d",
                "canonical_pre_manifest_structure_digest": "e",
                "canonical_post_manifest_structure_digest": "f",
                "canonical_pre_manifest_content_digest": "g",
                "canonical_post_manifest_content_digest": "h",
                "canonical_pre_models_digest": "i",
                "canonical_post_models_digest": "j",
                "canonical_command_context_digest": "k",
                "semantic_command_context_digest": "l",
                "canonical_pre_parsed_config_digest": "m",
                "canonical_post_parsed_config_digest": "n",
                "canonical_pre_store_collections_digest": "o",
                "canonical_post_store_collections_digest": "p",
                "typed_plan_rows": [],
            },
            "maintained_runs": [],
            "best_matches": {
                "order": {},
                "expansion_signature": {},
                "typed_plan_signature": {},
                "typed_plan_non_hyde_query": {
                    "run_label": "run-2",
                    "first_divergence": "#4: vec: importance of retrieval and research != lex: use cases for retrieval",
                },
                "typed_plan_second_non_hyde_query": {
                    "run_label": "run-2",
                    "first_divergence": "none",
                },
                "typed_plan_third_non_hyde_query": {
                    "run_label": "run-2",
                    "first_divergence": "none",
                },
                "typed_plan_fourth_non_hyde_query": {
                    "run_label": "run-2",
                    "first_divergence": "#1: vec: importance of retrieval and research != lex: use cases for retrieval",
                },
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "exact_matches": {},
            "cache_reset": {
                "split": {},
                "maintained_runs": [],
                "best_matches": {},
                "maintained_family_summary": {
                    "reset_order": {"families": []},
                    "reset_typed_plan_signature": {"families": []},
                    "reset_typed_plan_non_hyde_query": {"families": []},
                    "reset_typed_plan_first_non_hyde_query": {"families": []},
                    "reset_typed_plan_second_non_hyde_query": {"families": []},
                    "reset_typed_plan_third_non_hyde_query": {"families": []},
                    "reset_typed_plan_fourth_non_hyde_query": {"families": []},
                    "reset_typed_plan_hyde_text": {"families": []},
                },
                "family_summary": {
                    "split_reset_order_matches_any_maintained_run": False,
                    "split_reset_typed_plan_signature_matches_any_maintained_run": False,
                    "split_reset_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_first_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_second_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_third_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_fourth_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_hyde_text_matches_any_maintained_run": False,
                },
            },
            "family_summary": {
                "split_order_matches_any_maintained_run": True,
                "split_expansion_signature_matches_any_maintained_run": True,
                "split_typed_plan_signature_matches_any_maintained_run": False,
                "split_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                "split_typed_plan_first_non_hyde_query_matches_any_maintained_run": True,
                "split_typed_plan_second_non_hyde_query_matches_any_maintained_run": True,
                "split_typed_plan_third_non_hyde_query_matches_any_maintained_run": True,
                "split_typed_plan_fourth_non_hyde_query_matches_any_maintained_run": False,
                "split_typed_plan_hyde_text_matches_any_maintained_run": False,
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "maintained_family_summary": {
                "order": {"families": []},
                "expansion_signature": {"families": []},
                "typed_plan_signature": {"families": []},
                "typed_plan_non_hyde_query": {"families": []},
                "typed_plan_first_non_hyde_query": {"families": []},
                "typed_plan_second_non_hyde_query": {"families": []},
                "typed_plan_third_non_hyde_query": {"families": []},
                "typed_plan_fourth_non_hyde_query": {"families": []},
                "typed_plan_hyde_text": {"families": []},
            },
        }

        rendered = MODULE.render_human_report(report)

        self.assertIn(
            "best typed-plan fourth non-hyde-query match: run-2 (#1: vec: importance of retrieval and research != lex: use cases for retrieval)",
            rendered,
        )
        self.assertIn("exact typed-plan fourth non-hyde-query match present: no", rendered)
        self.assertIn(
            "family note: the split bundle third non-hyde typed query now matches a maintained family, but the fourth non-hyde typed query is still its own family, so the surviving residual is isolated to typed query #4.",
            rendered,
        )

    def test_render_human_report_surfaces_request_side_hyde_residual_when_revealed_query_matches(self) -> None:
        report = {
            "split_bundle_dir": "split-bundle",
            "maintained_report_dir": "maintained-report",
            "split": {
                "order": [],
                "replay_order": [],
                "order_vs_replay_first_divergence": "none",
                "query_count": None,
                "expansion_signature": [],
                "revealed_typed_query": ["lex: definition of retrieval"],
                "revealed_hyde_text": "split hyde residual",
                "store_config_hash_match": None,
                "canonical_pre_workspace_digest": "a",
                "canonical_post_workspace_digest": "b",
                "canonical_pre_paths_digest": "c",
                "canonical_post_paths_digest": "d",
                "canonical_pre_manifest_structure_digest": "e",
                "canonical_post_manifest_structure_digest": "f",
                "canonical_pre_manifest_content_digest": "g",
                "canonical_post_manifest_content_digest": "h",
                "canonical_pre_models_digest": "i",
                "canonical_post_models_digest": "j",
                "canonical_command_context_digest": "k",
                "semantic_command_context_digest": "l",
                "canonical_pre_parsed_config_digest": "m",
                "canonical_post_parsed_config_digest": "n",
                "canonical_pre_store_collections_digest": "o",
                "canonical_post_store_collections_digest": "p",
                "typed_plan_rows": [],
            },
            "maintained_runs": [],
            "best_matches": {
                "order": {},
                "expansion_signature": {},
                "typed_plan_signature": {},
                "revealed_typed_query": {"run_label": "run-2", "first_divergence": "none"},
                "revealed_hyde_text": {"run_label": "run-2", "first_divergence": "#1: maintained != split", "shared_prefix_length": 0, "similarity_ratio": 0.0},
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "exact_matches": {
                "revealed_typed_query": ["run-2"],
            },
            "cache_reset": {
                "split": {},
                "maintained_runs": [],
                "best_matches": {},
                "maintained_family_summary": {
                    "reset_order": {"families": []},
                    "reset_typed_plan_signature": {"families": []},
                    "reset_typed_plan_non_hyde_query": {"families": []},
                    "reset_typed_plan_first_non_hyde_query": {"families": []},
                    "reset_typed_plan_second_non_hyde_query": {"families": []},
                    "reset_typed_plan_third_non_hyde_query": {"families": []},
                    "reset_typed_plan_fourth_non_hyde_query": {"families": []},
                    "reset_typed_plan_hyde_text": {"families": []},
                    "reset_revealed_typed_query": {"families": []},
                    "reset_revealed_hyde_text": {"families": []},
                },
                "family_summary": {
                    "split_reset_order_matches_any_maintained_run": False,
                    "split_reset_typed_plan_signature_matches_any_maintained_run": False,
                    "split_reset_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_first_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_second_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_third_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_fourth_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_hyde_text_matches_any_maintained_run": False,
                    "split_reset_revealed_typed_query_matches_any_maintained_run": False,
                    "split_reset_revealed_hyde_text_matches_any_maintained_run": False,
                },
            },
            "family_summary": {
                "split_order_matches_any_maintained_run": True,
                "split_expansion_signature_matches_any_maintained_run": True,
                "split_typed_plan_signature_matches_any_maintained_run": True,
                "split_revealed_first_typed_query_matches_any_maintained_run": True,
                "split_revealed_typed_query_matches_any_maintained_run": True,
                "split_revealed_hyde_text_matches_any_maintained_run": False,
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "maintained_family_summary": {
                "order": {"families": []},
                "expansion_signature": {"families": []},
                "typed_plan_signature": {"families": []},
                "revealed_typed_query": {"families": []},
                "revealed_hyde_text": {"families": []},
            },
        }

        rendered = MODULE.render_human_report(report)

        self.assertIn("best revealed hyde-text match: run-2 (ratio=0.000; prefix=0; divergence=#1: maintained != split)", rendered)
        self.assertIn("exact revealed hyde-text match present: no", rendered)
        self.assertIn(
            "family note: the split bundle revealed request-side typed query now matches a maintained family, but the revealed HYDE text is still its own family, so the remaining maintained-versus-split residual is isolated to request-side HYDE prose.",
            rendered,
        )

    def test_render_human_report_surfaces_cache_reset_fourth_query_residual_when_first_three_queries_match(self) -> None:
        report = {
            "split_bundle_dir": "split-bundle",
            "maintained_report_dir": "maintained-report",
            "split": {
                "order": [],
                "replay_order": [],
                "order_vs_replay_first_divergence": "none",
                "query_count": None,
                "expansion_signature": [],
                "store_config_hash_match": None,
                "canonical_pre_workspace_digest": "a",
                "canonical_post_workspace_digest": "b",
                "canonical_pre_paths_digest": "c",
                "canonical_post_paths_digest": "d",
                "canonical_pre_manifest_structure_digest": "e",
                "canonical_post_manifest_structure_digest": "f",
                "canonical_pre_manifest_content_digest": "g",
                "canonical_post_manifest_content_digest": "h",
                "canonical_pre_models_digest": "i",
                "canonical_post_models_digest": "j",
                "canonical_command_context_digest": "k",
                "semantic_command_context_digest": "l",
                "canonical_pre_parsed_config_digest": "m",
                "canonical_post_parsed_config_digest": "n",
                "canonical_pre_store_collections_digest": "o",
                "canonical_post_store_collections_digest": "p",
                "typed_plan_rows": [],
            },
            "maintained_runs": [],
            "best_matches": {
                "order": {},
                "expansion_signature": {},
                "typed_plan_signature": {},
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "exact_matches": {},
            "cache_reset": {
                "split": {},
                "maintained_runs": [],
                "best_matches": {
                    "reset_typed_plan_third_non_hyde_query": {
                        "run_label": "run-2",
                        "first_divergence": "none",
                    },
                    "reset_typed_plan_fourth_non_hyde_query": {
                        "run_label": "run-2",
                        "first_divergence": "#1: vec: importance of retrieval and research != lex: use cases for retrieval",
                    },
                },
                "maintained_family_summary": {
                    "reset_order": {"families": []},
                    "reset_typed_plan_signature": {"families": []},
                    "reset_typed_plan_non_hyde_query": {"families": []},
                    "reset_typed_plan_first_non_hyde_query": {"families": []},
                    "reset_typed_plan_second_non_hyde_query": {"families": []},
                    "reset_typed_plan_third_non_hyde_query": {"families": []},
                    "reset_typed_plan_fourth_non_hyde_query": {"families": []},
                    "reset_typed_plan_hyde_text": {"families": []},
                },
                "family_summary": {
                    "split_reset_order_matches_any_maintained_run": False,
                    "split_reset_typed_plan_signature_matches_any_maintained_run": False,
                    "split_reset_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_first_non_hyde_query_matches_any_maintained_run": True,
                    "split_reset_typed_plan_second_non_hyde_query_matches_any_maintained_run": True,
                    "split_reset_typed_plan_third_non_hyde_query_matches_any_maintained_run": True,
                    "split_reset_typed_plan_fourth_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_hyde_text_matches_any_maintained_run": False,
                },
            },
            "family_summary": {
                "split_order_matches_any_maintained_run": True,
                "split_expansion_signature_matches_any_maintained_run": True,
                "split_typed_plan_signature_matches_any_maintained_run": True,
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "maintained_family_summary": {
                "order": {"families": []},
                "expansion_signature": {"families": []},
                "typed_plan_signature": {"families": []},
            },
        }

        rendered = MODULE.render_human_report(report)

        self.assertIn(
            "best cache-reset typed-plan fourth non-hyde-query match: run-2 (#1: vec: importance of retrieval and research != lex: use cases for retrieval)",
            rendered,
        )
        self.assertIn("cache-reset exact maintained typed-plan fourth non-hyde-query match present: no", rendered)
        self.assertIn(
            "cache-reset family note: the split reset third non-hyde typed query now matches a maintained reset family, but the fourth non-hyde typed query is still its own family, so the surviving residual is isolated to typed query #4.",
            rendered,
        )

    def test_render_human_report_surfaces_cache_reset_post_fourth_query_residual_when_request_side_still_differs(self) -> None:
        report = {
            "split_bundle_dir": "split-bundle",
            "maintained_report_dir": "maintained-report",
            "split": {
                "order": [],
                "replay_order": [],
                "order_vs_replay_first_divergence": "none",
                "query_count": None,
                "expansion_signature": [],
                "store_config_hash_match": None,
                "canonical_pre_workspace_digest": "a",
                "canonical_post_workspace_digest": "b",
                "canonical_pre_paths_digest": "c",
                "canonical_post_paths_digest": "d",
                "canonical_pre_manifest_structure_digest": "e",
                "canonical_post_manifest_structure_digest": "f",
                "canonical_pre_manifest_content_digest": "g",
                "canonical_post_manifest_content_digest": "h",
                "canonical_pre_models_digest": "i",
                "canonical_post_models_digest": "j",
                "canonical_command_context_digest": "k",
                "semantic_command_context_digest": "l",
                "canonical_pre_parsed_config_digest": "m",
                "canonical_post_parsed_config_digest": "n",
                "canonical_pre_store_collections_digest": "o",
                "canonical_post_store_collections_digest": "p",
                "typed_plan_rows": [],
            },
            "maintained_runs": [],
            "best_matches": {
                "order": {},
                "expansion_signature": {},
                "typed_plan_signature": {},
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "exact_matches": {},
            "cache_reset": {
                "split": {},
                "maintained_runs": [],
                "best_matches": {
                    "reset_typed_plan_fourth_non_hyde_query": {
                        "run_label": "run-2",
                        "first_divergence": "none",
                    },
                    "reset_revealed_typed_query": {
                        "run_label": "run-1",
                        "first_divergence": "#2: lex: importance of retrieval != vec: definition of retrieval in data processing",
                    },
                },
                "maintained_family_summary": {
                    "reset_order": {"families": []},
                    "reset_typed_plan_signature": {"families": []},
                    "reset_typed_plan_non_hyde_query": {"families": []},
                    "reset_typed_plan_first_non_hyde_query": {"families": []},
                    "reset_typed_plan_second_non_hyde_query": {"families": []},
                    "reset_typed_plan_third_non_hyde_query": {"families": []},
                    "reset_typed_plan_fourth_non_hyde_query": {"families": []},
                    "reset_typed_plan_hyde_text": {"families": []},
                    "reset_revealed_typed_query": {"families": []},
                    "reset_revealed_hyde_text": {"families": []},
                },
                "family_summary": {
                    "split_reset_order_matches_any_maintained_run": False,
                    "split_reset_typed_plan_signature_matches_any_maintained_run": False,
                    "split_reset_typed_plan_non_hyde_query_matches_any_maintained_run": False,
                    "split_reset_typed_plan_first_non_hyde_query_matches_any_maintained_run": True,
                    "split_reset_typed_plan_second_non_hyde_query_matches_any_maintained_run": True,
                    "split_reset_typed_plan_third_non_hyde_query_matches_any_maintained_run": True,
                    "split_reset_typed_plan_fourth_non_hyde_query_matches_any_maintained_run": True,
                    "split_reset_typed_plan_hyde_text_matches_any_maintained_run": False,
                    "split_reset_revealed_first_typed_query_matches_any_maintained_run": True,
                    "split_reset_revealed_second_typed_query_matches_any_maintained_run": False,
                    "split_reset_revealed_typed_query_matches_any_maintained_run": False,
                    "split_reset_revealed_hyde_text_matches_any_maintained_run": False,
                },
            },
            "family_summary": {
                "split_order_matches_any_maintained_run": True,
                "split_expansion_signature_matches_any_maintained_run": True,
                "split_typed_plan_signature_matches_any_maintained_run": True,
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {},
            },
            "maintained_family_summary": {
                "order": {"families": []},
                "expansion_signature": {"families": []},
                "typed_plan_signature": {"families": []},
            },
        }

        rendered = MODULE.render_human_report(report)

        self.assertIn(
            "best cache-reset revealed typed-query match: run-1 (#2: lex: importance of retrieval != vec: definition of retrieval in data processing)",
            rendered,
        )
        self.assertIn("cache-reset exact maintained typed-plan fourth non-hyde-query match present: yes", rendered)
        self.assertIn(
            "cache-reset family note: the split reset fourth non-hyde typed query now matches a maintained reset family, so the remaining residual starts later than typed query #4 in the non-hyde typed-plan sequence.",
            rendered,
        )
        self.assertIn(
            "cache-reset family note: the split reset revealed request-side first typed query now matches a maintained reset family, but the second typed query is still its own family, so the post-reset residual is isolated to typed query #2 before HYDE text and before the cached typed-plan result is consumed.",
            rendered,
        )

    def test_semantic_command_context_focus_paths_summarize_absent_and_partitioning_keys(self) -> None:
        summaries = MODULE.summarize_semantic_command_context_focus_paths(
            {
                "runtime_env": {
                    "PWD": "/tmp/split/workdir",
                    "STDIN_CONTEXT": "tty",
                    "STDOUT_CONTEXT": "tty",
                    "STDERR_CONTEXT": "tty",
                },
                "invocation_wrapper": {"kind": "direct"},
                "command_binary": {
                    "qmd_expand_contract": {
                        "sha256": "llm-js-shared",
                        "sampling": {"explicit_seed": False},
                    }
                },
            },
            [
                {
                    "run_label": "run-1",
                    "semantic_command_context": {
                        "runtime_env": {
                            "PWD": "/tmp/split/workdir",
                            "STDIN_CONTEXT": "tty",
                            "STDOUT_CONTEXT": "tty",
                            "STDERR_CONTEXT": "tty",
                        },
                        "invocation_wrapper": {"kind": "direct"},
                        "command_binary": {
                            "qmd_expand_contract": {
                                "sha256": "llm-js-shared",
                                "sampling": {"explicit_seed": False},
                            }
                        },
                    },
                },
                {
                    "run_label": "run-2",
                    "semantic_command_context": {
                        "runtime_env": {
                            "PWD": "/tmp/maintained/workdir",
                            "STDIN_CONTEXT": "pipe",
                            "STDOUT_CONTEXT": "tty",
                            "STDERR_CONTEXT": "tty",
                        },
                        "invocation_wrapper": {"kind": "run_qmd_isolated"},
                        "command_binary": {
                            "qmd_expand_contract": {
                                "sha256": "llm-js-shared",
                                "sampling": {"explicit_seed": False},
                            }
                        },
                    },
                },
            ],
        )

        summary_by_path = {entry["path"]: entry for entry in summaries}
        self.assertEqual(summary_by_path["qmd_env.shared_models_env"]["disposition"], "absent")
        self.assertEqual(summary_by_path["qmd_env.shared_models_env"]["status"], "absent-both")
        self.assertEqual(summary_by_path["runtime_env.PWD"]["disposition"], "partitioning")
        self.assertEqual(
            summary_by_path["runtime_env.PWD"]["status"],
            "maintained-family-partitioning",
        )
        self.assertEqual(summary_by_path["runtime_env.HOME"]["disposition"], "absent")
        self.assertEqual(summary_by_path["runtime_env.HOME"]["status"], "absent-both")
        self.assertEqual(summary_by_path["runtime_env.XDG_CONFIG_HOME"]["disposition"], "absent")
        self.assertEqual(
            summary_by_path["runtime_env.XDG_CONFIG_HOME"]["status"],
            "absent-both",
        )
        self.assertEqual(summary_by_path["runtime_env.WSL_DISTRO_NAME"]["disposition"], "absent")
        self.assertEqual(summary_by_path["runtime_env.WSL_DISTRO_NAME"]["status"], "absent-both")
        self.assertEqual(summary_by_path["runtime_env.STDIN_CONTEXT"]["disposition"], "partitioning")
        self.assertEqual(
            summary_by_path["runtime_env.STDIN_CONTEXT"]["status"],
            "maintained-family-partitioning",
        )
        self.assertEqual(summary_by_path["invocation_wrapper.kind"]["disposition"], "partitioning")
        self.assertEqual(
            summary_by_path["invocation_wrapper.kind"]["status"],
            "maintained-family-partitioning",
        )
        self.assertEqual(
            summary_by_path["command_binary.qmd_expand_contract.sha256"]["status"],
            "same-value",
        )
        self.assertEqual(
            summary_by_path["command_binary.qmd_expand_contract.sampling.explicit_seed"]["status"],
            "same-value",
        )

    def test_load_maintained_default_control_runs_preserves_qmd_expand_contract(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            report_dir = pathlib.Path(tmpdir)
            (report_dir / "probe-results.jsonl").write_text(
                "\n".join(
                    [
                        json.dumps(
                            {
                                "tool": "qmd-default",
                                "mode": "default",
                                "normalized_files": ["beta.md", "epsilon.md"],
                                "query_count": 4,
                                "query_document_signature": ["query one", "query two"],
                                "runtime_env": {"STDIN_CONTEXT": "pipe"},
                                "qmd_env": {
                                    "shared_models_env": "/home/test/.cache/qmd/models",
                                },
                                "command_binary": {
                                    "qmd_expand_contract": {
                                        "sha256": "llm-js-shared",
                                        "sampling": {"explicit_seed": False},
                                    }
                                },
                            }
                        ),
                        json.dumps(
                            {
                                "tool": "qmd-null-stdin",
                                "mode": "default",
                                "normalized_files": ["alpha.md", "beta.md"],
                                "query_count": 2,
                                "query_document_signature": ["query alpha", "query beta"],
                                "runtime_env": {"STDIN_CONTEXT": "null"},
                                "command_binary": {
                                    "program": "qmd",
                                    "qmd_expand_contract": {
                                        "sha256": "llm-js-shared",
                                        "sampling": {"explicit_seed": False},
                                    }
                                },
                            }
                        ),
                        json.dumps(
                            {
                                "tool": "qmd-null-stdin-pipe",
                                "mode": "default",
                                "normalized_files": ["alpha.md", "beta.md"],
                                "query_count": 2,
                                "query_document_signature": ["query alpha", "query beta"],
                                "runtime_env": {"STDIN_CONTEXT": "null"},
                                "command_argv_raw": [
                                    "env",
                                    "HOME=/tmp/qmd-home",
                                    "qmd",
                                    "query",
                                    "expand: retrieval",
                                    "--json",
                                ],
                                "command_argv_effective": [
                                    "env",
                                    "HOME=/tmp/qmd-home",
                                    "qmd",
                                    "query",
                                    "expand: retrieval",
                                    "--json",
                                ],
                                "command_binary": {
                                    "program": "env",
                                },
                            }
                        ),
                    ]
                ),
                encoding="utf-8",
            )

            runs = MODULE.load_maintained_default_control_runs(report_dir)

        self.assertEqual(
            runs[0]["semantic_command_context"]["qmd_env"]["shared_models_env"],
            "/home/test/.cache/qmd/models",
        )
        self.assertEqual(runs[0]["query_document_signature"], ["query one", "query two"])
        self.assertEqual(
            runs[0]["semantic_command_context"]["command_binary"]["qmd_expand_contract"]["sha256"],
            "llm-js-shared",
        )
        self.assertFalse(
            runs[0]["semantic_command_context"]["command_binary"]["qmd_expand_contract"]["sampling"]["explicit_seed"]
        )
        self.assertEqual(
            runs[2]["semantic_command_context"]["command_binary"]["qmd_expand_contract"]["sha256"],
            "llm-js-shared",
        )
        self.assertEqual(
            runs[2]["semantic_command_context"]["invocation_wrapper"]["kind"],
            "env",
        )

    def test_maintained_default_control_focus_paths_summarize_alignment(self) -> None:
        summaries = MODULE.summarize_maintained_default_control_focus_paths(
            [
                {
                    "run_label": "qmd-default",
                    "order": ["beta.md", "epsilon.md"],
                    "query_count": 4,
                    "query_document_signature": ["query one", "query two"],
                    "semantic_command_context": {
                        "runtime_env": {"STDIN_CONTEXT": "pipe", "STDOUT_CONTEXT": "file", "STDERR_CONTEXT": "file"},
                        "invocation_wrapper": {"kind": "run_qmd_isolated"},
                        "command_binary": {
                            "qmd_expand_contract": {
                                "sha256": "llm-js-shared",
                                "sampling": {"explicit_seed": False},
                            }
                        },
                    },
                },
                {
                    "run_label": "qmd-null-stdin",
                    "order": ["alpha.md", "beta.md"],
                    "query_count": 2,
                    "query_document_signature": ["query alpha", "query beta"],
                    "semantic_command_context": {
                        "runtime_env": {"STDIN_CONTEXT": "null", "STDOUT_CONTEXT": "file", "STDERR_CONTEXT": "file"},
                        "invocation_wrapper": {"kind": "run_qmd_isolated"},
                        "command_binary": {
                            "qmd_expand_contract": {
                                "sha256": "llm-js-shared",
                                "sampling": {"explicit_seed": False},
                            }
                        },
                    },
                },
                {
                    "run_label": "qmd-null-stdin-pipe",
                    "order": ["alpha.md", "beta.md"],
                    "query_count": 2,
                    "query_document_signature": ["query alpha", "query beta"],
                    "semantic_command_context": {
                        "runtime_env": {"STDIN_CONTEXT": "null", "STDOUT_CONTEXT": "pipe", "STDERR_CONTEXT": "pipe"},
                        "invocation_wrapper": {"kind": "env"},
                        "command_binary": {
                            "qmd_expand_contract": {
                                "sha256": "llm-js-shared",
                                "sampling": {"explicit_seed": False},
                            }
                        },
                    },
                },
            ]
        )

        summary_by_path = {entry["path"]: entry for entry in summaries}
        self.assertFalse(summary_by_path["runtime_env.STDIN_CONTEXT"]["all_controls_share_same_value"])
        self.assertFalse(summary_by_path["invocation_wrapper.kind"]["all_controls_share_same_value"])
        self.assertTrue(
            summary_by_path["runtime_env.STDIN_CONTEXT"]["control_family_alignment"]["order"]["exact_one_to_one"]
        )
        self.assertEqual(
            summary_by_path["runtime_env.STDIN_CONTEXT"]["control_family_alignment"]["order"]["relation"],
            "exact-one-to-one",
        )
        self.assertFalse(
            summary_by_path["invocation_wrapper.kind"]["control_family_alignment"]["order"]["exact_one_to_one"]
        )
        self.assertEqual(
            summary_by_path["invocation_wrapper.kind"]["control_family_alignment"]["order"]["relation"],
            "mixed-source+split-target",
        )
        self.assertEqual(
            summary_by_path["invocation_wrapper.kind"]["control_family_alignment"]["order"]["mixed_source_family_ids"],
            ["maintained-control-focus-invocation-wrapper-kind-1"],
        )
        self.assertEqual(
            len(summary_by_path["invocation_wrapper.kind"]["control_family_alignment"]["order"]["split_target_family_ids"]),
            1,
        )
        self.assertTrue(
            summary_by_path["runtime_env.STDIN_CONTEXT"]["control_family_alignment"]["query_count"]["exact_one_to_one"]
        )
        self.assertTrue(
            summary_by_path["runtime_env.STDIN_CONTEXT"]["control_family_alignment"]["query_document_signature"]["exact_one_to_one"]
        )
        self.assertTrue(
            summary_by_path["runtime_env.STDIN_CONTEXT"]["control_family_alignment"]["query_document_second_query"]["exact_one_to_one"]
        )
        self.assertFalse(
            summary_by_path["invocation_wrapper.kind"]["control_family_alignment"]["query_count"]["exact_one_to_one"]
        )
        self.assertEqual(
            summary_by_path["invocation_wrapper.kind"]["control_family_alignment"]["query_count"]["relation"],
            "mixed-source+split-target",
        )
        self.assertFalse(
            summary_by_path["invocation_wrapper.kind"]["control_family_alignment"]["query_document_signature"]["exact_one_to_one"]
        )
        self.assertEqual(
            summary_by_path["invocation_wrapper.kind"]["control_family_alignment"]["query_document_signature"]["relation"],
            "mixed-source+split-target",
        )
        self.assertEqual(
            len(summary_by_path["invocation_wrapper.kind"]["control_family_alignment"]["query_document_signature"]["split_target_family_ids"]),
            1,
        )
        self.assertFalse(
            summary_by_path["invocation_wrapper.kind"]["control_family_alignment"]["query_document_second_query"]["exact_one_to_one"]
        )
        self.assertEqual(
            summary_by_path["invocation_wrapper.kind"]["control_family_alignment"]["query_document_second_query"]["relation"],
            "mixed-source+split-target",
        )
        self.assertFalse(
            summary_by_path["runtime_env.STDOUT_CONTEXT"]["control_family_alignment"]["order"]["exact_one_to_one"]
        )
        self.assertEqual(
            summary_by_path["runtime_env.STDOUT_CONTEXT"]["control_family_alignment"]["order"]["relation"],
            "mixed-source+split-target",
        )
        self.assertFalse(
            summary_by_path["runtime_env.STDOUT_CONTEXT"]["control_family_alignment"]["query_count"]["exact_one_to_one"]
        )
        self.assertEqual(
            summary_by_path["runtime_env.STDOUT_CONTEXT"]["control_family_alignment"]["query_document_signature"]["relation"],
            "mixed-source+split-target",
        )
        self.assertTrue(
            summary_by_path["command_binary.qmd_expand_contract.sha256"]["all_controls_share_same_value"]
        )
        self.assertEqual(
            summary_by_path["command_binary.qmd_expand_contract.sha256"]["families"][0]["value_preview"],
            "llm-js-shared",
        )
        self.assertTrue(
            summary_by_path["command_binary.qmd_expand_contract.sampling.explicit_seed"]["all_controls_share_same_value"]
        )

    def test_render_family_alignment_status_reports_details(self) -> None:
        self.assertEqual(MODULE.render_family_alignment_status({"exact_one_to_one": True}), "yes")
        self.assertEqual(
            MODULE.render_family_alignment_status(
                {
                    "exact_one_to_one": False,
                    "mixed_source_family_ids": ["family-1"],
                    "split_target_family_ids": ["target-2"],
                }
            ),
            "no[mixed-source=family-1; split-target=target-2]",
        )
        self.assertEqual(
            MODULE.render_family_alignment_status(
                {
                    "exact_one_to_one": False,
                    "source_families_are_pure": True,
                    "target_families_stay_distinct": False,
                }
            ),
            "no[split-target]",
        )

    def test_render_maintained_default_control_focus_paths(self) -> None:
        rendered = MODULE.render_maintained_default_control_focus_paths(
            [
                {
                    "path": "runtime_env.STDIN_CONTEXT",
                    "all_controls_share_same_value": False,
                    "control_family_alignment": {
                        "order": {"exact_one_to_one": True},
                        "query_count": {"exact_one_to_one": True},
                        "query_document_signature": {"exact_one_to_one": True},
                        "query_document_second_query": {"exact_one_to_one": True},
                    },
                    "families": [
                        {
                            "family_id": "maintained-control-focus-runtime-env-stdin-context-1",
                            "run_labels": ["qmd-default", "qmd-same-workspace-rerun"],
                            "value_preview": "pipe",
                            "order_family_ids": ["maintained-control-order-family-1"],
                            "query_count_family_ids": ["maintained-control-query-count-family-1"],
                            "query_document_signature_family_ids": ["maintained-control-replay-query-family-1"],
                            "query_document_second_query_family_ids": ["maintained-control-replay-query-second-query-family-1"],
                        },
                        {
                            "family_id": "maintained-control-focus-runtime-env-stdin-context-2",
                            "run_labels": ["qmd-null-stdin", "qmd-null-stdin-pipe"],
                            "value_preview": "null",
                            "order_family_ids": ["maintained-control-order-family-2"],
                            "query_count_family_ids": ["maintained-control-query-count-family-2"],
                            "query_document_signature_family_ids": ["maintained-control-replay-query-family-2"],
                            "query_document_second_query_family_ids": ["maintained-control-replay-query-second-query-family-2"],
                        },
                    ],
                },
                {
                    "path": "runtime_env.STDOUT_CONTEXT",
                    "all_controls_share_same_value": False,
                    "control_family_alignment": {
                        "order": {
                            "exact_one_to_one": False,
                            "mixed_source_family_ids": ["maintained-control-focus-runtime-env-stdout-context-1"],
                            "split_target_family_ids": ["maintained-control-order-family-2"],
                        },
                        "query_count": {
                            "exact_one_to_one": False,
                            "mixed_source_family_ids": ["maintained-control-focus-runtime-env-stdout-context-1"],
                        },
                        "query_document_signature": {
                            "exact_one_to_one": False,
                            "split_target_family_ids": ["maintained-control-replay-query-family-2"],
                        },
                        "query_document_second_query": {
                            "exact_one_to_one": False,
                            "split_target_family_ids": ["maintained-control-replay-query-second-query-family-2"],
                        },
                    },
                    "families": [],
                },
            ]
        )

        self.assertIn(
            "runtime_env.STDIN_CONTEXT=maintained-control-partitioning; alignment=final-order=yes, query-count=yes, replay-query=yes, replay-query-#2=yes; families=maintained-control-focus-runtime-env-stdin-context-1 [qmd-default, qmd-same-workspace-rerun]: pipe [final-order=maintained-control-order-family-1; query-count=maintained-control-query-count-family-1; replay-query=maintained-control-replay-query-family-1; replay-query-#2=maintained-control-replay-query-second-query-family-1]; maintained-control-focus-runtime-env-stdin-context-2 [qmd-null-stdin, qmd-null-stdin-pipe]: null [final-order=maintained-control-order-family-2; query-count=maintained-control-query-count-family-2; replay-query=maintained-control-replay-query-family-2; replay-query-#2=maintained-control-replay-query-second-query-family-2]",
            rendered,
        )
        self.assertIn(
            "runtime_env.STDOUT_CONTEXT=maintained-control-partitioning; alignment=final-order=no[mixed-source=maintained-control-focus-runtime-env-stdout-context-1; split-target=maintained-control-order-family-2], query-count=no[mixed-source=maintained-control-focus-runtime-env-stdout-context-1], replay-query=no[split-target=maintained-control-replay-query-family-2], replay-query-#2=no[split-target=maintained-control-replay-query-second-query-family-2]; families=<none>",
            rendered,
        )

    def test_render_human_report_surfaces_semantic_command_context_focus_paths(self) -> None:
        report = {
            "split_bundle_dir": "split-bundle",
            "maintained_report_dir": "maintained-report",
            "split": {
                "order": [],
                "replay_order": [],
                "order_vs_replay_first_divergence": "none",
                "query_count": None,
                "expansion_signature": [],
                "store_config_hash_match": None,
                "canonical_pre_workspace_digest": "a",
                "canonical_post_workspace_digest": "b",
                "canonical_pre_paths_digest": "c",
                "canonical_post_paths_digest": "d",
                "canonical_pre_manifest_structure_digest": "e",
                "canonical_post_manifest_structure_digest": "f",
                "canonical_pre_manifest_content_digest": "g",
                "canonical_post_manifest_content_digest": "h",
                "canonical_pre_models_digest": "i",
                "canonical_post_models_digest": "j",
                "canonical_command_context_digest": "k",
                "semantic_command_context_digest": "l",
                "canonical_pre_parsed_config_digest": "m",
                "canonical_post_parsed_config_digest": "n",
                "canonical_pre_store_collections_digest": "o",
                "canonical_post_store_collections_digest": "p",
                "typed_plan_rows": [],
            },
            "maintained_runs": [],
            "best_matches": {
                "order": {"run_label": "run-1", "order_first_divergence": "none"},
                "expansion_signature": {"run_label": "run-1", "expansion_signature_first_divergence": "none"},
                "typed_plan_signature": {"run_label": "run-1", "typed_plan_signature_first_divergence": "none"},
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {
                    "run_label": "run-1",
                    "relation": "same",
                    "diff_path_count": 0,
                    "order_family_id": "order-family-1",
                    "expansion_signature_family_id": "expansion-signature-family-1",
                    "typed_plan_signature_family_id": "typed-plan-signature-family-1",
                },
            },
            "exact_matches": {
                "order": ["run-1"],
                "expansion_signature": ["run-1"],
                "typed_plan_signature": ["run-1"],
                "pre_vector_index_semantics": None,
                "post_vector_index_semantics": None,
                "semantic_command_context": ["run-1"],
            },
            "cache_reset": {
                "split": {},
                "maintained_runs": [],
                "maintained_family_summary": {
                    "reset_order": {"families": []},
                    "reset_typed_plan_signature": {"families": []},
                },
                "family_summary": {
                    "split_reset_order_matches_any_maintained_run": False,
                    "split_reset_typed_plan_signature_matches_any_maintained_run": False,
                },
            },
            "family_summary": {
                "split_order_matches_any_maintained_run": True,
                "split_expansion_signature_matches_any_maintained_run": True,
                "split_typed_plan_signature_matches_any_maintained_run": True,
                "pre_vector_index_semantics": {},
                "post_vector_index_semantics": {},
                "semantic_command_context": {
                    "all_runs_share_same_relation": True,
                    "all_runs_share_same_diff_paths": True,
                    "relation_groups": {"same": ["run-1"]},
                    "diff_path_families": [],
                },
                "semantic_command_context_focus_paths": [
                    {
                        "path": "runtime_env.WSL_DISTRO_NAME",
                        "disposition": "absent",
                        "status": "absent-both",
                        "split_value_preview": "<missing>",
                        "split_matches_any_maintained_run": True,
                        "exact_match_labels": ["run-1"],
                        "maintained_families": {
                            "families": [
                                {
                                    "family_id": "semantic-command-context-focus-runtime-env-wsl-distro-name-1",
                                    "run_labels": ["run-1"],
                                    "value_preview": "<missing>",
                                }
                            ]
                        },
                    }
                ],
                "maintained_default_control_focus_paths": [
                    {
                        "path": "runtime_env.STDIN_CONTEXT",
                        "all_controls_share_same_value": False,
                        "control_family_alignment": {
                            "order": {"exact_one_to_one": True},
                            "query_count": {"exact_one_to_one": True},
                            "query_document_signature": {"exact_one_to_one": True},
                            "query_document_second_query": {"exact_one_to_one": True},
                        },
                        "families": [
                            {
                                "family_id": "maintained-control-focus-runtime-env-stdin-context-1",
                                "run_labels": ["qmd-default", "qmd-same-workspace-rerun"],
                                "value_preview": "pipe",
                                "order_family_ids": ["maintained-control-order-family-1"],
                                "query_count_family_ids": ["maintained-control-query-count-family-1"],
                                "query_document_signature_family_ids": ["maintained-control-replay-query-family-1"],
                                "query_document_second_query_family_ids": ["maintained-control-replay-query-second-query-family-1"],
                            },
                            {
                                "family_id": "maintained-control-focus-runtime-env-stdin-context-2",
                                "run_labels": ["qmd-null-stdin", "qmd-null-stdin-pipe"],
                                "value_preview": "null",
                                "order_family_ids": ["maintained-control-order-family-2"],
                                "query_count_family_ids": ["maintained-control-query-count-family-2"],
                                "query_document_signature_family_ids": ["maintained-control-replay-query-family-2"],
                                "query_document_second_query_family_ids": ["maintained-control-replay-query-second-query-family-2"],
                            },
                        ],
                    }
                ],
            },
            "maintained_family_summary": {
                "order": {"families": []},
                "expansion_signature": {"families": []},
                "typed_plan_signature": {"families": []},
            },
        }

        rendered = MODULE.render_human_report(report)

        self.assertIn(
            "semantic qmd command-context focus paths: runtime_env.WSL_DISTRO_NAME=absent (absent-both); split=<missing>; exact-match=yes [run-1]; maintained-families=semantic-command-context-focus-runtime-env-wsl-distro-name-1 [run-1]: <missing>",
            rendered,
        )
        self.assertIn(
            "maintained default-control semantic qmd command-context focus paths: runtime_env.STDIN_CONTEXT=maintained-control-partitioning; alignment=final-order=yes, query-count=yes, replay-query=yes, replay-query-#2=yes; families=maintained-control-focus-runtime-env-stdin-context-1 [qmd-default, qmd-same-workspace-rerun]: pipe [final-order=maintained-control-order-family-1; query-count=maintained-control-query-count-family-1; replay-query=maintained-control-replay-query-family-1; replay-query-#2=maintained-control-replay-query-second-query-family-1]; maintained-control-focus-runtime-env-stdin-context-2 [qmd-null-stdin, qmd-null-stdin-pipe]: null [final-order=maintained-control-order-family-2; query-count=maintained-control-query-count-family-2; replay-query=maintained-control-replay-query-family-2; replay-query-#2=maintained-control-replay-query-second-query-family-2]",
            rendered,
        )


class SplitBundleBranchSelectorSummaryTests(unittest.TestCase):
    def _report(
        self,
        *,
        bundle_label: str,
        default_order: list[str],
        replay_order: list[str] | None = None,
        smart_query_replay_order: list[str] | None = None,
        reset_order: list[str] | None = None,
        query_count: int | None = None,
        request_tail: list[str] | None = None,
        revealed_tail: list[str] | None = None,
        typed_plan_tail: list[str] | None = None,
        request_query_two: str,
        revealed_query_two: str,
        typed_plan_query_two: str,
        reset_request_query_two: str | None = None,
        reset_revealed_query_two: str | None = None,
        reset_typed_plan_query_two: str | None = None,
        smart_query_order: list[str] | None = None,
        default_order_divergence: str,
        semantic_focus_paths: dict | None = None,
    ) -> dict:
        return {
            "maintained_report_dir": "maintained-report",
            "split_bundle_dir": bundle_label,
            "split": {
                "order": default_order,
                "smart_query_order": smart_query_order or default_order,
                "replay_order": replay_order or default_order,
                "smart_query_replay_order": smart_query_replay_order or replay_order or default_order,
                "query_count": query_count if query_count is not None else 2 + len(request_tail or []),
                "query_document_source": "qmd-state-typed-plan",
                "query_document_signature": [
                    "lex:definition+retrieval",
                    request_query_two,
                    *(request_tail or []),
                ],
                "revealed_typed_query": [
                    "lex: definition of retrieval",
                    revealed_query_two,
                    *(revealed_tail or []),
                ],
                "typed_plan_rows": [
                    {
                        "query_signature": [
                            "lex:definition+retrieval",
                            request_query_two,
                            *(request_tail or []),
                        ],
                        "query_plan": [
                            "lex: definition of retrieval",
                            typed_plan_query_two,
                            *(typed_plan_tail or []),
                        ]
                    }
                ],
            },
            "best_matches": {
                "order": {
                    "run_label": "run-1",
                    "order_first_divergence": default_order_divergence,
                },
                "query_document_second_query": {
                    "run_label": "run-1",
                    "first_divergence": "#1: ...",
                    "split_value_preview": request_query_two,
                },
                "revealed_second_typed_query": {
                    "run_label": "run-1",
                    "first_divergence": "#1: ...",
                    "split_value_preview": revealed_query_two,
                },
                "typed_plan_second_non_hyde_query": {
                    "run_label": "run-1",
                    "first_divergence": "#1: ...",
                    "split_value_preview": typed_plan_query_two,
                },
            },
            "family_summary": {
                "split_query_document_source_exact_family_id": "query-document-source-family-1",
            },
            "maintained_family_summary": {},
            "cache_reset": {
                "split": {
                    "reset_order": reset_order or [],
                    "query_document_signature": (
                        [
                            "lex:definition+retrieval",
                            reset_request_query_two,
                        ]
                        if reset_request_query_two is not None
                        else []
                    ),
                    "reset_revealed_typed_query": (
                        [
                            "lex: definition of retrieval",
                            reset_revealed_query_two,
                        ]
                        if reset_revealed_query_two is not None
                        else []
                    ),
                    "typed_plan_rows": (
                        [
                            {
                                "query_signature": [
                                    "lex:definition+retrieval",
                                    reset_request_query_two,
                                ]
                                if reset_request_query_two is not None
                                else [],
                                "query_plan": [
                                    "lex: definition of retrieval",
                                    reset_typed_plan_query_two,
                                ]
                            }
                        ]
                        if reset_typed_plan_query_two is not None
                        else []
                    ),
                },
                "best_matches": {},
                "family_summary": {},
            },
            "split_qmd_command_context": {
                "semantic_focus_paths": semantic_focus_paths or {},
            },
        }

    def test_summarize_split_bundle_query_two_alignment_tracks_internal_lockstep(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-c",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
        ]

        summary = MODULE.summarize_split_bundle_query_two_alignment(reports)

        self.assertTrue(summary["all_bundles_internally_aligned"])
        self.assertFalse(summary["all_bundles_same_state"])
        self.assertEqual(
            [state["state_id"] for state in summary["states"]],
            [
                "aligned:vec:definition+importance+retrieval",
                "aligned:lex:importance+retrieval",
                "aligned:vec:definition+retrieval+data",
            ],
        )
        self.assertEqual(
            [state["bundle_labels"] for state in summary["states"]],
            [["split-a"], ["split-b"], ["split-c"]],
        )

    def test_summarize_split_bundle_query_two_alignment_ignores_best_match_without_maintained_family_annotations(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            )
        ]

        summary = MODULE.summarize_split_bundle_query_two_alignment(reports)

        self.assertFalse(summary["non_exact_maintained_query_two_family_state_present"])
        self.assertEqual(len(summary["states"]), 1)
        self.assertFalse(summary["states"][0]["has_maintained_query_two_family_annotations"])
        self.assertEqual(summary["states"][0]["maintained_query_two_family_states"], [])
        self.assertFalse(summary["bundle_summaries"][0]["maintained_query_two_family_state"]["has_any_surface"])

    def test_summarize_split_bundle_query_two_alignment_tracks_maintained_family_annotations(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            )
        ]
        reports[0]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec:definition+significance+retrieval",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }

        summary = MODULE.summarize_split_bundle_query_two_alignment(reports)

        self.assertTrue(summary["non_exact_maintained_query_two_family_state_present"])
        self.assertEqual(len(summary["states"]), 1)
        self.assertEqual(len(summary["states"][0]["maintained_query_two_family_states"]), 1)
        self.assertFalse(
            summary["states"][0]["maintained_query_two_family_states"][0]["all_surfaces_exact"]
        )
        self.assertEqual(
            summary["states"][0]["maintained_query_two_family_states"][0]["state_label"],
            "request=best query-document-second-query-family-1 [run-1] (#1: ...) :: vec:definition+significance+retrieval; revealed=best revealed-second-typed-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; typed-plan=best typed-plan-second-non-hyde-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance",
        )

    def test_summarize_split_bundle_smart_query_default_alignment_tracks_partial_exact_match(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-c",
                default_order=["beta.md", "zeta.md", "epsilon.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="#1: epsilon.md != beta.md",
            ),
        ]

        query_two_alignment = MODULE.summarize_split_bundle_query_two_alignment(reports)
        summary = MODULE.summarize_split_bundle_smart_query_default_alignment(
            reports,
            query_two_alignment,
        )

        self.assertTrue(summary["exact_match_present"])
        self.assertTrue(summary["partial_exact_match_present"])
        self.assertEqual(len(summary["states"]), 2)
        self.assertTrue(summary["states"][0]["exact_match_present"])
        self.assertEqual(summary["states"][0]["bundle_labels"], ["split-a"])
        self.assertEqual(summary["states"][1]["bundle_labels"], ["split-b", "split-c"])
        self.assertFalse(summary["states"][1]["all_bundles_same_default_order_state"])
        self.assertFalse(summary["states"][1]["all_bundles_same_query_two_state"])

    def test_summarize_split_bundle_smart_query_default_alignment_tracks_maintained_family_annotations(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
        ]
        reports[0]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "lex: importance of retrieval and research",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "lex: importance of retrieval and research",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "lex: importance of retrieval and research",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        reports[1]["best_matches"]["query_document_second_query"]["run_label"] = "run-2"
        reports[1]["best_matches"]["revealed_second_typed_query"]["run_label"] = "run-2"
        reports[1]["best_matches"]["typed_plan_second_non_hyde_query"]["run_label"] = "run-2"
        reports[1]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-2",
                        "run_labels": ["run-2"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-2": "query-document-second-query-family-2"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-2",
                        "run_labels": ["run-2"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-2": "revealed-second-typed-query-family-2"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-2",
                        "run_labels": ["run-2"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-2": "typed-plan-second-non-hyde-query-family-2"},
            },
        }

        query_two_alignment = MODULE.summarize_split_bundle_query_two_alignment(reports)
        summary = MODULE.summarize_split_bundle_smart_query_default_alignment(
            reports,
            query_two_alignment,
        )

        self.assertEqual(len(summary["states"]), 1)
        state = summary["states"][0]
        self.assertTrue(state["exact_match_present"])
        self.assertFalse(state["all_bundles_same_query_two_state"])
        self.assertFalse(state["all_bundles_same_maintained_query_two_family_state"])
        self.assertTrue(state["maintained_query_two_family_fanout_present"])
        self.assertTrue(state["non_exact_maintained_query_two_family_state_present"])
        self.assertTrue(summary["shared_smart_query_alignment_maintained_query_two_family_fanout_present"])
        self.assertTrue(summary["smart_query_alignment_non_exact_maintained_query_two_family_state_present"])
        self.assertEqual(
            [family_state["state_label"] for family_state in state["maintained_query_two_family_states"]],
            [
                "request=best query-document-second-query-family-1 [run-1] (#1: ...) :: lex: importance of retrieval and research; revealed=best revealed-second-typed-query-family-1 [run-1] (#1: ...) :: lex: importance of retrieval and research; typed-plan=best typed-plan-second-non-hyde-query-family-1 [run-1] (#1: ...) :: lex: importance of retrieval and research",
                "request=best query-document-second-query-family-2 [run-2] (#1: ...) :: vec: definition of retrieval and its significance; revealed=best revealed-second-typed-query-family-2 [run-2] (#1: ...) :: vec: definition of retrieval and its significance; typed-plan=best typed-plan-second-non-hyde-query-family-2 [run-2] (#1: ...) :: vec: definition of retrieval and its significance",
            ],
        )

    def test_summarize_split_bundle_smart_query_default_alignment_tracks_shared_best_maintained_family_across_query_two_fanout(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
        ]
        maintained_family_summary = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        for report in reports:
            report["maintained_family_summary"] = maintained_family_summary

        query_two_alignment = MODULE.summarize_split_bundle_query_two_alignment(reports)
        summary = MODULE.summarize_split_bundle_smart_query_default_alignment(
            reports,
            query_two_alignment,
        )

        self.assertEqual(len(summary["states"]), 1)
        state = summary["states"][0]
        self.assertTrue(state["query_two_fanout_present"])
        self.assertTrue(state["all_bundles_same_maintained_query_two_family_state"])
        self.assertTrue(state["shared_maintained_query_two_family_across_query_two_fanout_present"])
        self.assertTrue(state["shared_non_exact_maintained_query_two_family_across_query_two_fanout_present"])
        self.assertTrue(
            state[
                "shared_maintained_query_two_family_across_query_two_fanout_without_stable_reset_order_present"
            ]
        )
        self.assertTrue(
            state[
                "shared_maintained_query_two_family_across_query_two_fanout_without_stable_reset_order_and_without_shared_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertTrue(
            summary[
                "shared_smart_query_alignment_query_two_fanout_with_shared_maintained_query_two_family_state_present"
            ]
        )
        self.assertTrue(
            summary[
                "shared_smart_query_alignment_query_two_fanout_with_shared_non_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertTrue(
            summary[
                "shared_smart_query_alignment_query_two_fanout_with_shared_maintained_query_two_family_state_without_stable_reset_order_present"
            ]
        )
        self.assertTrue(
            summary[
                "shared_smart_query_alignment_query_two_fanout_with_shared_maintained_query_two_family_state_without_stable_reset_order_and_without_shared_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertTrue(
            summary[
                "shared_smart_query_alignment_exact_match_query_two_fanout_with_shared_maintained_query_two_family_state_without_stable_reset_order_and_without_shared_exact_maintained_query_two_family_state_present"
            ]
        )

    def test_summarize_split_bundle_smart_query_default_alignment_tracks_shared_query_document_source_across_query_two_fanout(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
        ]

        query_two_alignment = MODULE.summarize_split_bundle_query_two_alignment(reports)
        summary = MODULE.summarize_split_bundle_smart_query_default_alignment(
            reports,
            query_two_alignment,
        )

        state = summary["states"][0]
        self.assertTrue(state["has_non_missing_query_document_source_state"])
        self.assertTrue(state["all_bundles_same_query_document_source_state"])
        self.assertTrue(state["shared_query_document_source_across_query_two_fanout_present"])
        self.assertTrue(
            summary[
                "shared_smart_query_alignment_query_two_fanout_with_shared_query_document_source_state_present"
            ]
        )
        self.assertEqual(
            state["query_document_source_states"],
            [
                {
                    "state_id": "exact:query-document-source-family-1:qmd-state-typed-plan",
                    "state_label": "exact query-document-source-family-1 :: qmd-state-typed-plan",
                    "kind": "exact",
                    "family_id": "query-document-source-family-1",
                    "run_label": None,
                    "first_divergence": None,
                    "split_value_preview": "qmd-state-typed-plan",
                    "bundle_labels": ["split-a", "split-b"],
                }
            ],
        )

    def test_summarize_split_bundle_smart_query_default_alignment_tracks_shared_exact_maintained_family_without_stable_reset_order(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["beta.md", "zeta.md", "epsilon.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
        ]
        shared_exact_summary = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        for report in reports:
            report["family_summary"].update(
                {
                    "split_query_document_second_query_exact_family_id": "query-document-second-query-family-1",
                    "split_revealed_second_typed_query_exact_family_id": "revealed-second-typed-query-family-1",
                    "split_typed_plan_second_non_hyde_query_exact_family_id": "typed-plan-second-non-hyde-query-family-1",
                }
            )
            report["maintained_family_summary"] = shared_exact_summary

        query_two_alignment = MODULE.summarize_split_bundle_query_two_alignment(reports)
        summary = MODULE.summarize_split_bundle_smart_query_default_alignment(
            reports,
            query_two_alignment,
        )

        self.assertEqual(len(summary["states"]), 1)
        state = summary["states"][0]
        self.assertTrue(state["query_two_fanout_present"])
        self.assertTrue(state["shared_maintained_query_two_family_across_query_two_fanout_present"])
        self.assertFalse(state["shared_non_exact_maintained_query_two_family_across_query_two_fanout_present"])
        self.assertTrue(state["shared_exact_maintained_query_two_family_across_query_two_fanout_present"])
        self.assertFalse(state["query_two_fanout_with_stable_reset_order_present"])
        self.assertTrue(
            state[
                "shared_maintained_query_two_family_across_query_two_fanout_without_stable_reset_order_present"
            ]
        )
        self.assertTrue(
            state[
                "shared_exact_maintained_query_two_family_across_query_two_fanout_without_stable_reset_order_present"
            ]
        )
        self.assertFalse(
            state[
                "shared_maintained_query_two_family_across_query_two_fanout_without_stable_reset_order_and_without_shared_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertTrue(
            summary[
                "shared_smart_query_alignment_query_two_fanout_with_shared_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertFalse(
            summary[
                "shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_present"
            ]
        )
        self.assertTrue(
            summary[
                "shared_smart_query_alignment_query_two_fanout_with_shared_exact_maintained_query_two_family_state_without_stable_reset_order_present"
            ]
        )
        self.assertTrue(
            summary[
                "shared_smart_query_alignment_query_two_fanout_with_shared_maintained_query_two_family_state_without_stable_reset_order_present"
            ]
        )
        self.assertFalse(
            summary[
                "shared_smart_query_alignment_query_two_fanout_with_shared_maintained_query_two_family_state_without_stable_reset_order_and_without_shared_exact_maintained_query_two_family_state_present"
            ]
        )

    def test_summarize_split_bundle_smart_query_default_alignment_tracks_exact_green_row_without_exact_maintained_order(self) -> None:
        reports = [
            self._report(
                bundle_label="split-green-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-green-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
        ]

        query_two_alignment = MODULE.summarize_split_bundle_query_two_alignment(reports)
        summary = MODULE.summarize_split_bundle_smart_query_default_alignment(
            reports,
            query_two_alignment,
        )

        self.assertEqual(len(summary["states"]), 1)
        state = summary["states"][0]
        self.assertEqual(len(state["maintained_default_order_states"]), 1)
        self.assertTrue(
            state[
                "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_present"
            ]
        )
        self.assertTrue(
            summary[
                "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_present"
            ]
        )

    def test_summarize_split_bundle_smart_query_default_alignment_tracks_exact_green_row_without_exact_maintained_order_even_with_stable_reset_and_shared_exact_family(self) -> None:
        reports = [
            self._report(
                bundle_label="split-green-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-green-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
        ]
        shared_exact_summary = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        for report in reports:
            report["family_summary"].update(
                {
                    "split_query_document_second_query_exact_family_id": "query-document-second-query-family-1",
                    "split_revealed_second_typed_query_exact_family_id": "revealed-second-typed-query-family-1",
                    "split_typed_plan_second_non_hyde_query_exact_family_id": "typed-plan-second-non-hyde-query-family-1",
                }
            )
            report["maintained_family_summary"] = shared_exact_summary

        query_two_alignment = MODULE.summarize_split_bundle_query_two_alignment(reports)
        summary = MODULE.summarize_split_bundle_smart_query_default_alignment(
            reports,
            query_two_alignment,
        )

        self.assertEqual(len(summary["states"]), 1)
        state = summary["states"][0]
        self.assertTrue(
            state[
                "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_present"
            ]
        )
        self.assertTrue(state["query_two_fanout_with_stable_reset_order_present"])
        self.assertTrue(state["shared_exact_maintained_query_two_family_across_query_two_fanout_present"])
        self.assertTrue(
            state[
                "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_with_stable_reset_order_and_shared_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertTrue(
            summary[
                "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_reset_order_and_shared_exact_maintained_query_two_family_state_present"
            ]
        )

    def test_summarize_split_bundle_smart_query_default_alignment_tracks_exact_green_row_without_exact_maintained_order_even_with_stable_runtime_env_focus(self) -> None:
        reports = [
            self._report(
                bundle_label="split-green-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
            self._report(
                bundle_label="split-green-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
        ]
        shared_best_summary = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        for report in reports:
            report["maintained_family_summary"] = shared_best_summary

        query_two_alignment = MODULE.summarize_split_bundle_query_two_alignment(reports)
        summary = MODULE.summarize_split_bundle_smart_query_default_alignment(
            reports,
            query_two_alignment,
        )

        self.assertEqual(len(summary["states"]), 1)
        state = summary["states"][0]
        self.assertTrue(
            state[
                "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_present"
            ]
        )
        self.assertTrue(
            state[
                "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_and_shared_non_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertTrue(
            summary[
                "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_present"
            ]
        )
        self.assertTrue(
            summary[
                "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_and_shared_non_exact_maintained_query_two_family_state_present"
            ]
        )

    def test_summarize_split_bundle_smart_query_default_alignment_tracks_exact_green_row_without_exact_maintained_order_even_with_stable_runtime_env_focus_reset_order_and_shared_exact_family(self) -> None:
        reports = [
            self._report(
                bundle_label="split-green-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
            self._report(
                bundle_label="split-green-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
        ]
        shared_exact_summary = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        for report in reports:
            report["family_summary"].update(
                {
                    "split_query_document_second_query_exact_family_id": "query-document-second-query-family-1",
                    "split_revealed_second_typed_query_exact_family_id": "revealed-second-typed-query-family-1",
                    "split_typed_plan_second_non_hyde_query_exact_family_id": "typed-plan-second-non-hyde-query-family-1",
                }
            )
            report["maintained_family_summary"] = shared_exact_summary

        query_two_alignment = MODULE.summarize_split_bundle_query_two_alignment(reports)
        summary = MODULE.summarize_split_bundle_smart_query_default_alignment(
            reports,
            query_two_alignment,
        )

        self.assertEqual(len(summary["states"]), 1)
        state = summary["states"][0]
        self.assertTrue(
            state[
                "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_and_stable_reset_order_and_shared_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertTrue(
            summary[
                "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_and_stable_reset_order_and_shared_exact_maintained_query_two_family_state_present"
            ]
        )

    def test_summarize_split_bundle_runtime_env_default_order_query_two_correlation_tracks_host_sensitive_default_order_fanout(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
        ]
        reports[0]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        reports[1]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-2",
                        "run_labels": ["run-2"],
                        "value_preview": "lex: importance of retrieval and research",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-2"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-2",
                        "run_labels": ["run-2"],
                        "value_preview": "lex: importance of retrieval and research",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-2"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-2",
                        "run_labels": ["run-2"],
                        "value_preview": "lex: importance of retrieval and research",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-2"},
            },
        }
        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        correlation = summary["runtime_env_default_order_query_two_correlation"]

        self.assertTrue(correlation["shared_runtime_env_state_default_order_query_two_fanout_present"])
        self.assertTrue(
            correlation[
                "shared_runtime_env_state_default_order_query_two_fanout_with_non_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertEqual(len(correlation["states"]), 1)
        self.assertEqual(len(correlation["states"][0]["default_order_states"]), 2)
        self.assertTrue(
            correlation["states"][0]["default_order_states"][0][
                "exact_smart_query_alignment_without_exact_maintained_default_order_state_present"
            ]
        )
        self.assertTrue(
            correlation["states"][0]["default_order_states"][1][
                "has_smart_query_alignment_annotations"
            ]
        )

    def test_summarize_split_bundle_smart_query_default_alignment_tracks_stable_reset_order_plus_shared_best_maintained_family(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
        ]
        maintained_family_summary = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        for report in reports:
            report["maintained_family_summary"] = maintained_family_summary

        query_two_alignment = MODULE.summarize_split_bundle_query_two_alignment(reports)
        summary = MODULE.summarize_split_bundle_smart_query_default_alignment(
            reports,
            query_two_alignment,
        )

        self.assertEqual(len(summary["states"]), 1)
        state = summary["states"][0]
        self.assertTrue(state["query_two_fanout_with_stable_reset_order_present"])
        self.assertTrue(
            state[
                "query_two_fanout_with_stable_reset_order_and_shared_maintained_query_two_family_state_present"
            ]
        )
        self.assertTrue(
            state[
                "query_two_fanout_with_stable_reset_order_and_shared_non_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertTrue(
            summary[
                "shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_and_shared_maintained_query_two_family_state_present"
            ]
        )
        self.assertTrue(
            summary[
                "shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_and_shared_non_exact_maintained_query_two_family_state_present"
            ]
        )

    def test_summarize_split_bundle_smart_query_default_alignment_tracks_separate_stable_reset_and_shared_best_states(self) -> None:
        reports = [
            self._report(
                bundle_label="split-stable-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-stable-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-shared-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-shared-b",
                default_order=["beta.md", "zeta.md", "epsilon.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:effective+retrieval",
                revealed_query_two="lex: importance of effective retrieval",
                typed_plan_query_two="lex: importance of effective retrieval",
                default_order_divergence="#1: epsilon.md != beta.md",
            ),
        ]
        reports[0]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [{"family_id": "query-document-second-query-family-1", "run_labels": ["run-1"], "value_preview": "vec: definition of retrieval and its significance"}],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [{"family_id": "revealed-second-typed-query-family-1", "run_labels": ["run-1"], "value_preview": "vec: definition of retrieval and its significance"}],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [{"family_id": "typed-plan-second-non-hyde-query-family-1", "run_labels": ["run-1"], "value_preview": "vec: definition of retrieval and its significance"}],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        reports[1]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [{"family_id": "query-document-second-query-family-2", "run_labels": ["run-1"], "value_preview": "lex: importance of retrieval in practice"}],
                "run_to_family_id": {"run-1": "query-document-second-query-family-2"},
            },
            "revealed_second_typed_query": {
                "families": [{"family_id": "revealed-second-typed-query-family-2", "run_labels": ["run-1"], "value_preview": "lex: importance of retrieval in practice"}],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-2"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [{"family_id": "typed-plan-second-non-hyde-query-family-2", "run_labels": ["run-1"], "value_preview": "lex: importance of retrieval in practice"}],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-2"},
            },
        }
        shared_best_summary = {
            "query_document_second_query": {
                "families": [{"family_id": "query-document-second-query-family-3", "run_labels": ["run-1"], "value_preview": "vec: definition of retrieval and its significance"}],
                "run_to_family_id": {"run-1": "query-document-second-query-family-3"},
            },
            "revealed_second_typed_query": {
                "families": [{"family_id": "revealed-second-typed-query-family-3", "run_labels": ["run-1"], "value_preview": "vec: definition of retrieval and its significance"}],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-3"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [{"family_id": "typed-plan-second-non-hyde-query-family-3", "run_labels": ["run-1"], "value_preview": "vec: definition of retrieval and its significance"}],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-3"},
            },
        }
        reports[2]["maintained_family_summary"] = shared_best_summary
        reports[3]["maintained_family_summary"] = shared_best_summary

        query_two_alignment = MODULE.summarize_split_bundle_query_two_alignment(reports)
        summary = MODULE.summarize_split_bundle_smart_query_default_alignment(
            reports,
            query_two_alignment,
        )

        self.assertTrue(summary["shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_present"])
        self.assertTrue(
            summary[
                "shared_smart_query_alignment_query_two_fanout_with_shared_non_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertFalse(
            summary[
                "shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_and_shared_non_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertTrue(
            summary[
                "shared_smart_query_alignment_query_two_fanout_with_separate_stable_reset_order_and_shared_non_exact_maintained_query_two_family_states_present"
            ]
        )

    def test_summarize_split_bundle_smart_query_default_alignment_tracks_separate_stable_reset_and_shared_exact_family_states(self) -> None:
        reports = [
            self._report(
                bundle_label="split-stable-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-stable-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-shared-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-shared-b",
                default_order=["beta.md", "zeta.md", "epsilon.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:effective+retrieval",
                revealed_query_two="lex: importance of effective retrieval",
                typed_plan_query_two="lex: importance of effective retrieval",
                default_order_divergence="#1: epsilon.md != beta.md",
            ),
        ]
        reports[0]["family_summary"].update(
            {
                "split_query_document_second_query_exact_family_id": "query-document-second-query-family-1",
                "split_revealed_second_typed_query_exact_family_id": "revealed-second-typed-query-family-1",
                "split_typed_plan_second_non_hyde_query_exact_family_id": "typed-plan-second-non-hyde-query-family-1",
            }
        )
        reports[0]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [{"family_id": "query-document-second-query-family-1", "run_labels": ["run-1"], "value_preview": "lex: importance of retrieval"}],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [{"family_id": "revealed-second-typed-query-family-1", "run_labels": ["run-1"], "value_preview": "lex: importance of retrieval"}],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [{"family_id": "typed-plan-second-non-hyde-query-family-1", "run_labels": ["run-1"], "value_preview": "lex: importance of retrieval"}],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        reports[1]["family_summary"].update(
            {
                "split_query_document_second_query_exact_family_id": "query-document-second-query-family-2",
                "split_revealed_second_typed_query_exact_family_id": "revealed-second-typed-query-family-2",
                "split_typed_plan_second_non_hyde_query_exact_family_id": "typed-plan-second-non-hyde-query-family-2",
            }
        )
        reports[1]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [{"family_id": "query-document-second-query-family-2", "run_labels": ["run-2"], "value_preview": "vec: definition of retrieval and its importance"}],
                "run_to_family_id": {"run-2": "query-document-second-query-family-2"},
            },
            "revealed_second_typed_query": {
                "families": [{"family_id": "revealed-second-typed-query-family-2", "run_labels": ["run-2"], "value_preview": "vec: definition of retrieval and its importance"}],
                "run_to_family_id": {"run-2": "revealed-second-typed-query-family-2"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [{"family_id": "typed-plan-second-non-hyde-query-family-2", "run_labels": ["run-2"], "value_preview": "vec: definition of retrieval and its importance"}],
                "run_to_family_id": {"run-2": "typed-plan-second-non-hyde-query-family-2"},
            },
        }
        shared_exact_summary = {
            "query_document_second_query": {
                "families": [{"family_id": "query-document-second-query-family-3", "run_labels": ["run-3"], "value_preview": "vec: definition of retrieval in data processing"}],
                "run_to_family_id": {"run-3": "query-document-second-query-family-3"},
            },
            "revealed_second_typed_query": {
                "families": [{"family_id": "revealed-second-typed-query-family-3", "run_labels": ["run-3"], "value_preview": "vec: definition of retrieval in data processing"}],
                "run_to_family_id": {"run-3": "revealed-second-typed-query-family-3"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [{"family_id": "typed-plan-second-non-hyde-query-family-3", "run_labels": ["run-3"], "value_preview": "vec: definition of retrieval in data processing"}],
                "run_to_family_id": {"run-3": "typed-plan-second-non-hyde-query-family-3"},
            },
        }
        for report in reports[2:]:
            report["family_summary"].update(
                {
                    "split_query_document_second_query_exact_family_id": "query-document-second-query-family-3",
                    "split_revealed_second_typed_query_exact_family_id": "revealed-second-typed-query-family-3",
                    "split_typed_plan_second_non_hyde_query_exact_family_id": "typed-plan-second-non-hyde-query-family-3",
                }
            )
            report["maintained_family_summary"] = shared_exact_summary

        query_two_alignment = MODULE.summarize_split_bundle_query_two_alignment(reports)
        summary = MODULE.summarize_split_bundle_smart_query_default_alignment(
            reports,
            query_two_alignment,
        )

        self.assertTrue(summary["shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_present"])
        self.assertTrue(
            summary[
                "shared_smart_query_alignment_query_two_fanout_with_shared_maintained_query_two_family_state_present"
            ]
        )
        self.assertFalse(
            summary[
                "shared_smart_query_alignment_query_two_fanout_with_shared_non_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertTrue(
            summary[
                "shared_smart_query_alignment_query_two_fanout_with_shared_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertFalse(
            summary[
                "shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_and_shared_maintained_query_two_family_state_present"
            ]
        )
        self.assertFalse(
            summary[
                "shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_and_shared_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertTrue(
            summary[
                "shared_smart_query_alignment_query_two_fanout_with_separate_stable_reset_order_and_shared_maintained_query_two_family_states_present"
            ]
        )
        self.assertFalse(
            summary[
                "shared_smart_query_alignment_query_two_fanout_with_separate_stable_reset_order_and_shared_non_exact_maintained_query_two_family_states_present"
            ]
        )
        self.assertTrue(
            summary[
                "shared_smart_query_alignment_query_two_fanout_with_separate_stable_reset_order_and_shared_exact_maintained_query_two_family_states_present"
            ]
        )

    def test_summarize_split_bundle_default_order_query_two_correlation_tracks_order_family_fanout(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-c",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
        ]
        reports[0]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        reports[2]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-2",
                        "run_labels": ["run-2"],
                        "value_preview": "lex: importance of retrieval and research",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-2"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-2",
                        "run_labels": ["run-2"],
                        "value_preview": "lex: importance of retrieval and research",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-2"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-2",
                        "run_labels": ["run-2"],
                        "value_preview": "lex: importance of retrieval and research",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-2"},
            },
        }

        query_two_alignment = MODULE.summarize_split_bundle_query_two_alignment(reports)
        summary = MODULE.summarize_split_bundle_default_order_query_two_correlation(
            reports,
            query_two_alignment,
        )

        self.assertTrue(summary["shared_default_order_state_fanout_present"])
        self.assertEqual(len(summary["states"]), 2)
        self.assertEqual(summary["states"][0]["bundle_labels"], ["split-a", "split-c"])
        self.assertFalse(summary["states"][0]["all_bundles_same_query_two_state"])
        self.assertEqual(
            [state["state_id"] for state in summary["states"][0]["query_two_states"]],
            [
                "aligned:vec:definition+importance+retrieval",
                "aligned:vec:definition+retrieval+data",
            ],
        )
        self.assertTrue(summary["shared_default_order_state_maintained_query_two_family_fanout_present"])
        self.assertEqual(
            len(summary["states"][0]["maintained_query_two_family_states"]),
            2,
        )
        self.assertTrue(summary["states"][0]["maintained_query_two_family_fanout_present"])

    def test_summarize_split_bundle_query_two_order_family_fanout_tracks_multi_order_families(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["epsilon.md", "zeta.md", "beta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-c",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                replay_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=[],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
        ]

        query_two_alignment = MODULE.summarize_split_bundle_query_two_alignment(reports)
        summary = MODULE.summarize_split_bundle_query_two_order_family_fanout(
            reports,
            query_two_alignment,
        )

        self.assertTrue(summary["shared_query_two_state_multi_order_fanout_present"])
        self.assertEqual(len(summary["states"]), 2)
        self.assertEqual(summary["states"][0]["bundle_labels"], ["split-a", "split-b"])
        self.assertFalse(summary["states"][0]["default_order_fanout_present"])
        self.assertTrue(summary["states"][0]["replay_order_fanout_present"])
        self.assertTrue(summary["states"][0]["reset_order_fanout_present"])

    def test_summarize_split_bundle_query_two_later_query_fanout_tracks_tail_families(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                query_count=4,
                request_tail=["vec:importance+retrieval+used"],
                revealed_tail=["vec: importance of retrieval and how it is used"],
                typed_plan_tail=["vec: importance of retrieval and how it is used"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                query_count=5,
                request_tail=["vec:importance+retrieval+used", "vec:retrieval+contexts"],
                revealed_tail=[
                    "vec: importance of retrieval and how it is used",
                    "vec: retrieval in different contexts",
                ],
                typed_plan_tail=[
                    "vec: importance of retrieval and how it is used",
                    "vec: retrieval in different contexts",
                ],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-c",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                query_count=3,
                request_tail=[],
                revealed_tail=[],
                typed_plan_tail=[],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
        ]

        query_two_alignment = MODULE.summarize_split_bundle_query_two_alignment(reports)
        summary = MODULE.summarize_split_bundle_query_two_later_query_fanout(
            reports,
            query_two_alignment,
        )

        self.assertTrue(summary["shared_query_two_state_later_query_fanout_present"])
        self.assertFalse(summary["shared_query_two_state_later_query_branch_fanout_present"])
        self.assertTrue(summary["shared_query_two_state_deeper_later_query_fanout_present"])
        self.assertFalse(summary["shared_query_two_state_tail_only_later_query_fanout_present"])
        self.assertEqual(len(summary["states"]), 2)
        self.assertEqual(summary["states"][0]["bundle_labels"], ["split-a", "split-b"])
        self.assertTrue(summary["states"][0]["query_count_fanout_present"])
        self.assertFalse(summary["states"][0]["request_first_later_query_fanout_present"])
        self.assertFalse(summary["states"][0]["revealed_first_later_query_fanout_present"])
        self.assertFalse(summary["states"][0]["typed_plan_first_later_query_fanout_present"])
        self.assertTrue(summary["states"][0]["request_tail_fanout_present"])
        self.assertTrue(summary["states"][0]["revealed_tail_fanout_present"])
        self.assertTrue(summary["states"][0]["typed_plan_tail_fanout_present"])
        self.assertTrue(summary["states"][0]["deeper_later_query_fanout_present"])
        self.assertEqual(summary["states"][0]["later_query_branch_fanout_surfaces"], [])
        self.assertEqual(summary["states"][0]["later_query_branch_fanout_scope_label"], "none")
        self.assertEqual(
            summary["states"][0]["later_query_fanout_surfaces"],
            ["query-count", "request-tail", "revealed-tail", "typed-plan-tail"],
        )
        self.assertEqual(
            summary["states"][0]["later_query_fanout_scope_label"],
            "query-count + request-tail + revealed-tail + typed-plan-tail",
        )

    def test_summarize_split_bundle_query_two_later_query_fanout_marks_tail_only_scope(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+importance+retrieval+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+importance+retrieval+speculative"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:retrieval+development+speculative+understanding"],
                revealed_tail=[],
                typed_plan_tail=["hyde:retrieval+development+speculative+understanding"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
        ]

        query_two_alignment = MODULE.summarize_split_bundle_query_two_alignment(reports)
        summary = MODULE.summarize_split_bundle_query_two_later_query_fanout(
            reports,
            query_two_alignment,
        )

        self.assertTrue(summary["shared_query_two_state_later_query_fanout_present"])
        self.assertTrue(summary["shared_query_two_state_later_query_branch_fanout_present"])
        self.assertFalse(summary["shared_query_two_state_deeper_later_query_fanout_present"])
        self.assertTrue(summary["shared_query_two_state_tail_only_later_query_fanout_present"])
        self.assertEqual(len(summary["states"]), 1)
        self.assertEqual(summary["states"][0]["bundle_labels"], ["split-a", "split-b"])
        self.assertFalse(summary["states"][0]["query_count_fanout_present"])
        self.assertTrue(summary["states"][0]["request_first_later_query_fanout_present"])
        self.assertFalse(summary["states"][0]["revealed_first_later_query_fanout_present"])
        self.assertTrue(summary["states"][0]["typed_plan_first_later_query_fanout_present"])
        self.assertTrue(summary["states"][0]["request_tail_fanout_present"])
        self.assertFalse(summary["states"][0]["revealed_tail_fanout_present"])
        self.assertTrue(summary["states"][0]["typed_plan_tail_fanout_present"])
        self.assertFalse(summary["states"][0]["deeper_later_query_fanout_present"])
        self.assertEqual(
            summary["states"][0]["later_query_branch_fanout_surfaces"],
            ["request", "typed-plan"],
        )
        self.assertEqual(
            summary["states"][0]["later_query_branch_fanout_scope_label"],
            "request + typed-plan",
        )
        self.assertEqual(
            summary["states"][0]["later_query_fanout_surfaces"],
            ["request-tail", "typed-plan-tail"],
        )
        self.assertEqual(
            summary["states"][0]["later_query_fanout_scope_label"],
            "request-tail + typed-plan-tail",
        )
        self.assertTrue(summary["states"][0]["tail_only_later_query_fanout_present"])

    def test_summarize_split_bundle_query_two_later_query_order_family_fanout_tracks_reset_drift_after_tail_alignment(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
        ]

        query_two_alignment = MODULE.summarize_split_bundle_query_two_alignment(reports)
        summary = MODULE.summarize_split_bundle_query_two_later_query_order_family_fanout(
            reports,
            query_two_alignment,
        )

        self.assertTrue(summary["shared_query_two_later_query_state_multi_order_fanout_present"])
        self.assertTrue(summary["shared_query_two_later_query_state_reset_only_order_fanout_present"])
        self.assertEqual(len(summary["states"]), 1)
        self.assertEqual(summary["states"][0]["bundle_labels"], ["split-a", "split-b"])
        self.assertFalse(summary["states"][0]["default_order_fanout_present"])
        self.assertFalse(summary["states"][0]["replay_order_fanout_present"])
        self.assertTrue(summary["states"][0]["reset_order_fanout_present"])
        self.assertEqual(summary["states"][0]["order_fanout_surfaces"], ["cache-reset"])
        self.assertEqual(summary["states"][0]["order_fanout_scope_label"], "cache-reset only")
        self.assertTrue(summary["states"][0]["reset_only_order_fanout_present"])

    def test_summarize_split_bundle_query_two_later_query_order_family_fanout_tracks_maintained_family_annotations(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
        ]
        for report in reports:
            report["maintained_family_summary"] = {
                "query_document_second_query": {
                    "families": [
                        {
                            "family_id": "query-document-second-query-family-1",
                            "run_labels": ["run-1"],
                            "value_preview": "vec: definition of retrieval and its significance",
                        }
                    ],
                    "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
                },
                "revealed_second_typed_query": {
                    "families": [
                        {
                            "family_id": "revealed-second-typed-query-family-1",
                            "run_labels": ["run-1"],
                            "value_preview": "vec: definition of retrieval and its significance",
                        }
                    ],
                    "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
                },
                "typed_plan_second_non_hyde_query": {
                    "families": [
                        {
                            "family_id": "typed-plan-second-non-hyde-query-family-1",
                            "run_labels": ["run-1"],
                            "value_preview": "vec: definition of retrieval and its significance",
                        }
                    ],
                    "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
                },
            }

        query_two_alignment = MODULE.summarize_split_bundle_query_two_alignment(reports)
        summary = MODULE.summarize_split_bundle_query_two_later_query_order_family_fanout(
            reports,
            query_two_alignment,
        )

        self.assertTrue(summary["shared_query_two_later_query_state_multi_order_fanout_present"])
        self.assertTrue(
            summary[
                "shared_query_two_later_query_state_multi_order_fanout_with_non_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertTrue(summary["states"][0]["has_maintained_query_two_family_annotations"])
        self.assertTrue(summary["states"][0]["non_exact_maintained_query_two_family_state_present"])
        self.assertTrue(
            summary["states"][0][
                "multi_order_fanout_with_non_exact_maintained_query_two_family_state_present"
            ]
        )

    def test_summarize_cache_reset_transition_exposes_reset_query_signature_for_branch_alignment(self) -> None:
        summary = MODULE.summarize_cache_reset_transition(
            label="split",
            default_order=["epsilon.md", "beta.md", "zeta.md"],
            reset_order=["epsilon.md", "beta.md", "zeta.md"],
            default_snapshot=None,
            reset_pre_snapshot=None,
            reset_post_snapshot=None,
            reset_typed_row_override={
                "query_signature": [
                    "lex:definition+retrieval",
                    "vec:definition+importance+retrieval",
                ],
                "query_plan": [
                    "lex: definition of retrieval",
                    "vec: definition of retrieval and its importance",
                ],
            },
        )

        self.assertEqual(
            summary["query_document_signature"],
            ["lex:definition+retrieval", "vec:definition+importance+retrieval"],
        )
        self.assertEqual(
            MODULE.query_document_second_query_from_run(summary),
            "vec:definition+importance+retrieval",
        )

    def test_summarize_split_bundle_query_two_later_query_reset_query_two_fanout_tracks_reset_query_two_drift_after_tail_alignment(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                reset_request_query_two="vec:definition+importance+retrieval",
                reset_revealed_query_two="vec: definition of retrieval and its importance",
                reset_typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
        ]

        query_two_alignment = MODULE.summarize_split_bundle_query_two_alignment(reports)
        cache_reset_query_two_alignment = MODULE.summarize_split_bundle_cache_reset_query_two_alignment(reports)
        summary = MODULE.summarize_split_bundle_query_two_later_query_reset_query_two_fanout(
            reports,
            query_two_alignment,
            cache_reset_query_two_alignment,
        )

        self.assertTrue(summary["shared_query_two_later_query_state_reset_query_two_fanout_present"])
        self.assertEqual(len(summary["states"]), 1)
        self.assertEqual(summary["states"][0]["bundle_labels"], ["split-a", "split-b"])
        self.assertTrue(summary["states"][0]["cache_reset_query_two_fanout_present"])
        self.assertEqual(
            [state["state_label"] for state in summary["states"][0]["cache_reset_query_two_states"]],
            [
                "missing",
                "aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance",
            ],
        )

    def test_summarize_split_bundle_query_two_later_query_reset_query_two_fanout_tracks_maintained_family_annotations(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                reset_revealed_query_two="vec: definition of retrieval and its importance",
                reset_typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
        ]
        for report in reports:
            report["maintained_family_summary"] = {
                "query_document_second_query": {
                    "families": [
                        {
                            "family_id": "query-document-second-query-family-1",
                            "run_labels": ["run-1"],
                            "value_preview": "vec: definition of retrieval and its significance",
                        }
                    ],
                    "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
                },
                "revealed_second_typed_query": {
                    "families": [
                        {
                            "family_id": "revealed-second-typed-query-family-1",
                            "run_labels": ["run-1"],
                            "value_preview": "vec: definition of retrieval and its significance",
                        }
                    ],
                    "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
                },
                "typed_plan_second_non_hyde_query": {
                    "families": [
                        {
                            "family_id": "typed-plan-second-non-hyde-query-family-1",
                            "run_labels": ["run-1"],
                            "value_preview": "vec: definition of retrieval and its significance",
                        }
                    ],
                    "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
                },
            }

        query_two_alignment = MODULE.summarize_split_bundle_query_two_alignment(reports)
        cache_reset_query_two_alignment = MODULE.summarize_split_bundle_cache_reset_query_two_alignment(reports)
        summary = MODULE.summarize_split_bundle_query_two_later_query_reset_query_two_fanout(
            reports,
            query_two_alignment,
            cache_reset_query_two_alignment,
        )

        self.assertTrue(summary["shared_query_two_later_query_state_reset_query_two_fanout_present"])
        self.assertTrue(
            summary[
                "shared_query_two_later_query_state_reset_query_two_fanout_with_non_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertTrue(summary["states"][0]["has_maintained_query_two_family_annotations"])
        self.assertTrue(summary["states"][0]["non_exact_maintained_query_two_family_state_present"])
        self.assertTrue(
            summary["states"][0][
                "reset_query_two_fanout_with_non_exact_maintained_query_two_family_state_present"
            ]
        )

    def test_summarize_split_bundle_query_two_later_query_reset_branch_coupling_tracks_maintained_family_annotations(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                reset_revealed_query_two="vec: definition of retrieval and its importance",
                reset_typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-c",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["zeta.md", "epsilon.md", "beta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                reset_revealed_query_two="lex: importance of effective retrieval",
                reset_typed_plan_query_two="lex: importance of effective retrieval",
                default_order_divergence="none",
            ),
        ]
        for report in reports:
            report["maintained_family_summary"] = {
                "query_document_second_query": {
                    "families": [
                        {
                            "family_id": "query-document-second-query-family-1",
                            "run_labels": ["run-1"],
                            "value_preview": "vec: definition of retrieval and its significance",
                        }
                    ],
                    "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
                },
                "revealed_second_typed_query": {
                    "families": [
                        {
                            "family_id": "revealed-second-typed-query-family-1",
                            "run_labels": ["run-1"],
                            "value_preview": "vec: definition of retrieval and its significance",
                        }
                    ],
                    "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
                },
                "typed_plan_second_non_hyde_query": {
                    "families": [
                        {
                            "family_id": "typed-plan-second-non-hyde-query-family-1",
                            "run_labels": ["run-1"],
                            "value_preview": "vec: definition of retrieval and its significance",
                        }
                    ],
                    "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
                },
            }

        query_two_alignment = MODULE.summarize_split_bundle_query_two_alignment(reports)
        cache_reset_query_two_alignment = MODULE.summarize_split_bundle_cache_reset_query_two_alignment(reports)
        summary = MODULE.summarize_split_bundle_query_two_later_query_reset_branch_coupling(
            reports,
            query_two_alignment,
            cache_reset_query_two_alignment,
        )

        self.assertTrue(summary["shared_query_two_later_query_state_reset_branch_order_coupled_present"])
        self.assertTrue(
            summary[
                "shared_query_two_later_query_state_reset_branch_order_coupled_with_non_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertTrue(summary["states"][0]["has_maintained_query_two_family_annotations"])
        self.assertTrue(summary["states"][0]["non_exact_maintained_query_two_family_state_present"])
        self.assertTrue(
            summary["states"][0][
                "reset_branch_order_coupled_with_non_exact_maintained_query_two_family_state_present"
            ]
        )

    def test_summarize_split_bundle_branch_selector_reports_adds_runtime_retarget_gate_and_family_decision_memo(self) -> None:
        replay_order = ["beta.md", "epsilon.md", "zeta.md"]
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=replay_order,
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                replay_order=replay_order,
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
        ]
        reports[0]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [{"family_id": "query-document-second-query-family-1", "run_labels": ["run-1"], "value_preview": "vec: definition of retrieval and its significance"}],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [{"family_id": "revealed-second-typed-query-family-1", "run_labels": ["run-1"], "value_preview": "vec: definition of retrieval and its significance"}],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [{"family_id": "typed-plan-second-non-hyde-query-family-1", "run_labels": ["run-1"], "value_preview": "vec: definition of retrieval and its significance"}],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        reports[1]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [{"family_id": "query-document-second-query-family-2", "run_labels": ["run-2"], "value_preview": "lex: importance of retrieval and research"}],
                "run_to_family_id": {"run-1": "query-document-second-query-family-2"},
            },
            "revealed_second_typed_query": {
                "families": [{"family_id": "revealed-second-typed-query-family-2", "run_labels": ["run-2"], "value_preview": "lex: importance of retrieval and research"}],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-2"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [{"family_id": "typed-plan-second-non-hyde-query-family-2", "run_labels": ["run-2"], "value_preview": "lex: importance of retrieval and research"}],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-2"},
            },
        }

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        seam_buckets = {bucket["bucket_key"]: bucket for bucket in summary["seam_buckets"]}
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertEqual(summary["family_decision_memo"]["classification"], "mixed-case")
        self.assertEqual(summary["runtime_retarget_gate"]["status"], "blocked_by_branch_fanout")
        self.assertFalse(summary["runtime_retarget_gate"]["allow_runtime_retarget"])
        self.assertEqual(seam_buckets["default_order"]["status"], "open")
        self.assertEqual(seam_buckets["query_two"]["status"], "open")
        self.assertEqual(seam_buckets["replay_order"]["status"], "closed")
        self.assertIn("default order", summary["runtime_retarget_gate"]["blocking_bucket_labels"])
        self.assertIn("query-#2", summary["runtime_retarget_gate"]["blocking_bucket_labels"])
        self.assertEqual(
            summary["runtime_retarget_gate"]["blocking_bucket_review_lines"],
            [
                "default_order=default order (2 same-path default-order states across split bundles; shared qmd replay-order state still spans conflicting default-order/query-#2 states; shared runtime-env focus still spans conflicting default-order/query-#2 states)",
                "after_reset_order=after-reset order (shared cache-reset order still spans conflicting default-order/query-#2 states)",
                "query_two=query-#2 (2 internally aligned query-#2 states still fan out across split bundles; at least one aligned query-#2 branch still only best-matches maintained query-#2 families)",
            ],
        )
        self.assertIn("family decision memo:", rendered)
        self.assertIn("- classification: mixed-case", rendered)
        self.assertIn(
            "runtime-retarget gate: blocked_by_branch_fanout (allow_runtime_retarget=no)",
            rendered,
        )
        self.assertIn(
            "- blocking seam review lines: default_order=default order (2 same-path default-order states across split bundles; shared qmd replay-order state still spans conflicting default-order/query-#2 states; shared runtime-env focus still spans conflicting default-order/query-#2 states), after_reset_order=after-reset order (shared cache-reset order still spans conflicting default-order/query-#2 states), and query_two=query-#2 (2 internally aligned query-#2 states still fan out across split bundles; at least one aligned query-#2 branch still only best-matches maintained query-#2 families)",
            rendered,
        )
        self.assertIn("- query-#2: open", rendered)

    def test_summarize_split_bundle_branch_selector_reports_classifies_later_query_drift_bucket(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["epsilon.md", "beta.md", "zeta.md"],
                request_tail=["lex:later+a"],
                revealed_tail=["lex: later a"],
                typed_plan_tail=["lex: later a"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["epsilon.md", "beta.md", "zeta.md"],
                request_tail=["lex:later+b"],
                revealed_tail=["lex: later b"],
                typed_plan_tail=["lex: later b"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
        ]

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        seam_buckets = {bucket["bucket_key"]: bucket for bucket in summary["seam_buckets"]}

        self.assertEqual(summary["family_decision_memo"]["classification"], "qmd-branch-fanout")
        self.assertEqual(seam_buckets["default_order"]["status"], "closed")
        self.assertEqual(seam_buckets["query_two"]["status"], "closed")
        self.assertEqual(seam_buckets["later_query_drift"]["status"], "open")
        self.assertEqual(
            summary["runtime_retarget_gate"]["blocking_bucket_labels"],
            ["later-query drift"],
        )

    def test_summarize_split_bundle_branch_selector_reports_surfaces_dominant_family_narrowing_candidates(self) -> None:
        replay_order = ["beta.md", "epsilon.md", "zeta.md"]
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=replay_order,
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=replay_order,
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-c",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                replay_order=replay_order,
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
        ]
        reports[0]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [{"family_id": "query-document-second-query-family-1", "run_labels": ["run-1"], "value_preview": "vec: definition of retrieval and its significance"}],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [{"family_id": "revealed-second-typed-query-family-1", "run_labels": ["run-1"], "value_preview": "vec: definition of retrieval and its significance"}],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [{"family_id": "typed-plan-second-non-hyde-query-family-1", "run_labels": ["run-1"], "value_preview": "vec: definition of retrieval and its significance"}],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        reports[1]["maintained_family_summary"] = reports[0]["maintained_family_summary"]
        reports[2]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [{"family_id": "query-document-second-query-family-2", "run_labels": ["run-2"], "value_preview": "lex: importance of retrieval and research"}],
                "run_to_family_id": {"run-1": "query-document-second-query-family-2"},
            },
            "revealed_second_typed_query": {
                "families": [{"family_id": "revealed-second-typed-query-family-2", "run_labels": ["run-2"], "value_preview": "lex: importance of retrieval and research"}],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-2"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [{"family_id": "typed-plan-second-non-hyde-query-family-2", "run_labels": ["run-2"], "value_preview": "lex: importance of retrieval and research"}],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-2"},
            },
        }

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)
        narrowing = summary["compatibility_target_narrowing"]

        self.assertEqual(narrowing["status"], "dominant_family_candidate_ready")
        self.assertEqual(
            narrowing["candidate_bucket_labels"],
            ["default order", "after-reset order", "query-#2"],
        )
        self.assertEqual(narrowing["unresolved_bucket_labels"], [])
        self.assertEqual(narrowing["open_bucket_count"], 3)
        self.assertEqual(narrowing["ready_bucket_count"], 3)
        self.assertTrue(narrowing["freeze_ready"])
        self.assertEqual(narrowing["contract_status"], "ready_to_freeze")
        self.assertEqual(
            [(contract["bucket_key"], contract["state_label"]) for contract in narrowing["bucket_contracts"]],
            [
                ("default_order", "best run-1 (none) :: epsilon.md, beta.md, zeta.md"),
                ("after_reset_order", "missing"),
                (
                    "query_two",
                    "aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance",
                ),
            ],
        )
        self.assertIn("default_order=best run-1 (none) :: epsilon.md, beta.md, zeta.md", narrowing["contract_key"])
        self.assertIn("after_reset_order=missing", narrowing["contract_key"])
        self.assertIn("query_two=aligned vec:definition+importance+retrieval", narrowing["contract_key"])
        self.assertEqual(
            [(contract["bucket_key"], contract["candidate_status"], contract["bundle_count"]) for contract in narrowing["bucket_contracts"]],
            [("default_order", "dominant", 2), ("after_reset_order", "stable", 3), ("query_two", "dominant", 2)],
        )
        self.assertEqual(
            [(candidate["bucket_key"], candidate["status"], candidate["bundle_count"]) for candidate in narrowing["bucket_candidates"]],
            [("default_order", "dominant", 2), ("after_reset_order", "stable", 3), ("query_two", "dominant", 2)],
        )
        self.assertIn("compatibility-target narrowing:", rendered)
        self.assertIn("- status: dominant_family_candidate_ready", rendered)
        self.assertIn("- ready buckets: default order, after-reset order, query-#2", rendered)
        self.assertIn("- bucket coverage: 3/3 open buckets", rendered)
        self.assertIn("- freeze-ready: yes", rendered)
        self.assertIn("- contract status: ready_to_freeze", rendered)
        self.assertIn("- contract key: default_order=best run-1 (none) :: epsilon.md, beta.md, zeta.md", rendered)
        self.assertIn("- proposed target contract:", rendered)
        self.assertIn("  - default order =>", rendered)
        self.assertIn("  - after-reset order =>", rendered)
        self.assertIn("  - query-#2 =>", rendered)
        self.assertIn("- default order: dominant ->", rendered)
        self.assertIn("- after-reset order: stable ->", rendered)
        self.assertIn("- query-#2: dominant ->", rendered)
        self.assertIn("compatibility-target continuity:", rendered)
        self.assertIn("- status: no_prior_contract", rendered)

    def test_summarize_branch_selector_compatibility_target_narrowing_tracks_partial_contract_coverage(self) -> None:
        narrowing = MODULE.summarize_branch_selector_compatibility_target_narrowing(
            seam_buckets=[
                {"bucket_key": "default_order", "label": "default order", "is_open": True},
                {"bucket_key": "query_two", "label": "query-#2", "is_open": True},
                {"bucket_key": "later_query_drift", "label": "later-query drift", "is_open": True},
            ],
            surface_summaries=[
                {
                    "surface_key": "default_order",
                    "label": "default order",
                    "state_count": 2,
                    "dominant_state_label": "epsilon.md, beta.md, zeta.md",
                    "dominant_state_label_preview": "epsilon.md, beta.md, zeta.md",
                    "dominant_state_bundle_count": 3,
                    "top_state_bundle_count": 3,
                    "top_state_tie_count": 1,
                }
            ],
            query_two_alignment={
                "states": [
                    {"state_label": "aligned importance branch", "bundle_labels": ["split-a", "split-b"]},
                    {"state_label": "aligned significance branch", "bundle_labels": ["split-c"]},
                ]
            },
            query_two_later_query_fanout={},
            family_decision_memo={"classification": "mixed-case"},
            runtime_retarget_gate={"allow_runtime_retarget": False},
        )

        self.assertEqual(narrowing["status"], "dominant_family_candidate_partial")
        self.assertEqual(narrowing["candidate_bucket_labels"], ["default order", "query-#2"])
        self.assertEqual(narrowing["unresolved_bucket_labels"], ["later-query drift"])
        self.assertEqual(narrowing["open_bucket_count"], 3)
        self.assertEqual(narrowing["ready_bucket_count"], 2)
        self.assertFalse(narrowing["freeze_ready"])
        self.assertEqual(narrowing["contract_status"], "partial_contract")
        self.assertEqual(
            narrowing["contract_key"],
            "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
        )
        self.assertEqual(
            [(contract["bucket_key"], contract["candidate_status"], contract["bundle_count"]) for contract in narrowing["bucket_contracts"]],
            [("default_order", "dominant", 3), ("query_two", "dominant", 2)],
        )
        self.assertEqual(
            narrowing["contract_state_map"],
            {
                "default_order": {
                    "bucket_key": "default_order",
                    "bucket_label": "default order",
                    "state_label": "epsilon.md, beta.md, zeta.md",
                    "candidate_status": "dominant",
                    "bundle_count": 3,
                    "context_bucket_key": "<none>",
                    "context_bucket_label": "<none>",
                    "context_state_label": "<none>",
                },
                "query_two": {
                    "bucket_key": "query_two",
                    "bucket_label": "query-#2",
                    "state_label": "aligned importance branch",
                    "candidate_status": "dominant",
                    "bundle_count": 2,
                    "context_bucket_key": "<none>",
                    "context_bucket_label": "<none>",
                    "context_state_label": "<none>",
                },
            },
        )

    def test_summarize_branch_selector_compatibility_target_narrowing_can_carry_later_query_bucket(self) -> None:
        narrowing = MODULE.summarize_branch_selector_compatibility_target_narrowing(
            seam_buckets=[
                {"bucket_key": "default_order", "label": "default order", "is_open": True},
                {"bucket_key": "query_two", "label": "query-#2", "is_open": True},
                {"bucket_key": "later_query_drift", "label": "later-query drift", "is_open": True},
            ],
            surface_summaries=[
                {
                    "surface_key": "default_order",
                    "label": "default order",
                    "state_count": 2,
                    "dominant_state_label": "epsilon.md, beta.md, zeta.md",
                    "dominant_state_label_preview": "epsilon.md, beta.md, zeta.md",
                    "dominant_state_bundle_count": 3,
                    "top_state_bundle_count": 3,
                    "top_state_tie_count": 1,
                }
            ],
            query_two_alignment={
                "states": [
                    {
                        "state_id": "aligned:importance",
                        "state_label": "aligned importance branch",
                        "bundle_labels": ["split-a", "split-b", "split-c"],
                    },
                    {
                        "state_id": "aligned:significance",
                        "state_label": "aligned significance branch",
                        "bundle_labels": ["split-d"],
                    },
                ]
            },
            query_two_later_query_fanout={
                "states": [
                    {
                        "query_two_state_id": "aligned:importance",
                        "later_query_states": [
                            {
                                "state_id": "later:importance",
                                "state_label": "query-count: 3 | request-tail: expand: importance | revealed-tail: expand: importance | typed-plan-tail: expand: importance",
                                "bundle_labels": ["split-a", "split-b"],
                            },
                            {
                                "state_id": "later:significance",
                                "state_label": "query-count: 3 | request-tail: expand: significance | revealed-tail: expand: significance | typed-plan-tail: expand: significance",
                                "bundle_labels": ["split-c"],
                            },
                        ],
                    },
                    {
                        "query_two_state_id": "aligned:significance",
                        "later_query_states": [
                            {
                                "state_id": "later:significance",
                                "state_label": "query-count: 3 | request-tail: expand: significance | revealed-tail: expand: significance | typed-plan-tail: expand: significance",
                                "bundle_labels": ["split-d"],
                            }
                        ],
                    },
                ]
            },
            family_decision_memo={"classification": "mixed-case"},
            runtime_retarget_gate={"allow_runtime_retarget": False},
        )

        self.assertEqual(narrowing["status"], "dominant_family_candidate_ready")
        self.assertEqual(
            narrowing["candidate_bucket_labels"],
            ["default order", "query-#2", "later-query drift"],
        )
        self.assertEqual(narrowing["unresolved_bucket_labels"], [])
        self.assertEqual(narrowing["open_bucket_count"], 3)
        self.assertEqual(narrowing["ready_bucket_count"], 3)
        self.assertTrue(narrowing["freeze_ready"])
        self.assertEqual(narrowing["contract_status"], "ready_to_freeze")
        self.assertIn(
            "later_query_drift[query_two=aligned importance branch]=query-count: 3 | request-tail: expand: importance",
            narrowing["contract_key"],
        )
        self.assertEqual(
            [(contract["bucket_key"], contract["candidate_status"], contract["bundle_count"]) for contract in narrowing["bucket_contracts"]],
            [("default_order", "dominant", 3), ("query_two", "dominant", 3), ("later_query_drift", "dominant", 2)],
        )
        self.assertEqual(
            narrowing["bucket_contracts"][2]["context_state_label"],
            "aligned importance branch",
        )
        self.assertEqual(
            narrowing["contract_state_map"]["later_query_drift"],
            {
                "bucket_key": "later_query_drift",
                "bucket_label": "later-query drift",
                "state_label": "query-count: 3 | request-tail: expand: importance | revealed-tail: expand: importance | typed-plan-tail: expand: importance",
                "candidate_status": "dominant",
                "bundle_count": 2,
                "context_bucket_key": "query_two",
                "context_bucket_label": "query-#2",
                "context_state_label": "aligned importance branch",
            },
        )

    def test_later_query_narrowing_candidate_waits_for_query_two_resolution(self) -> None:
        candidate = MODULE.summarize_branch_selector_compatibility_target_narrowing_candidate_from_later_query_fanout(
            {
                "states": [
                    {
                        "state_id": "aligned:importance",
                        "state_label": "aligned importance branch",
                        "bundle_labels": ["split-a", "split-b"],
                    },
                    {
                        "state_id": "aligned:significance",
                        "state_label": "aligned significance branch",
                        "bundle_labels": ["split-c", "split-d"],
                    },
                ]
            },
            {
                "states": [
                    {
                        "query_two_state_id": "aligned:importance",
                        "later_query_states": [
                            {
                                "state_id": "later:importance",
                                "state_label": "query-count: 3 | request-tail: expand: importance",
                                "bundle_labels": ["split-a", "split-b"],
                            }
                        ],
                    }
                ]
            },
        )

        self.assertEqual(candidate["bucket_label"], "later-query drift")
        self.assertEqual(candidate["status"], "needs_query_two_resolution")
        self.assertIsNone(candidate["state_label"])
        self.assertIn("needs one stable/dominant query-#2 branch first", candidate["summary"])

    def test_later_query_narrowing_candidate_keeps_selected_query_two_branch_context(self) -> None:
        candidate = MODULE.summarize_branch_selector_compatibility_target_narrowing_candidate_from_later_query_fanout(
            {
                "states": [
                    {
                        "state_id": "aligned:importance",
                        "state_label": "aligned importance branch",
                        "bundle_labels": ["split-a", "split-b"],
                    }
                ]
            },
            {
                "states": [
                    {
                        "query_two_state_id": "aligned:importance",
                        "later_query_states": [
                            {
                                "state_id": "later:importance",
                                "state_label": "query-count: 3 | request-tail: expand: importance",
                                "bundle_labels": ["split-a", "split-b"],
                            }
                        ],
                    }
                ]
            },
        )

        self.assertEqual(candidate["status"], "stable")
        self.assertEqual(candidate["context_bucket_key"], "query_two")
        self.assertEqual(candidate["context_bucket_label"], "query-#2")
        self.assertEqual(candidate["context_state_label"], "aligned importance branch")

    def test_summarize_branch_selector_compatibility_target_contract_continuity_reports_exact_carry_forward(self) -> None:
        continuity = MODULE.summarize_branch_selector_compatibility_target_contract_continuity(
            {
                "contract_status": "partial_contract",
                "contract_key": "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
                "bucket_contracts": [
                    {
                        "bucket_key": "default_order",
                        "state_label": "epsilon.md, beta.md, zeta.md",
                        "candidate_status": "dominant",
                        "bundle_count": 3,
                    },
                    {
                        "bucket_key": "query_two",
                        "state_label": "aligned importance branch",
                        "candidate_status": "dominant",
                        "bundle_count": 2,
                    },
                ],
            },
            {
                "compatibility_target_narrowing": {
                    "contract_status": "partial_contract",
                    "contract_key": "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
                    "bucket_contracts": [
                        {
                            "bucket_key": "default_order",
                            "state_label": "epsilon.md, beta.md, zeta.md",
                            "candidate_status": "dominant",
                            "bundle_count": 3,
                        },
                        {
                            "bucket_key": "query_two",
                            "state_label": "aligned importance branch",
                            "candidate_status": "dominant",
                            "bundle_count": 2,
                        },
                    ],
                }
            },
        )

        self.assertEqual(continuity["status"], "carried_forward_exactly")
        self.assertEqual(continuity["status_reason"], "exact_state_map_match")
        self.assertTrue(continuity["exact_match"])
        self.assertEqual(continuity["current_state_map_source"], "bucket_contracts")
        self.assertEqual(continuity["previous_state_map_source"], "bucket_contracts")
        self.assertEqual(continuity["changed_bucket_keys"], [])
        self.assertEqual(continuity["added_bucket_keys"], [])
        self.assertEqual(continuity["removed_bucket_keys"], [])

    def test_summarize_branch_selector_compatibility_target_contract_continuity_prefers_explicit_state_maps(self) -> None:
        continuity = MODULE.summarize_branch_selector_compatibility_target_contract_continuity(
            {
                "contract_status": "ready_to_freeze",
                "contract_key": "default_order=epsilon.md, beta.md, zeta.md",
                "contract_state_map": {
                    "default_order": {
                        "bucket_label": "default order",
                        "state_label": "epsilon.md, beta.md, zeta.md",
                        "candidate_status": "dominant",
                        "bundle_count": 3,
                    }
                },
                "bucket_contracts": [
                    {
                        "bucket_key": "default_order",
                        "state_label": "stale bucket-contract fallback",
                        "candidate_status": "stable",
                        "bundle_count": 1,
                    }
                ],
            },
            {
                "compatibility_target_narrowing": {
                    "contract_status": "ready_to_freeze",
                    "contract_key": "default_order=epsilon.md, beta.md, zeta.md",
                    "contract_state_map": {
                        "default_order": {
                            "bucket_label": "default order",
                            "state_label": "epsilon.md, beta.md, zeta.md",
                            "candidate_status": "dominant",
                            "bundle_count": 3,
                        }
                    },
                }
            },
        )

        self.assertEqual(continuity["status"], "carried_forward_exactly")
        self.assertEqual(continuity["status_reason"], "exact_state_map_match")
        self.assertEqual(continuity["current_state_map_source"], "contract_state_map")
        self.assertEqual(continuity["previous_state_map_source"], "contract_state_map")
        self.assertEqual(
            continuity["current_state_map"]["default_order"]["state_label"],
            "epsilon.md, beta.md, zeta.md",
        )

    def test_summarize_branch_selector_compatibility_target_contract_continuity_treats_missing_context_metadata_as_no_prior_contract(self) -> None:
        continuity = MODULE.summarize_branch_selector_compatibility_target_contract_continuity(
            {
                "contract_status": "ready_to_freeze",
                "contract_key": "later_query_drift[query_two=aligned importance branch]=query-count: 3 | request-tail: expand: importance",
                "bucket_contracts": [
                    {
                        "bucket_key": "later_query_drift",
                        "state_label": "query-count: 3 | request-tail: expand: importance",
                        "candidate_status": "dominant",
                        "bundle_count": 2,
                        "context_bucket_key": "query_two",
                        "context_bucket_label": "query-#2",
                        "context_state_label": "aligned importance branch",
                    }
                ],
            },
            {
                "compatibility_target_narrowing": {
                    "contract_status": "ready_to_freeze",
                    "contract_key": "later_query_drift=query-count: 3 | request-tail: expand: importance",
                    "bucket_contracts": [
                        {
                            "bucket_key": "later_query_drift",
                            "state_label": "query-count: 3 | request-tail: expand: importance",
                            "candidate_status": "dominant",
                            "bundle_count": 2,
                        }
                    ],
                }
            },
        )

        self.assertEqual(continuity["status"], "no_prior_contract")
        self.assertEqual(continuity["status_reason"], "missing_context_metadata")
        self.assertFalse(continuity["exact_match"])
        self.assertEqual(continuity["context_sensitive_bucket_keys"], ["later_query_drift"])
        self.assertTrue(continuity["current_context_metadata_complete"])
        self.assertFalse(continuity["previous_context_metadata_complete"])
        self.assertEqual(continuity["current_missing_context_metadata_bucket_keys"], [])
        self.assertEqual(continuity["previous_missing_context_metadata_bucket_keys"], ["later_query_drift"])
        self.assertEqual(continuity["missing_context_metadata_bucket_keys"], ["later_query_drift"])
        self.assertIn("missing exact bucket-contract branch context", continuity["summary"])

    def test_summarize_branch_selector_compatibility_target_contract_continuity_treats_context_sensitive_bucket_without_any_context_as_no_prior_contract(self) -> None:
        continuity = MODULE.summarize_branch_selector_compatibility_target_contract_continuity(
            {
                "contract_status": "ready_to_freeze",
                "contract_key": "later_query_drift=query-count: 3 | request-tail: expand: importance",
                "bucket_contracts": [
                    {
                        "bucket_key": "later_query_drift",
                        "state_label": "query-count: 3 | request-tail: expand: importance",
                        "candidate_status": "dominant",
                        "bundle_count": 2,
                    }
                ],
            },
            {
                "compatibility_target_narrowing": {
                    "contract_status": "ready_to_freeze",
                    "contract_key": "later_query_drift=query-count: 3 | request-tail: expand: importance",
                    "bucket_contracts": [
                        {
                            "bucket_key": "later_query_drift",
                            "state_label": "query-count: 3 | request-tail: expand: importance",
                            "candidate_status": "dominant",
                            "bundle_count": 2,
                        }
                    ],
                }
            },
        )

        self.assertEqual(continuity["status"], "no_prior_contract")
        self.assertEqual(continuity["status_reason"], "missing_context_metadata")
        self.assertEqual(continuity["context_sensitive_bucket_keys"], ["later_query_drift"])
        self.assertFalse(continuity["current_context_metadata_complete"])
        self.assertFalse(continuity["previous_context_metadata_complete"])
        self.assertEqual(continuity["current_missing_context_metadata_bucket_keys"], ["later_query_drift"])
        self.assertEqual(continuity["previous_missing_context_metadata_bucket_keys"], ["later_query_drift"])

    def test_summarize_branch_selector_compatibility_target_freeze_gate_blocks_freeze_ready_without_exact_continuity(self) -> None:
        freeze_gate = MODULE.summarize_branch_selector_compatibility_target_freeze_gate(
            {
                "freeze_ready": True,
                "contract_status": "ready_to_freeze",
                "contract_key": "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
            },
            {
                "status": "no_prior_contract",
                "status_reason": "missing_prior_narrowing",
                "exact_match": False,
                "next_action": "recheck exact narrowed-contract continuity before freezing this target",
            },
        )

        self.assertEqual(freeze_gate["status"], "blocked_on_continuity")
        self.assertFalse(freeze_gate["allow_freeze"])
        self.assertTrue(freeze_gate["review_as_fresh_contract"])
        self.assertEqual(freeze_gate["contract_status"], "ready_to_freeze")
        self.assertEqual(freeze_gate["continuity_status"], "no_prior_contract")
        self.assertEqual(freeze_gate["continuity_reason"], "missing_prior_narrowing")
        self.assertIn("freeze-ready is not enough by itself", freeze_gate["summary"])

    def test_summarize_branch_selector_compatibility_target_freeze_gate_carries_context_metadata_review_inputs(self) -> None:
        freeze_gate = MODULE.summarize_branch_selector_compatibility_target_freeze_gate(
            {
                "freeze_ready": True,
                "contract_status": "ready_to_freeze",
                "contract_key": "later_query_drift=query-count: 3 | request-tail: expand: importance",
            },
            {
                "status": "no_prior_contract",
                "status_reason": "missing_context_metadata",
                "exact_match": False,
                "context_sensitive_bucket_keys": ["later_query_drift"],
                "previous_context_metadata_complete": False,
                "current_context_metadata_complete": True,
                "previous_missing_context_metadata_bucket_keys": ["later_query_drift"],
                "current_missing_context_metadata_bucket_keys": [],
                "missing_context_metadata_bucket_keys": ["later_query_drift"],
            },
        )

        self.assertEqual(freeze_gate["context_sensitive_bucket_keys"], ["later_query_drift"])
        self.assertFalse(freeze_gate["previous_context_metadata_complete"])
        self.assertTrue(freeze_gate["current_context_metadata_complete"])
        self.assertEqual(
            freeze_gate["previous_missing_context_metadata_bucket_keys"],
            ["later_query_drift"],
        )
        self.assertEqual(freeze_gate["current_missing_context_metadata_bucket_keys"], [])
        self.assertEqual(freeze_gate["missing_context_metadata_bucket_keys"], ["later_query_drift"])

    def test_summarize_branch_selector_compatibility_target_freeze_gate_allows_exact_carry_forward(self) -> None:
        freeze_gate = MODULE.summarize_branch_selector_compatibility_target_freeze_gate(
            {
                "freeze_ready": True,
                "contract_status": "ready_to_freeze",
                "contract_key": "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
            },
            {
                "status": "carried_forward_exactly",
                "exact_match": True,
                "previous_contract_key": "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
            },
        )

        self.assertEqual(freeze_gate["status"], "ready_to_freeze")
        self.assertTrue(freeze_gate["allow_freeze"])
        self.assertFalse(freeze_gate["review_as_fresh_contract"])
        self.assertEqual(freeze_gate["continuity_status"], "carried_forward_exactly")
        self.assertEqual(freeze_gate["continuity_reason"], "<none>")
        self.assertEqual(freeze_gate["contract_change_signal"], "<none>")
        self.assertEqual(
            freeze_gate["previous_contract_key"],
            "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
        )
        self.assertEqual(
            freeze_gate["current_contract_key"],
            "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
        )

    def test_summarize_branch_selector_freeze_vs_runtime_decision_separates_freeze_from_runtime_retarget(self) -> None:
        decision = MODULE.summarize_branch_selector_freeze_vs_runtime_decision(
            {
                "status": "blocked_by_branch_fanout",
                "allow_runtime_retarget": False,
            },
            {
                "freeze_ready": True,
                "contract_status": "ready_to_freeze",
            },
            {
                "status": "ready_to_freeze",
                "allow_freeze": True,
                "review_as_fresh_contract": False,
            },
        )

        self.assertEqual(decision["status"], "freeze_narrower_target_runtime_blocked")
        self.assertFalse(decision["allow_runtime_retarget"])
        self.assertTrue(decision["allow_freeze"])
        self.assertEqual(decision["runtime_retarget_status"], "blocked_by_branch_fanout")
        self.assertEqual(decision["freeze_gate_status"], "ready_to_freeze")
        self.assertEqual(decision["contract_status"], "ready_to_freeze")
        self.assertIn("can be frozen if needed", decision["summary"])
        self.assertIn("still blocks any smart-query runtime retarget", decision["summary"])

    def test_summarize_branch_selector_freeze_vs_runtime_decision_carries_runtime_and_freeze_review_inputs(self) -> None:
        decision = MODULE.summarize_branch_selector_freeze_vs_runtime_decision(
            {
                "status": "blocked_by_branch_fanout",
                "allow_runtime_retarget": False,
                "family_classification": "mixed-case",
                "required_condition": "one mismatch must survive the checked qmd default/replay/reset family without sibling branch flips before smart-query behavior is retargeted",
                "blocking_bucket_keys": ["default_order", "query_two"],
                "blocking_bucket_labels": ["default order", "query-#2"],
                "blocking_bucket_details": [
                    {
                        "bucket_key": "default_order",
                        "label": "default order",
                        "evidence": [
                            "3 same-path default-order states across split bundles",
                            "shared default-order state still fans out across conflicting query-#2 branches",
                        ],
                    },
                    {
                        "bucket_key": "query_two",
                        "label": "query-#2",
                        "evidence": [
                            "2 internally aligned query-#2 states still fan out across split bundles",
                        ],
                    },
                ],
            },
            {
                "freeze_ready": True,
                "contract_status": "ready_to_freeze",
                "open_bucket_count": 5,
                "ready_bucket_count": 1,
                "candidate_bucket_labels": ["default order"],
                "unresolved_bucket_labels": ["after-reset order", "query-#2", "later-query drift"],
                "bucket_candidates": [
                    {
                        "bucket_key": "default_order",
                        "bucket_label": "default order",
                        "status": "dominant",
                        "state_label_preview": "epsilon.md, beta.md, zeta.md",
                        "bundle_count": 3,
                        "summary": "default order already has one dominant representative state",
                        "next_action": "carry default order forward on its dominant representative state epsilon.md, beta.md, zeta.md",
                    },
                    {
                        "bucket_key": "query_two",
                        "bucket_label": "query-#2",
                        "status": "dominant",
                        "state_label_preview": "aligned importance branch",
                        "bundle_count": 2,
                        "summary": "query-#2 already has one dominant aligned branch",
                        "next_action": "carry query-#2 forward on its dominant aligned branch aligned importance branch",
                    },
                ],
            },
            {
                "status": "blocked_on_contract_change",
                "allow_freeze": False,
                "previous_contract_key": "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
                "current_contract_key": "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
                "continuity_status": "contract_changed",
                "continuity_reason": "bucket_contract_drift",
                "previous_state_map_available": True,
                "current_state_map_available": True,
                "previous_state_map_source": "contract_state_map",
                "current_state_map_source": "contract_state_map",
                "contract_change_signal": "metadata_only",
                "review_as_fresh_contract": True,
                "changed_bucket_keys": ["after_reset_order"],
                "metadata_only_changed_bucket_keys": ["after_reset_order"],
                "representative_state_changed_bucket_keys": [],
                "changed_field_counts": {"bundle_count": 1},
                "changed_field_profile": "bundle_count_only",
                "change_review_summary": "field-profile=bundle_count_only | field-counts=bundle count=1 | transitions=after-reset order (bundle count: 93 -> 94)",
                "changed_bucket_transition_summaries": [
                    "after-reset order (bundle count: 93 -> 94)"
                ],
                "exact_changed_bucket_lines": [
                    "after_reset_order=after-reset order (bundle count: 93 -> 94)"
                ],
                "focus_changed_bucket_transition_lines": [
                    "after_reset_order=after-reset order (bundle count: 93 -> 94)"
                ],
                "change_classification_source": "details",
                "change_classification_detail_complete": True,
                "focus_change_review_summary": "field-profile=bundle_count_only | field-counts=bundle count=1 | exact-lines=after_reset_order=after-reset order (bundle count: 93 -> 94)",
            },
        )

        self.assertEqual(decision["status"], "freeze_candidate_runtime_blocked")
        self.assertEqual(
            decision["previous_contract_key"],
            "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
        )
        self.assertEqual(
            decision["current_contract_key"],
            "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
        )
        self.assertEqual(decision["continuity_status"], "contract_changed")
        self.assertEqual(decision["continuity_reason"], "bucket_contract_drift")
        self.assertTrue(decision["previous_state_map_available"])
        self.assertTrue(decision["current_state_map_available"])
        self.assertEqual(decision["previous_state_map_source"], "contract_state_map")
        self.assertEqual(decision["current_state_map_source"], "contract_state_map")
        self.assertEqual(decision["contract_change_signal"], "metadata_only")
        self.assertEqual(decision["family_classification"], "mixed-case")
        self.assertEqual(
            decision["required_condition"],
            "one mismatch must survive the checked qmd default/replay/reset family without sibling branch flips before smart-query behavior is retargeted",
        )
        self.assertEqual(decision["blocking_bucket_keys"], ["default_order", "query_two"])
        self.assertEqual(decision["blocking_bucket_labels"], ["default order", "query-#2"])
        self.assertEqual(
            decision["blocking_bucket_review_lines"],
            [
                "default_order=default order (3 same-path default-order states across split bundles; shared default-order state still fans out across conflicting query-#2 branches)",
                "query_two=query-#2 (2 internally aligned query-#2 states still fan out across split bundles)",
            ],
        )
        self.assertEqual(decision["open_bucket_count"], 5)
        self.assertEqual(decision["ready_bucket_count"], 1)
        self.assertEqual(decision["candidate_bucket_labels"], ["default order"])
        self.assertEqual(
            decision["unresolved_bucket_labels"],
            ["after-reset order", "query-#2", "later-query drift"],
        )
        self.assertEqual(
            [(candidate["bucket_key"], candidate["status"]) for candidate in decision["bucket_candidates"]],
            [("default_order", "dominant"), ("query_two", "dominant")],
        )
        self.assertEqual(decision["changed_bucket_keys"], ["after_reset_order"])
        self.assertEqual(decision["changed_bucket_count"], 1)
        self.assertEqual(decision["changed_runtime_overlap_status"], "disjoint")
        self.assertIn(
            "fully separate from the seam buckets still blocking runtime retarget",
            decision["changed_runtime_overlap_summary"],
        )
        self.assertEqual(decision["runtime_blocking_changed_bucket_keys"], [])
        self.assertEqual(decision["runtime_blocking_changed_bucket_labels"], [])
        self.assertEqual(decision["runtime_blocking_changed_bucket_review_lines"], [])
        self.assertEqual(decision["runtime_blocking_changed_bucket_count"], 0)
        self.assertEqual(decision["freeze_only_changed_bucket_keys"], ["after_reset_order"])
        self.assertEqual(decision["freeze_only_changed_bucket_labels"], ["after-reset order"])
        self.assertEqual(decision["freeze_only_changed_bucket_count"], 1)
        self.assertEqual(
            decision["runtime_only_blocking_bucket_keys"], ["default_order", "query_two"]
        )
        self.assertEqual(
            decision["runtime_only_blocking_bucket_labels"], ["default order", "query-#2"]
        )
        self.assertEqual(
            decision["runtime_only_blocking_bucket_review_lines"],
            [
                "default_order=default order (3 same-path default-order states across split bundles; shared default-order state still fans out across conflicting query-#2 branches)",
                "query_two=query-#2 (2 internally aligned query-#2 states still fan out across split bundles)",
            ],
        )
        self.assertEqual(decision["runtime_only_blocking_bucket_count"], 2)
        self.assertEqual(
            decision["runtime_only_blocking_narrowing_status"],
            "all_runtime_only_blockers_ready",
        )
        self.assertIn(
            "already has a stable or dominant narrowed-target representative",
            decision["runtime_only_blocking_narrowing_summary"],
        )
        self.assertEqual(
            decision["runtime_only_blocking_ready_bucket_keys"],
            ["default_order", "query_two"],
        )
        self.assertEqual(
            decision["runtime_only_blocking_ready_bucket_labels"],
            ["default order", "query-#2"],
        )
        self.assertEqual(
            decision["runtime_only_blocking_ready_bucket_review_lines"],
            [
                "default_order=default order -> epsilon.md, beta.md, zeta.md [dominant; 3 bundles] (default order already has one dominant representative state)",
                "query_two=query-#2 -> aligned importance branch [dominant; 2 bundles] (query-#2 already has one dominant aligned branch)",
            ],
        )
        self.assertEqual(
            decision["runtime_only_blocking_ready_bucket_next_actions"],
            [
                "default_order=default order: carry default order forward on its dominant representative state epsilon.md, beta.md, zeta.md",
                "query_two=query-#2: carry query-#2 forward on its dominant aligned branch aligned importance branch",
            ],
        )
        self.assertEqual(decision["runtime_only_blocking_ready_bucket_count"], 2)
        self.assertEqual(decision["runtime_only_blocking_unresolved_bucket_keys"], [])
        self.assertEqual(decision["runtime_only_blocking_unresolved_bucket_labels"], [])
        self.assertEqual(decision["runtime_only_blocking_unresolved_bucket_review_lines"], [])
        self.assertEqual(decision["runtime_only_blocking_unresolved_bucket_next_actions"], [])
        self.assertEqual(decision["runtime_only_blocking_unresolved_bucket_count"], 0)
        self.assertEqual(
            decision["runtime_only_blocking_next_action"],
            "runtime-only blockers already have narrowed-target representatives, so focus next review on carried drift or the surviving family mismatch instead",
        )
        self.assertEqual(decision["metadata_only_changed_bucket_keys"], ["after_reset_order"])
        self.assertEqual(decision["representative_state_changed_bucket_keys"], [])
        self.assertEqual(decision["changed_field_counts"], {"bundle_count": 1})
        self.assertEqual(decision["changed_field_profile"], "bundle_count_only")
        self.assertEqual(
            decision["change_review_summary"],
            "field-profile=bundle_count_only | field-counts=bundle count=1 | transitions=after-reset order (bundle count: 93 -> 94)",
        )
        self.assertEqual(
            decision["changed_bucket_transition_summaries"],
            ["after-reset order (bundle count: 93 -> 94)"],
        )
        self.assertEqual(
            decision["exact_changed_bucket_lines"],
            ["after_reset_order=after-reset order (bundle count: 93 -> 94)"],
        )
        self.assertEqual(
            decision["focus_changed_bucket_transition_lines"],
            ["after_reset_order=after-reset order (bundle count: 93 -> 94)"],
        )
        self.assertEqual(decision["change_classification_source"], "details")
        self.assertTrue(decision["change_classification_detail_complete"])
        self.assertIn("after_reset_order=after-reset order", decision["focus_change_review_summary"])

    def test_summarize_branch_selector_freeze_vs_runtime_decision_reports_overlap_between_changed_and_runtime_blocking_buckets(self) -> None:
        decision = MODULE.summarize_branch_selector_freeze_vs_runtime_decision(
            {
                "status": "blocked_by_branch_fanout",
                "allow_runtime_retarget": False,
                "blocking_bucket_keys": ["query_two", "default_order"],
                "blocking_bucket_labels": ["query-#2", "default order"],
            },
            {
                "freeze_ready": True,
                "contract_status": "ready_to_freeze",
            },
            {
                "status": "blocked_on_contract_change",
                "allow_freeze": False,
                "continuity_status": "contract_changed",
                "changed_bucket_keys": ["later_query_drift", "default_order", "query_two"],
            },
        )

        self.assertEqual(
            decision["runtime_blocking_changed_bucket_keys"],
            ["default_order", "query_two"],
        )
        self.assertEqual(
            decision["runtime_blocking_changed_bucket_labels"],
            ["default order", "query-#2"],
        )
        self.assertEqual(decision["runtime_blocking_changed_bucket_count"], 2)
        self.assertEqual(decision["freeze_only_changed_bucket_keys"], ["later_query_drift"])
        self.assertEqual(decision["freeze_only_changed_bucket_labels"], ["later-query drift"])
        self.assertEqual(decision["freeze_only_changed_bucket_count"], 1)
        self.assertEqual(decision["runtime_only_blocking_bucket_keys"], [])
        self.assertEqual(decision["runtime_only_blocking_bucket_labels"], [])
        self.assertEqual(decision["runtime_only_blocking_bucket_count"], 0)
        self.assertEqual(decision["changed_runtime_overlap_status"], "partial_overlap")
        self.assertIn(
            "some carried drift buckets still block runtime retarget",
            decision["changed_runtime_overlap_summary"],
        )

    def test_summarize_branch_selector_freeze_vs_runtime_decision_tracks_runtime_only_blocker_narrowing_readiness(self) -> None:
        decision = MODULE.summarize_branch_selector_freeze_vs_runtime_decision(
            {
                "status": "blocked_by_branch_fanout",
                "allow_runtime_retarget": False,
                "blocking_bucket_keys": ["default_order", "query_two", "later_query_drift"],
                "blocking_bucket_labels": ["default order", "query-#2", "later-query drift"],
            },
            {
                "freeze_ready": False,
                "contract_status": "partial_contract",
                "bucket_candidates": [
                    {
                        "bucket_key": "default_order",
                        "bucket_label": "default order",
                        "status": "dominant",
                        "state_label_preview": "epsilon.md, beta.md, zeta.md",
                        "bundle_count": 3,
                        "summary": "default order already has one dominant representative state",
                        "next_action": "carry default order forward on its dominant representative state epsilon.md, beta.md, zeta.md",
                    },
                    {
                        "bucket_key": "query_two",
                        "bucket_label": "query-#2",
                        "status": "dominant",
                        "state_label_preview": "aligned importance branch",
                        "bundle_count": 2,
                        "summary": "query-#2 already has one dominant aligned branch",
                        "next_action": "carry query-#2 forward on its dominant aligned branch aligned importance branch",
                    },
                    {
                        "bucket_key": "later_query_drift",
                        "bucket_label": "later-query drift",
                        "status": "needs_query_two_resolution",
                        "summary": "later-query drift cannot narrow until query-#2 settles",
                        "next_action": "resolve query-#2 first, then narrow later-query drift within the chosen branch",
                    },
                ],
            },
            {
                "status": "blocked_on_contract_change",
                "allow_freeze": False,
                "changed_bucket_keys": ["after_reset_order"],
            },
        )

        self.assertEqual(
            decision["runtime_only_blocking_candidate_coverage_status"],
            "complete",
        )
        self.assertIn(
            "has narrowed-candidate coverage in this report",
            decision["runtime_only_blocking_candidate_coverage_summary"],
        )
        self.assertEqual(
            decision["runtime_only_blocking_narrowing_status"],
            "runtime_only_blockers_mixed_readiness",
        )
        self.assertIn(
            "some runtime-only seam blockers outside the carried drift already have narrowed-target representatives",
            decision["runtime_only_blocking_narrowing_summary"],
        )
        self.assertEqual(
            decision["runtime_only_blocking_ready_bucket_keys"],
            ["default_order", "query_two"],
        )
        self.assertEqual(
            decision["runtime_only_blocking_unresolved_bucket_keys"],
            ["later_query_drift"],
        )
        self.assertEqual(
            decision["runtime_only_blocking_unresolved_bucket_review_lines"],
            [
                "later_query_drift=later-query drift [needs_query_two_resolution] (later-query drift cannot narrow until query-#2 settles)",
            ],
        )
        self.assertEqual(
            decision["runtime_only_blocking_unresolved_bucket_next_actions"],
            [
                "later_query_drift=later-query drift: resolve query-#2 first, then narrow later-query drift within the chosen branch",
            ],
        )
        self.assertEqual(decision["runtime_only_blocking_ready_bucket_count"], 2)
        self.assertEqual(decision["runtime_only_blocking_unresolved_bucket_count"], 1)
        self.assertEqual(
            decision["runtime_only_blocking_next_action"],
            "later_query_drift=later-query drift: resolve query-#2 first, then narrow later-query drift within the chosen branch",
        )

    def test_summarize_branch_selector_freeze_vs_runtime_decision_tracks_missing_runtime_only_candidate_coverage(self) -> None:
        decision = MODULE.summarize_branch_selector_freeze_vs_runtime_decision(
            {
                "status": "blocked_by_branch_fanout",
                "allow_runtime_retarget": False,
                "blocking_bucket_keys": ["replay_order", "query_two"],
                "blocking_bucket_labels": ["qmd replay order", "query-#2"],
            },
            {
                "freeze_ready": False,
                "contract_status": "partial_contract",
                "bucket_candidates": [
                    {
                        "bucket_key": "query_two",
                        "bucket_label": "query-#2",
                        "status": "needs_deeper_review",
                        "state_label_preview": "aligned importance branch",
                        "bundle_count": 2,
                        "summary": "query-#2 still fans out across sibling branches",
                        "next_action": "review the remaining query-#2 branch split before narrowing it",
                    },
                ],
            },
            {
                "status": "blocked_on_contract_change",
                "allow_freeze": False,
                "changed_bucket_keys": ["after_reset_order"],
            },
        )

        self.assertEqual(
            decision["runtime_only_blocking_bucket_keys"], ["replay_order", "query_two"]
        )
        self.assertEqual(decision["runtime_only_blocking_ready_bucket_keys"], [])
        self.assertEqual(decision["runtime_only_blocking_unresolved_bucket_keys"], ["query_two"])
        self.assertEqual(
            decision["runtime_only_blocking_missing_candidate_bucket_keys"],
            ["replay_order"],
        )
        self.assertEqual(
            decision["runtime_only_blocking_missing_candidate_bucket_labels"],
            ["replay order"],
        )
        self.assertEqual(
            decision["runtime_only_blocking_missing_candidate_bucket_review_lines"],
            [
                "replay_order=replay order (missing narrowed-candidate coverage in this report)"
            ],
        )
        self.assertEqual(
            decision["runtime_only_blocking_bucket_coverage_lines"],
            [
                "replay_order=replay order (missing narrowed-candidate coverage in this report)",
                "query_two=query-#2 -> aligned importance branch [needs_deeper_review; 2 bundles] (query-#2 still fans out across sibling branches)",
            ],
        )
        self.assertEqual(
            decision["runtime_only_blocking_missing_candidate_bucket_next_actions"],
            [
                "replay_order=replay order: refresh narrowed-candidate status on the next family report"
            ],
        )
        self.assertEqual(decision["runtime_only_blocking_ready_bucket_count"], 0)
        self.assertEqual(decision["runtime_only_blocking_unresolved_bucket_count"], 1)
        self.assertEqual(decision["runtime_only_blocking_missing_candidate_bucket_count"], 1)
        self.assertEqual(
            decision["runtime_only_blocking_candidate_coverage_status"],
            "incomplete",
        )
        self.assertIn(
            "still lack narrowed-candidate coverage in this report",
            decision["runtime_only_blocking_candidate_coverage_summary"],
        )
        self.assertEqual(
            decision["runtime_only_blocking_narrowing_status"],
            "runtime_only_blockers_incomplete_candidate_coverage",
        )
        self.assertIn(
            "still need more narrowed-target review, while others still lack narrowed-candidate coverage",
            decision["runtime_only_blocking_narrowing_summary"],
        )
        self.assertEqual(
            decision["runtime_only_blocking_next_action"],
            "replay_order=replay order: refresh narrowed-candidate status on the next family report and query_two=query-#2: review the remaining query-#2 branch split before narrowing it",
        )

    def test_summarize_branch_selector_freeze_vs_runtime_decision_reports_ordered_runtime_only_candidate_coverage_lines(self) -> None:
        decision = MODULE.summarize_branch_selector_freeze_vs_runtime_decision(
            {
                "status": "blocked_by_branch_fanout",
                "allow_runtime_retarget": False,
                "blocking_bucket_keys": ["default_order", "replay_order", "query_two"],
                "blocking_bucket_labels": ["default order", "replay order", "query-#2"],
            },
            {
                "freeze_ready": False,
                "contract_status": "partial_contract",
                "bucket_candidates": [
                    {
                        "bucket_key": "default_order",
                        "bucket_label": "default order",
                        "status": "dominant",
                        "state_label_preview": "epsilon.md, beta.md, zeta.md",
                        "bundle_count": 3,
                        "summary": "default order already has one dominant representative state",
                    },
                    {
                        "bucket_key": "query_two",
                        "bucket_label": "query-#2",
                        "status": "needs_deeper_review",
                        "state_label_preview": "aligned importance branch",
                        "bundle_count": 2,
                        "summary": "query-#2 still fans out across sibling branches",
                    },
                ],
            },
            {
                "status": "blocked_on_contract_change",
                "allow_freeze": False,
                "changed_bucket_keys": ["after_reset_order"],
            },
        )

        self.assertEqual(
            decision["runtime_only_blocking_bucket_coverage_lines"],
            [
                "default_order=default order -> epsilon.md, beta.md, zeta.md [dominant; 3 bundles] (default order already has one dominant representative state)",
                "replay_order=replay order (missing narrowed-candidate coverage in this report)",
                "query_two=query-#2 -> aligned importance branch [needs_deeper_review; 2 bundles] (query-#2 still fans out across sibling branches)",
            ],
        )

    def test_summarize_branch_selector_freeze_vs_runtime_decision_carries_context_metadata_review_inputs(self) -> None:
        decision = MODULE.summarize_branch_selector_freeze_vs_runtime_decision(
            {
                "status": "blocked_by_branch_fanout",
                "allow_runtime_retarget": False,
            },
            {
                "freeze_ready": True,
                "contract_status": "ready_to_freeze",
            },
            {
                "status": "blocked_on_continuity",
                "allow_freeze": False,
                "continuity_status": "no_prior_contract",
                "continuity_reason": "missing_context_metadata",
                "context_sensitive_bucket_keys": ["later_query_drift"],
                "previous_context_metadata_complete": False,
                "current_context_metadata_complete": True,
                "previous_missing_context_metadata_bucket_keys": ["later_query_drift"],
                "current_missing_context_metadata_bucket_keys": [],
                "missing_context_metadata_bucket_keys": ["later_query_drift"],
            },
        )

        self.assertEqual(decision["context_sensitive_bucket_keys"], ["later_query_drift"])
        self.assertFalse(decision["previous_context_metadata_complete"])
        self.assertTrue(decision["current_context_metadata_complete"])
        self.assertEqual(
            decision["previous_missing_context_metadata_bucket_keys"],
            ["later_query_drift"],
        )
        self.assertEqual(decision["current_missing_context_metadata_bucket_keys"], [])
        self.assertEqual(decision["missing_context_metadata_bucket_keys"], ["later_query_drift"])

    def test_render_branch_selector_compatibility_target_contract_exact_changed_bucket_lines_preserves_seam_order(self) -> None:
        rendered = MODULE.render_branch_selector_compatibility_target_contract_exact_changed_bucket_lines(
            {
                "later_query_drift": "later-query drift (bundle count: 1 -> 2)",
                "query_two": "query-#2 (bundle count: 72 -> 73)",
                "default_order": "default order (bundle count: 97 -> 98)",
                "after_reset_order": "after-reset order (state label: missing -> stable reset)",
            }
        )

        self.assertEqual(
            rendered,
            [
                "default_order=default order (bundle count: 97 -> 98)",
                "after_reset_order=after-reset order (state label: missing -> stable reset)",
                "query_two=query-#2 (bundle count: 72 -> 73)",
                "later_query_drift=later-query drift (bundle count: 1 -> 2)",
            ],
        )
        self.assertEqual(
            MODULE.render_branch_selector_compatibility_target_contract_exact_changed_bucket_lines(
                {
                    "later_query_drift": "later-query drift (bundle count: 1 -> 2)",
                    "query_two": "query-#2 (bundle count: 72 -> 73)",
                    "default_order": "default order (bundle count: 97 -> 98)",
                },
                bucket_keys=("default_order", "query_two"),
            ),
            [
                "default_order=default order (bundle count: 97 -> 98)",
                "query_two=query-#2 (bundle count: 72 -> 73)",
            ],
        )

    def test_render_branch_selector_compatibility_target_contract_focus_change_review_summary_keeps_out_of_focus_exact_lines(self) -> None:
        rendered = MODULE.render_branch_selector_compatibility_target_contract_focus_change_review_summary(
            changed_field_profile="bundle_count_only",
            changed_field_counts={"bundle_count": 4},
            focus_changed_bucket_transition_lines=[
                "default_order=default order (bundle count: 97 -> 98)",
                "query_two=query-#2 (bundle count: 72 -> 73)",
            ],
            exact_changed_bucket_lines=[
                "default_order=default order (bundle count: 97 -> 98)",
                "after_reset_order=after-reset order (bundle count: 11 -> 12)",
                "query_two=query-#2 (bundle count: 72 -> 73)",
                "later_query_drift=later-query drift (bundle count: 1 -> 2)",
            ],
        )

        self.assertEqual(
            rendered,
            "field-profile=bundle_count_only | field-counts=bundle count=4 | focus-lines=default_order=default order (bundle count: 97 -> 98) and query_two=query-#2 (bundle count: 72 -> 73) | outside-focus-lines=after_reset_order=after-reset order (bundle count: 11 -> 12) and later_query_drift=later-query drift (bundle count: 1 -> 2)",
        )

    def test_resolve_branch_selector_compatibility_target_contract_focus_change_review_summary_recomputes_stale_summary(self) -> None:
        resolved = MODULE.resolve_branch_selector_compatibility_target_contract_focus_change_review_summary(
            stored_summary="field-profile=bundle_count_only | field-counts=bundle count=3 | focus-lines=default_order=default order (bundle count: 98 -> 99)",
            changed_field_profile="bundle_count_only",
            changed_field_counts={"bundle_count": 3},
            focus_changed_bucket_transition_lines=[
                "default_order=default order (bundle count: 98 -> 99)",
            ],
            exact_changed_bucket_lines=[
                "default_order=default order (bundle count: 98 -> 99)",
                "replay_order=replay order (bundle count: 75 -> 76)",
                "after_reset_order=after-reset order (bundle count: 92 -> 93)",
            ],
        )

        self.assertEqual(
            resolved,
            "field-profile=bundle_count_only | field-counts=bundle count=3 | focus-lines=default_order=default order (bundle count: 98 -> 99) | outside-focus-lines=replay_order=replay order (bundle count: 75 -> 76) and after_reset_order=after-reset order (bundle count: 92 -> 93)",
        )

    def test_summarize_branch_selector_compatibility_target_freeze_gate_labels_metadata_only_contract_drift(self) -> None:
        freeze_gate = MODULE.summarize_branch_selector_compatibility_target_freeze_gate(
            {
                "freeze_ready": True,
                "contract_status": "ready_to_freeze",
                "contract_key": "later_query_drift[query_two=aligned importance branch]=query-count: 3 | request-tail: expand: importance",
            },
            {
                "status": "contract_changed",
                "status_reason": "bucket_contract_drift",
                "exact_match": False,
                "contract_change_signal": "metadata_only",
                "changed_bucket_keys": ["later_query_drift"],
                "changed_bucket_details": [
                    {
                        "bucket_key": "later_query_drift",
                        "bucket_label": "later-query drift",
                        "previous_state_label": "query-count: 3 | request-tail: expand: importance",
                        "current_state_label": "query-count: 3 | request-tail: expand: importance",
                        "previous_context_bucket_label": "query-#2",
                        "current_context_bucket_label": "query-#2",
                        "previous_context_state_label": "aligned importance branch",
                        "current_context_state_label": "aligned importance branch",
                        "previous_candidate_status": "dominant",
                        "current_candidate_status": "dominant",
                        "previous_bundle_count": 1,
                        "current_bundle_count": 2,
                        "changed_fields": ["bundle_count"],
                        "changed_field_labels": "bundle count",
                        "changed_field_transitions": ["bundle count: 1 -> 2"],
                        "metadata_only": True,
                    }
                ],
                "metadata_only_changed_bucket_keys": ["later_query_drift"],
                "representative_state_changed_bucket_keys": [],
                "changed_bucket_count": 1,
                "metadata_only_changed_bucket_count": 1,
                "representative_state_changed_bucket_count": 0,
                "changed_field_counts": {"bundle_count": 1},
                "next_action": "review the changed bucket contract directly",
            },
        )

        self.assertEqual(freeze_gate["status"], "blocked_on_contract_change")
        self.assertFalse(freeze_gate["allow_freeze"])
        self.assertTrue(freeze_gate["review_as_fresh_contract"])
        self.assertEqual(freeze_gate["continuity_status"], "contract_changed")
        self.assertEqual(freeze_gate["continuity_reason"], "bucket_contract_drift")
        self.assertEqual(freeze_gate["contract_change_signal"], "metadata_only")
        self.assertEqual(freeze_gate["change_classification_source"], "details")
        self.assertTrue(freeze_gate["change_classification_detail_complete"])
        self.assertEqual(freeze_gate["changed_field_profile"], "bundle_count_only")
        self.assertEqual(freeze_gate["changed_bucket_keys"], ["later_query_drift"])
        self.assertEqual(
            freeze_gate["changed_bucket_details"],
            [
                {
                    "bucket_key": "later_query_drift",
                    "bucket_label": "later-query drift",
                    "previous_state_label": "query-count: 3 | request-tail: expand: importance",
                    "current_state_label": "query-count: 3 | request-tail: expand: importance",
                    "previous_context_bucket_label": "query-#2",
                    "current_context_bucket_label": "query-#2",
                    "previous_context_state_label": "aligned importance branch",
                    "current_context_state_label": "aligned importance branch",
                    "previous_candidate_status": "dominant",
                    "current_candidate_status": "dominant",
                    "previous_bundle_count": 1,
                    "current_bundle_count": 2,
                    "changed_fields": ["bundle_count"],
                    "changed_field_labels": "bundle count",
                    "changed_field_transitions": ["bundle count: 1 -> 2"],
                    "metadata_only": True,
                }
            ],
        )
        self.assertEqual(freeze_gate["metadata_only_changed_bucket_keys"], ["later_query_drift"])
        self.assertEqual(freeze_gate["representative_state_changed_bucket_keys"], [])
        self.assertEqual(freeze_gate["changed_bucket_count"], 1)
        self.assertEqual(freeze_gate["metadata_only_changed_bucket_count"], 1)
        self.assertEqual(freeze_gate["representative_state_changed_bucket_count"], 0)
        self.assertEqual(freeze_gate["changed_field_counts"], {"bundle_count": 1})
        self.assertEqual(
            freeze_gate["change_review_summary"],
            "field-profile=bundle_count_only | field-counts=bundle count=1 | transitions=later-query drift (bundle count: 1 -> 2)",
        )
        self.assertEqual(
            freeze_gate["changed_bucket_transition_summaries"],
            ["later-query drift (bundle count: 1 -> 2)"],
        )
        self.assertEqual(
            freeze_gate["changed_bucket_transition_summary_map"],
            {"later_query_drift": "later-query drift (bundle count: 1 -> 2)"},
        )
        self.assertEqual(
            freeze_gate["exact_changed_bucket_lines"],
            ["later_query_drift=later-query drift (bundle count: 1 -> 2)"],
        )
        self.assertEqual(freeze_gate["focus_changed_bucket_transition_lines"], [])
        self.assertEqual(
            freeze_gate["focus_change_review_summary"],
            "field-profile=bundle_count_only | field-counts=bundle count=1 | exact-lines=later_query_drift=later-query drift (bundle count: 1 -> 2)",
        )
        self.assertIn("carried bundle counts changed", freeze_gate["summary"])

    def test_summarize_branch_selector_compatibility_target_freeze_gate_recomputes_stale_derived_fields(self) -> None:
        freeze_gate = MODULE.summarize_branch_selector_compatibility_target_freeze_gate(
            {
                "freeze_ready": True,
                "contract_status": "ready_to_freeze",
                "contract_key": "default_order=epsilon.md, beta.md, zeta.md",
            },
            {
                "status": "contract_changed",
                "status_reason": "bucket_contract_drift",
                "exact_match": False,
                "contract_change_signal": "representative_state_changed",
                "changed_bucket_keys": ["default_order"],
                "changed_bucket_count": 1,
                "metadata_only_changed_bucket_keys": [],
                "metadata_only_changed_bucket_count": 0,
                "representative_state_changed_bucket_keys": ["default_order"],
                "representative_state_changed_bucket_count": 1,
                "changed_field_counts": {"bundle_count": 99},
                "changed_field_profile": "bundle_count_only",
                "changed_bucket_transition_summaries": ["stale transition"],
                "changed_bucket_transition_summary_map": {
                    "default_order": "stale default order",
                },
                "exact_changed_bucket_lines": ["default_order=stale default order"],
                "focus_changed_bucket_transition_lines": ["default_order=stale default order"],
                "change_review_summary": "stale change review summary",
                "focus_change_review_summary": "stale focus review summary",
                "changed_bucket_details": [
                    {
                        "bucket_key": "default_order",
                        "bucket_label": "default order",
                        "previous_state_label": "epsilon.md, beta.md, zeta.md",
                        "current_state_label": "epsilon.md, beta.md, zeta.md",
                        "previous_context_bucket_label": "<none>",
                        "current_context_bucket_label": "<none>",
                        "previous_context_state_label": "<none>",
                        "current_context_state_label": "<none>",
                        "previous_candidate_status": "stable",
                        "current_candidate_status": "dominant",
                        "previous_bundle_count": 97,
                        "current_bundle_count": 98,
                        "changed_fields": ["candidate_status", "bundle_count"],
                        "changed_field_labels": "candidate status and bundle count",
                        "changed_field_transitions": [
                            "candidate status: stable -> dominant",
                            "bundle count: 97 -> 98",
                        ],
                        "metadata_only": True,
                    },
                    {
                        "bucket_key": "replay_order",
                        "bucket_label": "replay order",
                        "previous_state_label": "beta.md, epsilon.md, zeta.md",
                        "current_state_label": "beta.md, epsilon.md, zeta.md",
                        "previous_context_bucket_label": "<none>",
                        "current_context_bucket_label": "<none>",
                        "previous_context_state_label": "<none>",
                        "current_context_state_label": "<none>",
                        "previous_candidate_status": "dominant",
                        "current_candidate_status": "dominant",
                        "previous_bundle_count": 75,
                        "current_bundle_count": 76,
                        "changed_fields": ["bundle_count"],
                        "changed_field_labels": "bundle count",
                        "changed_field_transitions": ["bundle count: 75 -> 76"],
                        "metadata_only": True,
                    },
                ],
                "next_action": "review the changed bucket contract directly",
            },
        )

        self.assertEqual(
            freeze_gate["contract_change_signal"],
            "metadata_only",
        )
        self.assertEqual(freeze_gate["change_classification_source"], "details")
        self.assertTrue(freeze_gate["change_classification_detail_complete"])
        self.assertEqual(
            freeze_gate["changed_bucket_keys"],
            ["default_order", "replay_order"],
        )
        self.assertEqual(freeze_gate["changed_bucket_count"], 2)
        self.assertEqual(
            freeze_gate["metadata_only_changed_bucket_keys"],
            ["default_order", "replay_order"],
        )
        self.assertEqual(freeze_gate["metadata_only_changed_bucket_count"], 2)
        self.assertEqual(
            freeze_gate["representative_state_changed_bucket_keys"],
            [],
        )
        self.assertEqual(freeze_gate["representative_state_changed_bucket_count"], 0)
        self.assertEqual(
            freeze_gate["changed_field_counts"],
            {"candidate_status": 1, "bundle_count": 2},
        )
        self.assertEqual(
            freeze_gate["changed_field_profile"],
            "candidate_status_and_bundle_count",
        )
        self.assertEqual(
            freeze_gate["changed_bucket_transition_summaries"],
            [
                "default order (candidate status: stable -> dominant; bundle count: 97 -> 98)",
                "replay order (bundle count: 75 -> 76)",
            ],
        )
        self.assertEqual(
            freeze_gate["exact_changed_bucket_lines"],
            [
                "default_order=default order (candidate status: stable -> dominant; bundle count: 97 -> 98)",
                "replay_order=replay order (bundle count: 75 -> 76)",
            ],
        )
        self.assertEqual(
            freeze_gate["focus_changed_bucket_transition_lines"],
            [
                "default_order=default order (candidate status: stable -> dominant; bundle count: 97 -> 98)",
            ],
        )
        self.assertEqual(
            freeze_gate["change_review_summary"],
            "field-profile=candidate_status_and_bundle_count | field-counts=candidate status=1, bundle count=2 | transitions=default order (candidate status: stable -> dominant; bundle count: 97 -> 98) and replay order (bundle count: 75 -> 76)",
        )
        self.assertEqual(
            freeze_gate["focus_change_review_summary"],
            "field-profile=candidate_status_and_bundle_count | field-counts=candidate status=1, bundle count=2 | focus-lines=default_order=default order (candidate status: stable -> dominant; bundle count: 97 -> 98) | outside-focus-lines=replay_order=replay order (bundle count: 75 -> 76)",
        )

    def test_summarize_branch_selector_compatibility_target_freeze_gate_reports_stored_classification_source_when_details_are_partial(self) -> None:
        freeze_gate = MODULE.summarize_branch_selector_compatibility_target_freeze_gate(
            {
                "freeze_ready": True,
                "contract_status": "ready_to_freeze",
                "contract_key": "later_query_drift[query_two=aligned importance branch]=query-count: 3 | request-tail: expand: importance",
            },
            {
                "status": "contract_changed",
                "status_reason": "bucket_contract_drift",
                "exact_match": False,
                "changed_bucket_keys": ["later_query_drift"],
                "changed_bucket_count": 1,
                "metadata_only_changed_bucket_keys": ["later_query_drift"],
                "metadata_only_changed_bucket_count": 1,
                "representative_state_changed_bucket_keys": [],
                "representative_state_changed_bucket_count": 0,
                "changed_field_counts": {"bundle_count": 1},
                "changed_field_profile": "bundle_count_only",
                "changed_bucket_details": [
                    {
                        "bucket_key": "later_query_drift",
                        "bucket_label": "later-query drift",
                    }
                ],
                "next_action": "review the changed bucket contract directly",
            },
        )

        self.assertEqual(freeze_gate["contract_change_signal"], "metadata_only")
        self.assertEqual(freeze_gate["change_classification_source"], "stored_fields")
        self.assertFalse(freeze_gate["change_classification_detail_complete"])
        self.assertEqual(freeze_gate["changed_bucket_keys"], ["later_query_drift"])
        self.assertEqual(
            freeze_gate["metadata_only_changed_bucket_keys"],
            ["later_query_drift"],
        )
        self.assertEqual(
            freeze_gate["representative_state_changed_bucket_keys"],
            [],
        )

    def test_summarize_branch_selector_compatibility_target_contract_continuity_flags_same_key_with_changed_state_map(self) -> None:
        continuity = MODULE.summarize_branch_selector_compatibility_target_contract_continuity(
            {
                "contract_status": "partial_contract",
                "contract_key": "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
                "bucket_contracts": [
                    {
                        "bucket_key": "default_order",
                        "state_label": "epsilon.md, beta.md, zeta.md",
                        "candidate_status": "dominant",
                        "bundle_count": 3,
                    },
                    {
                        "bucket_key": "query_two",
                        "state_label": "aligned importance branch",
                        "candidate_status": "dominant",
                        "bundle_count": 2,
                    },
                ],
            },
            {
                "compatibility_target_narrowing": {
                    "contract_status": "partial_contract",
                    "contract_key": "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
                    "bucket_contracts": [
                        {
                            "bucket_key": "default_order",
                            "state_label": "epsilon.md, beta.md, zeta.md",
                            "candidate_status": "dominant",
                            "bundle_count": 3,
                        },
                        {
                            "bucket_key": "query_two",
                            "state_label": "aligned significance branch",
                            "candidate_status": "dominant",
                            "bundle_count": 2,
                        },
                    ],
                }
            },
        )

        self.assertEqual(continuity["status"], "contract_changed")
        self.assertEqual(continuity["status_reason"], "bucket_contract_drift")
        self.assertFalse(continuity["exact_match"])
        self.assertEqual(continuity["changed_bucket_keys"], ["query_two"])
        self.assertEqual(
            continuity["changed_bucket_details"],
            [
                {
                    "bucket_key": "query_two",
                    "bucket_label": "query-#2",
                    "previous_state_label": "aligned significance branch",
                    "current_state_label": "aligned importance branch",
                    "previous_context_bucket_label": "<none>",
                    "current_context_bucket_label": "<none>",
                    "previous_context_state_label": "<none>",
                    "current_context_state_label": "<none>",
                    "previous_candidate_status": "dominant",
                    "current_candidate_status": "dominant",
                    "previous_bundle_count": 2,
                    "current_bundle_count": 2,
                    "changed_fields": ["state_label"],
                    "changed_field_labels": "state label",
                    "changed_field_transitions": [
                        "state label: aligned significance branch -> aligned importance branch"
                    ],
                    "metadata_only": False,
                }
            ],
        )

    def test_summarize_branch_selector_compatibility_target_contract_continuity_flags_later_query_branch_context_drift(self) -> None:
        continuity = MODULE.summarize_branch_selector_compatibility_target_contract_continuity(
            {
                "contract_status": "partial_contract",
                "contract_key": "later_query_drift[query_two=aligned importance branch]=query-count: 3 | request-tail: expand: importance",
                "bucket_contracts": [
                    {
                        "bucket_key": "later_query_drift",
                        "state_label": "query-count: 3 | request-tail: expand: importance",
                        "candidate_status": "dominant",
                        "bundle_count": 2,
                        "context_bucket_key": "query_two",
                        "context_bucket_label": "query-#2",
                        "context_state_label": "aligned importance branch",
                    }
                ],
            },
            {
                "compatibility_target_narrowing": {
                    "contract_status": "partial_contract",
                    "contract_key": "later_query_drift[query_two=aligned significance branch]=query-count: 3 | request-tail: expand: importance",
                    "bucket_contracts": [
                        {
                            "bucket_key": "later_query_drift",
                            "state_label": "query-count: 3 | request-tail: expand: importance",
                            "candidate_status": "dominant",
                            "bundle_count": 2,
                            "context_bucket_key": "query_two",
                            "context_bucket_label": "query-#2",
                            "context_state_label": "aligned significance branch",
                        }
                    ],
                }
            },
        )

        self.assertEqual(continuity["status"], "contract_changed")
        self.assertEqual(continuity["status_reason"], "bucket_contract_drift")
        self.assertEqual(continuity["changed_bucket_keys"], ["later_query_drift"])
        self.assertEqual(
            continuity["changed_bucket_details"],
            [
                {
                    "bucket_key": "later_query_drift",
                    "bucket_label": "later-query drift",
                    "previous_state_label": "query-count: 3 | request-tail: expand: importance",
                    "current_state_label": "query-count: 3 | request-tail: expand: importance",
                    "previous_context_bucket_label": "query-#2",
                    "current_context_bucket_label": "query-#2",
                    "previous_context_state_label": "aligned significance branch",
                    "current_context_state_label": "aligned importance branch",
                    "previous_candidate_status": "dominant",
                    "current_candidate_status": "dominant",
                    "previous_bundle_count": 2,
                    "current_bundle_count": 2,
                    "changed_fields": ["context_state"],
                    "changed_field_labels": "context state",
                    "changed_field_transitions": [
                        "context state: aligned significance branch -> aligned importance branch"
                    ],
                    "metadata_only": False,
                }
            ],
        )

    def test_summarize_branch_selector_compatibility_target_contract_continuity_flags_status_or_count_drift(self) -> None:
        continuity = MODULE.summarize_branch_selector_compatibility_target_contract_continuity(
            {
                "contract_status": "partial_contract",
                "contract_key": "later_query_drift[query_two=aligned importance branch]=query-count: 3 | request-tail: expand: importance",
                "bucket_contracts": [
                    {
                        "bucket_key": "later_query_drift",
                        "state_label": "query-count: 3 | request-tail: expand: importance",
                        "candidate_status": "dominant",
                        "bundle_count": 2,
                        "context_bucket_key": "query_two",
                        "context_bucket_label": "query-#2",
                        "context_state_label": "aligned importance branch",
                    }
                ],
            },
            {
                "compatibility_target_narrowing": {
                    "contract_status": "partial_contract",
                    "contract_key": "later_query_drift[query_two=aligned importance branch]=query-count: 3 | request-tail: expand: importance",
                    "bucket_contracts": [
                        {
                            "bucket_key": "later_query_drift",
                            "state_label": "query-count: 3 | request-tail: expand: importance",
                            "candidate_status": "stable",
                            "bundle_count": 1,
                            "context_bucket_key": "query_two",
                            "context_bucket_label": "query-#2",
                            "context_state_label": "aligned importance branch",
                        }
                    ],
                }
            },
        )

        self.assertEqual(continuity["status"], "contract_changed")
        self.assertEqual(continuity["status_reason"], "bucket_contract_drift")
        self.assertFalse(continuity["exact_match"])
        self.assertEqual(continuity["changed_bucket_keys"], ["later_query_drift"])
        self.assertEqual(continuity["changed_bucket_count"], 1)
        self.assertEqual(continuity["contract_change_signal"], "metadata_only")
        self.assertEqual(continuity["change_classification_source"], "details")
        self.assertTrue(continuity["change_classification_detail_complete"])
        self.assertEqual(continuity["changed_field_profile"], "candidate_status_and_bundle_count")
        self.assertFalse(continuity["bucket_membership_changed"])
        self.assertTrue(continuity["all_changed_buckets_metadata_only"])
        self.assertEqual(continuity["metadata_only_changed_bucket_keys"], ["later_query_drift"])
        self.assertEqual(continuity["metadata_only_changed_bucket_count"], 1)
        self.assertEqual(continuity["representative_state_changed_bucket_keys"], [])
        self.assertEqual(continuity["representative_state_changed_bucket_count"], 0)
        self.assertFalse(continuity["any_representative_state_changed"])
        self.assertEqual(
            continuity["changed_field_counts"],
            {"candidate_status": 1, "bundle_count": 1},
        )
        self.assertEqual(
            continuity["changed_bucket_transition_summaries"],
            [
                "later-query drift (candidate status: stable -> dominant; bundle count: 1 -> 2)"
            ],
        )
        self.assertEqual(
            continuity["changed_bucket_transition_summary_map"],
            {
                "later_query_drift": "later-query drift (candidate status: stable -> dominant; bundle count: 1 -> 2)"
            },
        )
        self.assertIn("same representative state labels", continuity["summary"])
        self.assertIn("candidate status and bundle count", continuity["summary"])
        self.assertEqual(
            continuity["change_review_summary"],
            "field-profile=candidate_status_and_bundle_count | field-counts=candidate status=1, bundle count=1 | transitions=later-query drift (candidate status: stable -> dominant; bundle count: 1 -> 2)",
        )
        self.assertEqual(
            continuity["focus_change_review_summary"],
            "field-profile=candidate_status_and_bundle_count | field-counts=candidate status=1, bundle count=1 | exact-lines=later_query_drift=later-query drift (candidate status: stable -> dominant; bundle count: 1 -> 2)",
        )
        self.assertIn("focused change review summary", continuity["next_action"])
        self.assertIn(continuity["focus_change_review_summary"], continuity["next_action"])
        self.assertEqual(
            continuity["changed_bucket_details"],
            [
                {
                    "bucket_key": "later_query_drift",
                    "bucket_label": "later-query drift",
                    "previous_state_label": "query-count: 3 | request-tail: expand: importance",
                    "current_state_label": "query-count: 3 | request-tail: expand: importance",
                    "previous_context_bucket_label": "query-#2",
                    "current_context_bucket_label": "query-#2",
                    "previous_context_state_label": "aligned importance branch",
                    "current_context_state_label": "aligned importance branch",
                    "previous_candidate_status": "stable",
                    "current_candidate_status": "dominant",
                    "previous_bundle_count": 1,
                    "current_bundle_count": 2,
                    "changed_fields": ["candidate_status", "bundle_count"],
                    "changed_field_labels": "candidate status and bundle count",
                    "changed_field_transitions": [
                        "candidate status: stable -> dominant",
                        "bundle count: 1 -> 2",
                    ],
                    "metadata_only": True,
                }
            ],
        )

    def test_summarize_branch_selector_compatibility_target_contract_continuity_tracks_multi_bucket_metadata_only_transition_summaries(self) -> None:
        continuity = MODULE.summarize_branch_selector_compatibility_target_contract_continuity(
            {
                "contract_status": "ready_to_freeze",
                "contract_key": "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
                "bucket_contracts": [
                    {
                        "bucket_key": "default_order",
                        "bucket_label": "default order",
                        "state_label": "epsilon.md, beta.md, zeta.md, alpha.md, delta.md, gamma.md",
                        "candidate_status": "dominant",
                        "bundle_count": 98,
                    },
                    {
                        "bucket_key": "query_two",
                        "bucket_label": "query-#2",
                        "state_label": "aligned importance branch",
                        "candidate_status": "dominant",
                        "bundle_count": 73,
                    },
                ],
            },
            {
                "compatibility_target_narrowing": {
                    "contract_status": "ready_to_freeze",
                    "contract_key": "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
                    "bucket_contracts": [
                        {
                            "bucket_key": "default_order",
                            "bucket_label": "default order",
                            "state_label": "epsilon.md, beta.md, zeta.md, alpha.md, delta.md, gamma.md",
                            "candidate_status": "dominant",
                            "bundle_count": 97,
                        },
                        {
                            "bucket_key": "query_two",
                            "bucket_label": "query-#2",
                            "state_label": "aligned importance branch",
                            "candidate_status": "dominant",
                            "bundle_count": 72,
                        },
                    ],
                }
            },
        )

        self.assertEqual(continuity["status"], "contract_changed")
        self.assertEqual(continuity["contract_change_signal"], "metadata_only")
        self.assertEqual(continuity["changed_bucket_keys"], ["default_order", "query_two"])
        self.assertEqual(continuity["changed_field_counts"], {"bundle_count": 2})
        self.assertEqual(continuity["changed_field_profile"], "bundle_count_only")
        self.assertEqual(
            continuity["change_review_summary"],
            "field-profile=bundle_count_only | field-counts=bundle count=2 | transitions=default order (bundle count: 97 -> 98) and query-#2 (bundle count: 72 -> 73)",
        )
        self.assertEqual(
            continuity["changed_bucket_transition_summaries"],
            [
                "default order (bundle count: 97 -> 98)",
                "query-#2 (bundle count: 72 -> 73)",
            ],
        )
        self.assertEqual(
            continuity["changed_bucket_transition_summary_map"],
            {
                "default_order": "default order (bundle count: 97 -> 98)",
                "query_two": "query-#2 (bundle count: 72 -> 73)",
            },
        )
        self.assertEqual(
            continuity["exact_changed_bucket_lines"],
            [
                "default_order=default order (bundle count: 97 -> 98)",
                "query_two=query-#2 (bundle count: 72 -> 73)",
            ],
        )
        self.assertEqual(
            continuity["focus_changed_bucket_transition_lines"],
            [
                "default_order=default order (bundle count: 97 -> 98)",
                "query_two=query-#2 (bundle count: 72 -> 73)",
            ],
        )
        self.assertEqual(
            continuity["focus_change_review_summary"],
            "field-profile=bundle_count_only | field-counts=bundle count=2 | focus-lines=default_order=default order (bundle count: 97 -> 98) and query_two=query-#2 (bundle count: 72 -> 73)",
        )
        self.assertIn("exact carried bundle counts drifted", continuity["summary"])
        self.assertIn("focused change review summary", continuity["next_action"])
        self.assertIn(continuity["focus_change_review_summary"], continuity["next_action"])

    def test_summarize_branch_selector_compatibility_target_contract_continuity_focus_summary_keeps_out_of_focus_exact_lines(self) -> None:
        continuity = MODULE.summarize_branch_selector_compatibility_target_contract_continuity(
            {
                "contract_status": "partial_contract",
                "contract_key": "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch | after_reset_order=epsilon.md, beta.md, zeta.md",
                "bucket_contracts": [
                    {
                        "bucket_key": "default_order",
                        "bucket_label": "default order",
                        "state_label": "epsilon.md, beta.md, zeta.md, alpha.md, delta.md, gamma.md",
                        "candidate_status": "dominant",
                        "bundle_count": 98,
                    },
                    {
                        "bucket_key": "query_two",
                        "bucket_label": "query-#2",
                        "state_label": "aligned importance branch",
                        "candidate_status": "dominant",
                        "bundle_count": 73,
                    },
                    {
                        "bucket_key": "after_reset_order",
                        "bucket_label": "after-reset order",
                        "state_label": "epsilon.md, beta.md, zeta.md, alpha.md, delta.md, gamma.md",
                        "candidate_status": "dominant",
                        "bundle_count": 12,
                    },
                ],
            },
            {
                "compatibility_target_narrowing": {
                    "contract_status": "ready_to_freeze",
                    "contract_key": "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch | after_reset_order=epsilon.md, beta.md, zeta.md",
                    "bucket_contracts": [
                        {
                            "bucket_key": "default_order",
                            "bucket_label": "default order",
                            "state_label": "epsilon.md, beta.md, zeta.md, alpha.md, delta.md, gamma.md",
                            "candidate_status": "dominant",
                            "bundle_count": 97,
                        },
                        {
                            "bucket_key": "query_two",
                            "bucket_label": "query-#2",
                            "state_label": "aligned importance branch",
                            "candidate_status": "dominant",
                            "bundle_count": 72,
                        },
                        {
                            "bucket_key": "after_reset_order",
                            "bucket_label": "after-reset order",
                            "state_label": "epsilon.md, beta.md, zeta.md, alpha.md, delta.md, gamma.md",
                            "candidate_status": "dominant",
                            "bundle_count": 11,
                        },
                    ],
                }
            },
        )

        self.assertEqual(
            continuity["focus_change_review_summary"],
            "field-profile=bundle_count_only | field-counts=bundle count=3 | focus-lines=default_order=default order (bundle count: 97 -> 98) and query_two=query-#2 (bundle count: 72 -> 73) | outside-focus-lines=after_reset_order=after-reset order (bundle count: 11 -> 12)",
        )
        self.assertEqual(
            continuity["exact_changed_bucket_lines"],
            [
                "default_order=default order (bundle count: 97 -> 98)",
                "after_reset_order=after-reset order (bundle count: 11 -> 12)",
                "query_two=query-#2 (bundle count: 72 -> 73)",
            ],
        )
        self.assertEqual(
            continuity["focus_changed_bucket_transition_lines"],
            [
                "default_order=default order (bundle count: 97 -> 98)",
                "query_two=query-#2 (bundle count: 72 -> 73)",
            ],
        )

    def test_summarize_branch_selector_compatibility_target_contract_continuity_requires_exact_state_map(self) -> None:
        continuity = MODULE.summarize_branch_selector_compatibility_target_contract_continuity(
            {
                "contract_status": "partial_contract",
                "contract_key": "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
                "bucket_contracts": [
                    {
                        "bucket_key": "default_order",
                        "state_label": "epsilon.md, beta.md, zeta.md",
                        "candidate_status": "dominant",
                        "bundle_count": 3,
                    },
                    {
                        "bucket_key": "query_two",
                        "state_label": "aligned importance branch",
                        "candidate_status": "dominant",
                        "bundle_count": 2,
                    },
                ],
            },
            {
                "compatibility_target_narrowing": {
                    "contract_status": "partial_contract",
                    "contract_key": "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
                }
            },
        )

        self.assertEqual(continuity["status"], "no_prior_contract")
        self.assertEqual(continuity["status_reason"], "missing_exact_state_map")
        self.assertFalse(continuity["exact_match"])
        self.assertTrue(continuity["current_state_map_available"])
        self.assertFalse(continuity["previous_state_map_available"])
        self.assertEqual(continuity["current_state_map_source"], "bucket_contracts")
        self.assertEqual(continuity["previous_state_map_source"], "missing")
        self.assertIn("contract_key alone is not enough", continuity["summary"])

    def test_summarize_branch_selector_compatibility_target_contract_continuity_reports_changed_buckets(self) -> None:
        continuity = MODULE.summarize_branch_selector_compatibility_target_contract_continuity(
            {
                "contract_status": "ready_to_freeze",
                "contract_key": "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch | after_reset_order=missing",
                "bucket_contracts": [
                    {
                        "bucket_key": "default_order",
                        "state_label": "epsilon.md, beta.md, zeta.md",
                        "candidate_status": "dominant",
                        "bundle_count": 3,
                    },
                    {
                        "bucket_key": "query_two",
                        "state_label": "aligned importance branch",
                        "candidate_status": "dominant",
                        "bundle_count": 2,
                    },
                    {
                        "bucket_key": "after_reset_order",
                        "state_label": "missing",
                        "candidate_status": "stable",
                        "bundle_count": 1,
                    },
                ],
            },
            {
                "compatibility_target_narrowing": {
                    "contract_status": "partial_contract",
                    "contract_key": "default_order=zeta.md, epsilon.md, beta.md | query_two=aligned significance branch",
                    "bucket_contracts": [
                        {
                            "bucket_key": "default_order",
                            "state_label": "zeta.md, epsilon.md, beta.md",
                            "candidate_status": "dominant",
                            "bundle_count": 2,
                        },
                        {
                            "bucket_key": "query_two",
                            "state_label": "aligned significance branch",
                            "candidate_status": "dominant",
                            "bundle_count": 1,
                        },
                    ],
                }
            },
        )

        self.assertEqual(continuity["status"], "contract_changed")
        self.assertEqual(continuity["status_reason"], "bucket_contract_drift")
        self.assertFalse(continuity["exact_match"])
        self.assertEqual(continuity["added_bucket_keys"], ["after_reset_order"])
        self.assertEqual(continuity["removed_bucket_keys"], [])
        self.assertEqual(continuity["changed_bucket_keys"], ["default_order", "query_two"])
        self.assertEqual(continuity["changed_bucket_count"], 2)
        self.assertEqual(continuity["contract_change_signal"], "bucket_membership_changed")
        self.assertTrue(continuity["bucket_membership_changed"])
        self.assertFalse(continuity["all_changed_buckets_metadata_only"])
        self.assertEqual(continuity["metadata_only_changed_bucket_keys"], [])
        self.assertEqual(continuity["metadata_only_changed_bucket_count"], 0)
        self.assertEqual(continuity["representative_state_changed_bucket_keys"], ["default_order", "query_two"])
        self.assertEqual(continuity["representative_state_changed_bucket_count"], 2)
        self.assertTrue(continuity["any_representative_state_changed"])
        self.assertEqual(
            continuity["changed_bucket_details"],
            [
                {
                    "bucket_key": "default_order",
                    "bucket_label": "default order",
                    "previous_state_label": "zeta.md, epsilon.md, beta.md",
                    "current_state_label": "epsilon.md, beta.md, zeta.md",
                    "previous_context_bucket_label": "<none>",
                    "current_context_bucket_label": "<none>",
                    "previous_context_state_label": "<none>",
                    "current_context_state_label": "<none>",
                    "previous_candidate_status": "dominant",
                    "current_candidate_status": "dominant",
                    "previous_bundle_count": 2,
                    "current_bundle_count": 3,
                    "changed_fields": ["state_label", "bundle_count"],
                    "changed_field_labels": "state label and bundle count",
                    "changed_field_transitions": [
                        "state label: zeta.md, epsilon.md, beta.md -> epsilon.md, beta.md, zeta.md",
                        "bundle count: 2 -> 3",
                    ],
                    "metadata_only": False,
                },
                {
                    "bucket_key": "query_two",
                    "bucket_label": "query-#2",
                    "previous_state_label": "aligned significance branch",
                    "current_state_label": "aligned importance branch",
                    "previous_context_bucket_label": "<none>",
                    "current_context_bucket_label": "<none>",
                    "previous_context_state_label": "<none>",
                    "current_context_state_label": "<none>",
                    "previous_candidate_status": "dominant",
                    "current_candidate_status": "dominant",
                    "previous_bundle_count": 1,
                    "current_bundle_count": 2,
                    "changed_fields": ["state_label", "bundle_count"],
                    "changed_field_labels": "state label and bundle count",
                    "changed_field_transitions": [
                        "state label: aligned significance branch -> aligned importance branch",
                        "bundle count: 1 -> 2",
                    ],
                    "metadata_only": False,
                },
            ],
        )
        self.assertEqual(
            continuity["added_bucket_details"],
            [
                {
                    "bucket_key": "after_reset_order",
                    "bucket_label": "after-reset order",
                    "current_state_label": "missing",
                    "current_context_bucket_label": "<none>",
                    "current_context_state_label": "<none>",
                    "current_candidate_status": "stable",
                    "current_bundle_count": 1,
                }
            ],
        )
        self.assertEqual(continuity["removed_bucket_details"], [])
        self.assertEqual(continuity["unchanged_bucket_keys"], [])

    def test_render_split_bundle_branch_selector_summary_reports_contract_continuity_bucket_details(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "compatibility_target_contract_continuity": {
                    "status": "contract_changed",
                    "status_reason": "bucket_contract_drift",
                    "exact_match": False,
                    "summary": "the narrowed compatibility-target contract changed",
                    "previous_contract_status": "partial_contract",
                    "current_contract_status": "ready_to_freeze",
                    "previous_state_map_source": "contract_state_map",
                    "current_state_map_source": "contract_state_map",
                    "changed_bucket_keys": ["default_order", "query_two"],
                    "changed_bucket_count": 2,
                    "contract_change_signal": "bucket_membership_changed",
                    "representative_state_changed_bucket_keys": ["default_order", "query_two"],
                    "representative_state_changed_bucket_count": 2,
                    "changed_bucket_details": [
                        {
                            "bucket_key": "default_order",
                            "bucket_label": "default order",
                            "previous_state_label": "zeta.md, epsilon.md, beta.md",
                            "current_state_label": "epsilon.md, beta.md, zeta.md",
                            "previous_candidate_status": "dominant",
                            "current_candidate_status": "dominant",
                            "previous_bundle_count": 2,
                            "current_bundle_count": 3,
                            "changed_field_labels": "state label and bundle count",
                            "changed_field_transitions": [
                                "state label: zeta.md, epsilon.md, beta.md -> epsilon.md, beta.md, zeta.md",
                                "bundle count: 2 -> 3",
                            ],
                        },
                        {
                            "bucket_key": "query_two",
                            "bucket_label": "query-#2",
                            "previous_state_label": "aligned significance branch",
                            "current_state_label": "aligned importance branch",
                            "previous_candidate_status": "dominant",
                            "current_candidate_status": "dominant",
                            "previous_bundle_count": 1,
                            "current_bundle_count": 2,
                            "changed_field_labels": "state label and bundle count",
                            "changed_field_transitions": [
                                "state label: aligned significance branch -> aligned importance branch",
                                "bundle count: 1 -> 2",
                            ],
                        },
                    ],
                    "added_bucket_keys": ["after_reset_order"],
                    "added_bucket_details": [
                        {
                            "bucket_key": "after_reset_order",
                            "bucket_label": "after-reset order",
                            "current_state_label": "missing",
                            "current_candidate_status": "stable",
                            "current_bundle_count": 1,
                        }
                    ],
                    "removed_bucket_keys": ["later_query_drift"],
                    "removed_bucket_details": [
                        {
                            "bucket_key": "later_query_drift",
                            "bucket_label": "later-query drift",
                            "previous_state_label": "deeper split tail family",
                            "previous_context_bucket_label": "query-#2",
                            "previous_context_state_label": "aligned significance branch",
                            "previous_candidate_status": "dominant",
                            "previous_bundle_count": 2,
                        }
                    ],
                    "previous_contract_key": "default_order=zeta.md, epsilon.md, beta.md",
                    "next_action": "review the changed bucket contract directly",
                }
            }
        )

        self.assertIn("compatibility-target continuity:", rendered)
        self.assertIn("- reason: bucket_contract_drift", rendered)
        self.assertIn("- state map sources: previous=contract_state_map, current=contract_state_map", rendered)
        self.assertIn("- changed buckets: default_order, query_two", rendered)
        self.assertIn("- contract change signal: bucket_membership_changed", rendered)
        self.assertIn("- representative-state changed buckets: default_order, query_two", rendered)
        self.assertIn("- changed bucket counts: total=2, metadata-only=0, representative-state=2", rendered)
        self.assertIn(
            "- changed bucket transitions: default order (state label: zeta.md, epsilon.md, beta.md -> epsilon.md, beta.md, zeta.md; bundle count: 2 -> 3) and query-#2 (state label: aligned significance branch -> aligned importance branch; bundle count: 1 -> 2)",
            rendered,
        )
        self.assertIn(
            "- exact changed bucket lines: default_order=default order (state label: zeta.md, epsilon.md, beta.md -> epsilon.md, beta.md, zeta.md; bundle count: 2 -> 3) and query_two=query-#2 (state label: aligned significance branch -> aligned importance branch; bundle count: 1 -> 2)",
            rendered,
        )
        self.assertIn(
            "- focus continuity lines: default_order=default order (state label: zeta.md, epsilon.md, beta.md -> epsilon.md, beta.md, zeta.md; bundle count: 2 -> 3) and query_two=query-#2 (state label: aligned significance branch -> aligned importance branch; bundle count: 1 -> 2)",
            rendered,
        )
        self.assertIn(
            "- focus change review summary: focus-lines=default_order=default order (state label: zeta.md, epsilon.md, beta.md -> epsilon.md, beta.md, zeta.md; bundle count: 2 -> 3) and query_two=query-#2 (state label: aligned significance branch -> aligned importance branch; bundle count: 1 -> 2)",
            rendered,
        )
        self.assertIn("  - default order: zeta.md, epsilon.md, beta.md [dominant; 2 bundles] -> epsilon.md, beta.md, zeta.md [dominant; 3 bundles] (changed: state label and bundle count; values: state label: zeta.md, epsilon.md, beta.md -> epsilon.md, beta.md, zeta.md; bundle count: 2 -> 3)", rendered)
        self.assertIn("  - query-#2: aligned significance branch [dominant; 1 bundle] -> aligned importance branch [dominant; 2 bundles] (changed: state label and bundle count; values: state label: aligned significance branch -> aligned importance branch; bundle count: 1 -> 2)", rendered)
        self.assertIn("- added buckets: after_reset_order", rendered)
        self.assertIn("  - after-reset order: missing [stable; 1 bundle]", rendered)
        self.assertIn("- removed buckets: later_query_drift", rendered)
        self.assertIn(
            "  - later-query drift: deeper split tail family (within query-#2 aligned significance branch) [dominant; 2 bundles]",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_metadata_only_changed_buckets(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "compatibility_target_contract_continuity": {
                    "status": "contract_changed",
                    "status_reason": "bucket_contract_drift",
                    "exact_match": False,
                    "summary": "same representative state labels, but metadata drifted",
                    "changed_bucket_keys": ["later_query_drift"],
                    "changed_bucket_count": 1,
                    "contract_change_signal": "metadata_only",
                    "changed_field_profile": "candidate_status_and_bundle_count",
                    "metadata_only_changed_bucket_keys": ["later_query_drift"],
                    "metadata_only_changed_bucket_count": 1,
                    "representative_state_changed_bucket_keys": [],
                    "representative_state_changed_bucket_count": 0,
                    "changed_field_counts": {"candidate_status": 1, "bundle_count": 1},
                    "changed_bucket_details": [
                        {
                            "bucket_key": "later_query_drift",
                            "bucket_label": "later-query drift",
                            "previous_state_label": "query-count: 3 | request-tail: expand: importance",
                            "current_state_label": "query-count: 3 | request-tail: expand: importance",
                            "previous_context_bucket_label": "query-#2",
                            "current_context_bucket_label": "query-#2",
                            "previous_context_state_label": "aligned importance branch",
                            "current_context_state_label": "aligned importance branch",
                            "previous_candidate_status": "stable",
                            "current_candidate_status": "dominant",
                            "previous_bundle_count": 1,
                            "current_bundle_count": 2,
                            "changed_field_labels": "candidate status and bundle count",
                            "changed_field_transitions": [
                                "candidate status: stable -> dominant",
                                "bundle count: 1 -> 2",
                            ],
                        }
                    ],
                }
            }
        )

        self.assertIn("- contract change signal: metadata_only", rendered)
        self.assertIn("- metadata-only changed buckets: later_query_drift", rendered)
        self.assertIn("- changed bucket counts: total=1, metadata-only=1, representative-state=0", rendered)
        self.assertIn("- changed field counts: candidate status=1, bundle count=1", rendered)
        self.assertIn("- changed field profile: candidate_status_and_bundle_count", rendered)
        self.assertIn(
            "- change review summary: field-profile=candidate_status_and_bundle_count | field-counts=candidate status=1, bundle count=1 | transitions=later-query drift (candidate status: stable -> dominant; bundle count: 1 -> 2)",
            rendered,
        )
        self.assertIn(
            "- changed bucket transitions: later-query drift (candidate status: stable -> dominant; bundle count: 1 -> 2)",
            rendered,
        )
        self.assertIn(
            "- exact changed bucket lines: later_query_drift=later-query drift (candidate status: stable -> dominant; bundle count: 1 -> 2)",
            rendered,
        )
        self.assertIn(
            "- focus change review summary: field-profile=candidate_status_and_bundle_count | field-counts=candidate status=1, bundle count=1 | exact-lines=later_query_drift=later-query drift (candidate status: stable -> dominant; bundle count: 1 -> 2)",
            rendered,
        )
        self.assertIn(
            "  - later-query drift: query-count: 3 | request-tail: expand: importance (within query-#2 aligned importance branch) [stable; 1 bundle] -> query-count: 3 | request-tail: expand: importance (within query-#2 aligned importance branch) [dominant; 2 bundles] (changed: candidate status and bundle count; values: candidate status: stable -> dominant; bundle count: 1 -> 2)",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_context_completeness_by_side(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "compatibility_target_contract_continuity": {
                    "status": "no_prior_contract",
                    "status_reason": "missing_context_metadata",
                    "exact_match": False,
                    "summary": "missing exact branch context",
                    "context_sensitive_bucket_keys": ["later_query_drift"],
                    "previous_context_metadata_complete": False,
                    "current_context_metadata_complete": True,
                    "previous_missing_context_metadata_bucket_keys": ["later_query_drift"],
                    "current_missing_context_metadata_bucket_keys": [],
                    "missing_context_metadata_bucket_keys": ["later_query_drift"],
                }
            }
        )

        self.assertIn("- context-sensitive buckets: later_query_drift", rendered)
        self.assertIn("- branch-context completeness: previous=no, current=yes", rendered)
        self.assertIn("- previous missing context buckets: later_query_drift", rendered)
        self.assertIn("- missing context metadata buckets: later_query_drift", rendered)

    def test_render_split_bundle_branch_selector_summary_reports_freeze_gate_review_posture(self) -> None:
        freeze_gate = MODULE.summarize_branch_selector_compatibility_target_freeze_gate(
            {
                "freeze_ready": True,
                "contract_status": "ready_to_freeze",
                "contract_key": "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
            },
            {
                "status": "no_prior_contract",
                "exact_match": False,
                "next_action": "rerun the compared family summaries with exact branch-context metadata before calling the narrowed contract carried forward",
            },
        )
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "maintained_report_dir": "maintained-report",
                "bundle_labels": ["split-a", "split-b"],
                "compatibility_target_narrowing": {
                    "status": "dominant_family_candidate_ready",
                    "freeze_ready": True,
                    "contract_status": "ready_to_freeze",
                    "contract_key": "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
                },
                "compatibility_target_contract_continuity": {
                    "status": "no_prior_contract",
                    "exact_match": False,
                },
                "compatibility_target_freeze_gate": freeze_gate,
            }
        )

        self.assertIn("compatibility-target freeze gate: blocked_on_continuity (allow_freeze=no)", rendered)
        self.assertIn(
            "review posture: treat the current narrowed target as a fresh contract before freezing it",
            rendered,
        )
        self.assertIn("- continuity status: no_prior_contract", rendered)
        self.assertIn("- continuity reason: <none>", rendered)

    def test_render_split_bundle_branch_selector_summary_reports_freeze_gate_context_completeness_by_side(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "compatibility_target_freeze_gate": {
                    "status": "blocked_on_continuity",
                    "allow_freeze": False,
                    "summary": "freeze-ready still needs exact branch context",
                    "contract_status": "ready_to_freeze",
                    "continuity_status": "no_prior_contract",
                    "continuity_reason": "missing_context_metadata",
                    "context_sensitive_bucket_keys": ["later_query_drift"],
                    "previous_context_metadata_complete": False,
                    "current_context_metadata_complete": True,
                    "previous_missing_context_metadata_bucket_keys": ["later_query_drift"],
                    "current_missing_context_metadata_bucket_keys": [],
                    "missing_context_metadata_bucket_keys": ["later_query_drift"],
                }
            }
        )

        self.assertIn("- context-sensitive buckets: later_query_drift", rendered)
        self.assertIn("- branch-context completeness: previous=no, current=yes", rendered)
        self.assertIn("- previous missing context buckets: later_query_drift", rendered)
        self.assertIn("- missing context metadata buckets: later_query_drift", rendered)

    def test_render_split_bundle_branch_selector_summary_reports_freeze_gate_contract_change_signal(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "compatibility_target_freeze_gate": {
                    "status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "summary": "freeze-ready is not enough by itself because the narrowed contract's exact bucket metadata changed against the prior family summary",
                    "contract_status": "ready_to_freeze",
                    "continuity_status": "contract_changed",
                    "continuity_reason": "bucket_contract_drift",
                    "contract_change_signal": "metadata_only",
                    "changed_bucket_keys": ["later_query_drift"],
                    "changed_field_profile": "bundle_count_only",
                    "changed_bucket_details": [
                        {
                            "bucket_key": "later_query_drift",
                            "bucket_label": "later-query drift",
                            "previous_state_label": "query-count: 3 | request-tail: expand: importance",
                            "current_state_label": "query-count: 3 | request-tail: expand: importance",
                            "previous_context_bucket_label": "query-#2",
                            "current_context_bucket_label": "query-#2",
                            "previous_context_state_label": "aligned importance branch",
                            "current_context_state_label": "aligned importance branch",
                            "previous_candidate_status": "dominant",
                            "current_candidate_status": "dominant",
                            "previous_bundle_count": 1,
                            "current_bundle_count": 2,
                            "changed_field_labels": "bundle count",
                            "changed_field_transitions": ["bundle count: 1 -> 2"],
                        }
                    ],
                    "metadata_only_changed_bucket_keys": ["later_query_drift"],
                    "representative_state_changed_bucket_keys": [],
                    "changed_bucket_count": 1,
                    "metadata_only_changed_bucket_count": 1,
                    "representative_state_changed_bucket_count": 0,
                    "changed_field_counts": {"bundle_count": 1},
                    "next_action": "review the changed bucket contract directly",
                }
            }
        )

        self.assertIn("compatibility-target freeze gate: blocked_on_contract_change (allow_freeze=no)", rendered)
        self.assertIn("- contract change signal: metadata_only", rendered)
        self.assertIn("- changed buckets: later_query_drift", rendered)
        self.assertIn("- metadata-only changed buckets: later_query_drift", rendered)
        self.assertIn("- changed bucket counts: total=1, metadata-only=1, representative-state=0", rendered)
        self.assertIn("- changed field counts: bundle count=1", rendered)
        self.assertIn("- changed field profile: bundle_count_only", rendered)
        self.assertIn(
            "- change review summary: field-profile=bundle_count_only | field-counts=bundle count=1 | transitions=later-query drift (bundle count: 1 -> 2)",
            rendered,
        )
        self.assertIn(
            "- changed bucket transitions: later-query drift (bundle count: 1 -> 2)",
            rendered,
        )
        self.assertIn(
            "- exact changed bucket lines: later_query_drift=later-query drift (bundle count: 1 -> 2)",
            rendered,
        )
        self.assertIn(
            "- focus change review summary: field-profile=bundle_count_only | field-counts=bundle count=1 | exact-lines=later_query_drift=later-query drift (bundle count: 1 -> 2)",
            rendered,
        )
        self.assertIn(
            "  - later-query drift: query-count: 3 | request-tail: expand: importance (within query-#2 aligned importance branch) [dominant; 1 bundle] -> query-count: 3 | request-tail: expand: importance (within query-#2 aligned importance branch) [dominant; 2 bundles] (changed: bundle count; values: bundle count: 1 -> 2)",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_freeze_vs_runtime_decision(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_narrower_target_runtime_blocked",
                    "summary": "the narrowed compatibility target carries forward exactly and can be frozen if needed, but sibling branch fanout still blocks any smart-query runtime retarget",
                "runtime_retarget_status": "blocked_by_branch_fanout",
                "allow_runtime_retarget": False,
                "freeze_gate_status": "ready_to_freeze",
                "allow_freeze": True,
                "contract_status": "ready_to_freeze",
                "previous_contract_key": "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
                "current_contract_key": "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
                "review_as_fresh_contract": False,
                "next_action": "freeze the carried-forward narrowed target only if OpenMem needs this sibling qmd family; otherwise keep smart-query runtime fixed until one mismatch survives across the checked qmd family",
                }
            }
        )

        self.assertIn("freeze-vs-runtime decision:", rendered)
        self.assertIn("- status: freeze_narrower_target_runtime_blocked", rendered)
        self.assertIn(
            "- summary: the narrowed compatibility target carries forward exactly and can be frozen if needed, but sibling branch fanout still blocks any smart-query runtime retarget",
            rendered,
        )
        self.assertIn(
            "- runtime retarget: blocked_by_branch_fanout (allow=no)",
            rendered,
        )
        self.assertIn(
            "- freeze gate: ready_to_freeze (allow=yes)",
            rendered,
        )
        self.assertIn("- contract status: ready_to_freeze", rendered)
        self.assertIn(
            "- previous contract key: default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
            rendered,
        )
        self.assertIn(
            "- current contract key: default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_freeze_vs_runtime_decision_inputs(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "the family already has a freeze-ready narrower target candidate, but carried contract drift still blocks freezing it and sibling branch fanout still blocks runtime retarget",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "family_classification": "mixed-case",
                    "required_condition": "one mismatch must survive the checked qmd default/replay/reset family without sibling branch flips before smart-query behavior is retargeted",
                    "previous_contract_key": "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
                    "current_contract_key": "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
                    "continuity_status": "contract_changed",
                    "continuity_reason": "bucket_contract_drift",
                    "previous_state_map_available": True,
                    "current_state_map_available": False,
                    "previous_state_map_source": "contract_state_map",
                    "current_state_map_source": "missing",
                    "contract_change_signal": "metadata_only",
                    "blocking_bucket_keys": ["default_order", "query_two"],
                    "blocking_bucket_labels": ["default order", "query-#2"],
                    "blocking_bucket_review_lines": [
                        "default_order=default order (3 same-path default-order states across split bundles; shared default-order state still fans out across conflicting query-#2 branches)",
                        "query_two=query-#2 (2 internally aligned query-#2 states still fan out across split bundles)",
                    ],
                    "open_bucket_count": 5,
                    "ready_bucket_count": 1,
                    "candidate_bucket_labels": ["default order"],
                    "unresolved_bucket_labels": ["after-reset order", "query-#2", "later-query drift"],
                    "changed_bucket_keys": ["after_reset_order"],
                    "changed_runtime_overlap_status": "disjoint",
                    "changed_runtime_overlap_summary": "the carried contract drift is fully separate from the seam buckets still blocking runtime retarget",
                    "runtime_only_blocking_bucket_keys": ["default_order", "query_two"],
                    "runtime_only_blocking_bucket_labels": ["default order", "query-#2"],
                    "runtime_only_blocking_bucket_review_lines": [
                        "default_order=default order (3 same-path default-order states across split bundles; shared default-order state still fans out across conflicting query-#2 branches)",
                        "query_two=query-#2 (2 internally aligned query-#2 states still fan out across split bundles)",
                    ],
                    "runtime_only_blocking_candidate_coverage_status": "complete",
                    "runtime_only_blocking_candidate_coverage_summary": "every runtime-only seam blocker outside the carried drift has narrowed-candidate coverage in this report",
                    "runtime_only_blocking_narrowing_status": "all_runtime_only_blockers_ready",
                    "runtime_only_blocking_narrowing_summary": "every runtime-only seam blocker outside the carried drift already has a stable or dominant narrowed-target representative",
                    "runtime_only_blocking_ready_bucket_keys": ["default_order", "query_two"],
                    "runtime_only_blocking_ready_bucket_labels": ["default order", "query-#2"],
                    "runtime_only_blocking_ready_bucket_review_lines": [
                        "default_order=default order -> epsilon.md, beta.md, zeta.md [dominant; 3 bundles] (default order already has one dominant representative state)",
                        "query_two=query-#2 -> aligned importance branch [dominant; 2 bundles] (query-#2 already has one dominant aligned branch)",
                    ],
                    "runtime_only_blocking_ready_bucket_next_actions": [
                        "default_order=default order: carry default order forward on its dominant representative state epsilon.md, beta.md, zeta.md",
                        "query_two=query-#2: carry query-#2 forward on its dominant aligned branch aligned importance branch",
                    ],
                    "changed_bucket_count": 1,
                    "runtime_blocking_changed_bucket_count": 0,
                    "freeze_only_changed_bucket_count": 1,
                    "runtime_only_blocking_bucket_count": 2,
                    "runtime_only_blocking_ready_bucket_count": 2,
                    "runtime_only_blocking_unresolved_bucket_count": 0,
                    "runtime_only_blocking_next_action": "runtime-only blockers already have narrowed-target representatives, so focus next review on carried drift or the surviving family mismatch instead",
                    "metadata_only_changed_bucket_keys": ["after_reset_order"],
                    "representative_state_changed_bucket_keys": [],
                    "changed_field_counts": {"bundle_count": 1},
                    "changed_field_profile": "bundle_count_only",
                    "change_review_summary": "field-profile=bundle_count_only | field-counts=bundle count=1 | transitions=after-reset order (bundle count: 93 -> 94)",
                    "changed_bucket_transition_summaries": [
                        "after-reset order (bundle count: 93 -> 94)"
                    ],
                    "exact_changed_bucket_lines": [
                        "after_reset_order=after-reset order (bundle count: 93 -> 94)"
                    ],
                    "focus_changed_bucket_transition_lines": [
                        "after_reset_order=after-reset order (bundle count: 93 -> 94)"
                    ],
                    "change_classification_source": "details",
                    "change_classification_detail_complete": True,
                    "focus_change_review_summary": "field-profile=bundle_count_only | field-counts=bundle count=1 | exact-lines=after_reset_order=after-reset order (bundle count: 93 -> 94)",
                    "review_as_fresh_contract": True,
                    "next_action": "review the changed bucket contract as a fresh narrowed target before freezing it",
                }
            }
        )

        self.assertIn("- family classification: mixed-case", rendered)
        self.assertIn(
            "- runtime blocking buckets: default order, query-#2",
            rendered,
        )
        self.assertIn(
            "- runtime blocking bucket keys: default_order, query_two",
            rendered,
        )
        self.assertIn(
            "- runtime blocking review lines: default_order=default order (3 same-path default-order states across split bundles; shared default-order state still fans out across conflicting query-#2 branches) and query_two=query-#2 (2 internally aligned query-#2 states still fan out across split bundles)",
            rendered,
        )
        self.assertIn(
            "- narrowed target bucket coverage: 1/5 open buckets ready",
            rendered,
        )
        self.assertIn("- freeze-ready buckets: default order", rendered)
        self.assertIn(
            "- still-unresolved buckets: after-reset order, query-#2, later-query drift",
            rendered,
        )
        self.assertIn(
            "- runtime rule: one mismatch must survive the checked qmd default/replay/reset family without sibling branch flips before smart-query behavior is retargeted",
            rendered,
        )
        self.assertIn("- continuity status: contract_changed", rendered)
        self.assertIn("- continuity reason: bucket_contract_drift", rendered)
        self.assertIn("- state map availability: previous=yes, current=no", rendered)
        self.assertIn(
            "- state map sources: previous=contract_state_map, current=missing",
            rendered,
        )
        self.assertIn(
            "- previous contract key: default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
            rendered,
        )
        self.assertIn(
            "- current contract key: default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
            rendered,
        )
        self.assertIn("- contract change signal: metadata_only", rendered)
        self.assertIn("- changed buckets: after_reset_order", rendered)
        self.assertIn("- changed/runtime relation: disjoint", rendered)
        self.assertIn(
            "- changed/runtime summary: the carried contract drift is fully separate from the seam buckets still blocking runtime retarget",
            rendered,
        )
        self.assertIn(
            "- runtime blockers outside narrowed drift: default order, query-#2",
            rendered,
        )
        self.assertIn(
            "- runtime-only blocking bucket keys: default_order, query_two",
            rendered,
        )
        self.assertIn(
            "- runtime-only blocker review lines: default_order=default order (3 same-path default-order states across split bundles; shared default-order state still fans out across conflicting query-#2 branches) and query_two=query-#2 (2 internally aligned query-#2 states still fan out across split bundles)",
            rendered,
        )
        self.assertIn(
            "- runtime-only blocker narrowing status: all_runtime_only_blockers_ready",
            rendered,
        )
        self.assertIn(
            "- runtime-only blocker narrowing summary: every runtime-only seam blocker outside the carried drift already has a stable or dominant narrowed-target representative",
            rendered,
        )
        self.assertIn(
            "- runtime-only candidate coverage status: complete",
            rendered,
        )
        self.assertIn(
            "- runtime-only candidate coverage summary: every runtime-only seam blocker outside the carried drift has narrowed-candidate coverage in this report",
            rendered,
        )
        self.assertIn(
            "- runtime-only blockers already represented in narrowed target: default order, query-#2",
            rendered,
        )
        self.assertIn(
            "- runtime-only ready bucket keys: default_order, query_two",
            rendered,
        )
        self.assertIn(
            "- runtime-only ready bucket review lines: default_order=default order -> epsilon.md, beta.md, zeta.md [dominant; 3 bundles] (default order already has one dominant representative state) and query_two=query-#2 -> aligned importance branch [dominant; 2 bundles] (query-#2 already has one dominant aligned branch)",
            rendered,
        )
        self.assertIn(
            "- runtime-only ready bucket next actions: default_order=default order: carry default order forward on its dominant representative state epsilon.md, beta.md, zeta.md and query_two=query-#2: carry query-#2 forward on its dominant aligned branch aligned importance branch",
            rendered,
        )
        self.assertIn(
            "- changed/runtime counts: changed=1, shared=0, freeze-only=1, runtime-only=2",
            rendered,
        )
        self.assertIn(
            "- runtime-only narrowing counts: ready=2, unresolved=0",
            rendered,
        )
        self.assertIn(
            "- runtime-only blocker next action: runtime-only blockers already have narrowed-target representatives, so focus next review on carried drift or the surviving family mismatch instead",
            rendered,
        )
        self.assertIn("- metadata-only changed buckets: after_reset_order", rendered)
        self.assertIn("- changed field counts: bundle count=1", rendered)
        self.assertIn("- changed field profile: bundle_count_only", rendered)
        self.assertIn(
            "- change review summary: field-profile=bundle_count_only | field-counts=bundle count=1 | transitions=after-reset order (bundle count: 93 -> 94)",
            rendered,
        )
        self.assertIn(
            "- changed bucket transitions: after-reset order (bundle count: 93 -> 94)",
            rendered,
        )
        self.assertIn(
            "- exact changed bucket lines: after_reset_order=after-reset order (bundle count: 93 -> 94)",
            rendered,
        )
        self.assertIn(
            "- focus continuity lines: after_reset_order=after-reset order (bundle count: 93 -> 94)",
            rendered,
        )
        self.assertIn(
            "- change classification source: details (detail-complete=yes)",
            rendered,
        )
        self.assertIn(
            "- focus change review summary: field-profile=bundle_count_only | field-counts=bundle count=1 | exact-lines=after_reset_order=after-reset order (bundle count: 93 -> 94)",
            rendered,
        )
        self.assertIn(
            "- review posture: treat the narrowed target as a fresh contract before freezing it",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_missing_runtime_only_candidate_coverage(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "the family still needs more runtime-only narrowing review before any freeze or runtime move",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "partial_contract",
                    "runtime_only_blocking_bucket_keys": ["replay_order", "query_two"],
                    "runtime_only_blocking_bucket_labels": ["replay order", "query-#2"],
                    "runtime_only_blocking_candidate_coverage_status": "incomplete",
                    "runtime_only_blocking_candidate_coverage_summary": "some runtime-only seam blockers outside the carried drift still lack narrowed-candidate coverage in this report",
                    "runtime_only_blocking_narrowing_status": "runtime_only_blockers_incomplete_candidate_coverage",
                    "runtime_only_blocking_narrowing_summary": "some runtime-only seam blockers outside the carried drift still need more narrowed-target review, while others still lack narrowed-candidate coverage in this report",
                    "runtime_only_blocking_unresolved_bucket_keys": ["query_two"],
                    "runtime_only_blocking_unresolved_bucket_labels": ["query-#2"],
                    "runtime_only_blocking_unresolved_bucket_review_lines": [
                        "query_two=query-#2 -> aligned importance branch [needs_deeper_review; 2 bundles] (query-#2 still fans out across sibling branches)"
                    ],
                    "runtime_only_blocking_unresolved_bucket_next_actions": [
                        "query_two=query-#2: review the remaining query-#2 branch split before narrowing it"
                    ],
                    "runtime_only_blocking_missing_candidate_bucket_keys": ["replay_order"],
                    "runtime_only_blocking_missing_candidate_bucket_labels": ["replay order"],
                    "runtime_only_blocking_missing_candidate_bucket_review_lines": [
                        "replay_order=replay order (missing narrowed-candidate coverage in this report)"
                    ],
                    "runtime_only_blocking_bucket_coverage_lines": [
                        "replay_order=replay order (missing narrowed-candidate coverage in this report)",
                        "query_two=query-#2 -> aligned importance branch [needs_deeper_review; 2 bundles] (query-#2 still fans out across sibling branches)",
                    ],
                    "runtime_only_blocking_missing_candidate_bucket_next_actions": [
                        "replay_order=replay order: refresh narrowed-candidate status on the next family report"
                    ],
                    "runtime_only_blocking_bucket_count": 2,
                    "runtime_only_blocking_ready_bucket_count": 0,
                    "runtime_only_blocking_unresolved_bucket_count": 1,
                    "runtime_only_blocking_missing_candidate_bucket_count": 1,
                    "runtime_only_blocking_next_action": "replay_order=replay order: refresh narrowed-candidate status on the next family report and query_two=query-#2: review the remaining query-#2 branch split before narrowing it",
                }
            }
        )

        self.assertIn(
            "- runtime-only blockers missing narrowed-candidate coverage: replay order",
            rendered,
        )
        self.assertIn(
            "- runtime-only missing-candidate bucket keys: replay_order",
            rendered,
        )
        self.assertIn(
            "- runtime-only missing-candidate bucket review lines: replay_order=replay order (missing narrowed-candidate coverage in this report)",
            rendered,
        )
        self.assertIn(
            "- runtime-only candidate coverage lines: replay_order=replay order (missing narrowed-candidate coverage in this report) and query_two=query-#2 -> aligned importance branch [needs_deeper_review; 2 bundles] (query-#2 still fans out across sibling branches)",
            rendered,
        )
        self.assertIn(
            "- runtime-only candidate coverage status: incomplete",
            rendered,
        )
        self.assertIn(
            "- runtime-only candidate coverage summary: some runtime-only seam blockers outside the carried drift still lack narrowed-candidate coverage in this report",
            rendered,
        )
        self.assertIn(
            "- runtime-only missing-candidate next actions: replay_order=replay order: refresh narrowed-candidate status on the next family report",
            rendered,
        )
        self.assertIn(
            "- runtime-only narrowing counts: ready=0, unresolved=1, missing-candidate=1",
            rendered,
        )
        self.assertIn(
            "- runtime-only blocker next action: replay_order=replay order: refresh narrowed-candidate status on the next family report and query_two=query-#2: review the remaining query-#2 branch split before narrowing it",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_recomputes_stale_freeze_vs_runtime_runtime_only_coverage_fields(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "the family still needs more runtime-only narrowing review before any freeze or runtime move",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["default_order", "replay_order", "query_two"],
                    "blocking_bucket_review_lines": [
                        "default_order=default order (shared default-order state still fans out across conflicting query-#2 branches)",
                        "replay_order=replay order (replay order still splits across sibling bundles)",
                        "query_two=query-#2 (2 internally aligned query-#2 states still fan out across split bundles)",
                    ],
                    "changed_bucket_keys": ["after_reset_order"],
                    "runtime_only_blocking_candidate_coverage_status": "complete",
                    "runtime_only_blocking_candidate_coverage_summary": "stale complete summary",
                    "runtime_only_blocking_narrowing_status": "all_runtime_only_blockers_ready",
                    "runtime_only_blocking_narrowing_summary": "stale all-ready summary",
                    "runtime_only_blocking_ready_bucket_keys": ["default_order"],
                    "runtime_only_blocking_ready_bucket_review_lines": [
                        "default_order=default order -> epsilon.md, beta.md, zeta.md [dominant; 3 bundles] (default order already has one dominant representative state)"
                    ],
                    "runtime_only_blocking_ready_bucket_next_actions": [
                        "default_order=default order: carry default order forward on its dominant representative state epsilon.md, beta.md, zeta.md"
                    ],
                    "runtime_only_blocking_unresolved_bucket_keys": ["query_two"],
                    "runtime_only_blocking_unresolved_bucket_review_lines": [
                        "query_two=query-#2 -> aligned importance branch [needs_deeper_review; 2 bundles] (query-#2 still fans out across sibling branches)"
                    ],
                    "runtime_only_blocking_unresolved_bucket_next_actions": [
                        "query_two=query-#2: review the remaining query-#2 branch split before narrowing it"
                    ],
                    "runtime_only_blocking_bucket_count": 3,
                    "runtime_only_blocking_ready_bucket_count": 3,
                    "runtime_only_blocking_unresolved_bucket_count": 0,
                    "runtime_only_blocking_missing_candidate_bucket_count": 0,
                    "runtime_only_blocking_bucket_coverage_lines": [
                        "default_order=stale coverage line"
                    ],
                    "runtime_only_blocking_next_action": "stale next action",
                }
            }
        )

        self.assertIn(
            "- runtime-only blocker narrowing status: runtime_only_blockers_incomplete_candidate_coverage",
            rendered,
        )
        self.assertIn(
            "- runtime-only blocker narrowing summary: some runtime-only seam blockers outside the carried drift already have narrowed-target representatives, some still need more review, and some still lack narrowed-candidate coverage in this report",
            rendered,
        )
        self.assertIn(
            "- runtime-only candidate coverage status: incomplete",
            rendered,
        )
        self.assertIn(
            "- runtime-only candidate coverage summary: some runtime-only seam blockers outside the carried drift still lack narrowed-candidate coverage in this report",
            rendered,
        )
        self.assertIn(
            "- runtime-only blockers missing narrowed-candidate coverage: replay order",
            rendered,
        )
        self.assertIn(
            "- runtime-only missing-candidate bucket keys: replay_order",
            rendered,
        )
        self.assertIn(
            "- runtime-only candidate coverage lines: default_order=default order -> epsilon.md, beta.md, zeta.md [dominant; 3 bundles] (default order already has one dominant representative state), replay_order=replay order (missing narrowed-candidate coverage in this report), and query_two=query-#2 -> aligned importance branch [needs_deeper_review; 2 bundles] (query-#2 still fans out across sibling branches)",
            rendered,
        )
        self.assertIn(
            "- runtime-only narrowing counts: ready=1, unresolved=1, missing-candidate=1",
            rendered,
        )
        self.assertIn(
            "- runtime-only blocker next action: replay_order=replay order: refresh narrowed-candidate status on the next family report and query_two=query-#2: review the remaining query-#2 branch split before narrowing it",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_prefers_line_backed_runtime_only_split_over_stale_key_arrays(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "the family still needs more runtime-only narrowing review before any freeze or runtime move",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["default_order", "replay_order", "query_two"],
                    "changed_bucket_keys": ["after_reset_order"],
                    "runtime_only_blocking_ready_bucket_keys": ["default_order", "replay_order"],
                    "runtime_only_blocking_ready_bucket_review_lines": [
                        "default_order=default order -> epsilon.md, beta.md, zeta.md [dominant; 3 bundles] (default order already has one dominant representative state)",
                        "replay_order=replay order -> beta.md, epsilon.md, zeta.md [dominant; 3 bundles] (stale replay-order representative)",
                    ],
                    "runtime_only_blocking_unresolved_bucket_keys": ["query_two"],
                    "runtime_only_blocking_unresolved_bucket_review_lines": [
                        "query_two=query-#2 -> aligned importance branch [needs_deeper_review; 2 bundles] (query-#2 still fans out across sibling branches)"
                    ],
                    "runtime_only_blocking_missing_candidate_bucket_keys": [],
                    "runtime_only_blocking_bucket_coverage_lines": [
                        "default_order=default order -> epsilon.md, beta.md, zeta.md [dominant; 3 bundles] (default order already has one dominant representative state)",
                        "replay_order=replay order (missing narrowed-candidate coverage in this report)",
                        "query_two=query-#2 -> aligned importance branch [needs_deeper_review; 2 bundles] (query-#2 still fans out across sibling branches)",
                    ],
                }
            }
        )

        self.assertIn(
            "- runtime-only candidate coverage status: incomplete",
            rendered,
        )
        self.assertIn(
            "- runtime-only blockers already represented in narrowed target: default order",
            rendered,
        )
        self.assertIn(
            "- runtime-only ready bucket keys: default_order",
            rendered,
        )
        self.assertIn(
            "- runtime-only blockers missing narrowed-candidate coverage: replay order",
            rendered,
        )
        self.assertIn(
            "- runtime-only missing-candidate bucket keys: replay_order",
            rendered,
        )
        self.assertIn(
            "- runtime-only narrowing counts: ready=1, unresolved=1, missing-candidate=1",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only ready bucket keys: default_order, replay_order",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_prefers_line_backed_blocking_and_changed_bucket_keys_over_stale_top_level_arrays(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "line-backed blocker and drift evidence should override stale stored bucket arrays",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["default_order"],
                    "blocking_bucket_review_lines": [
                        "default_order=default order (shared default-order state still fans out across conflicting query-#2 branches)",
                        "replay_order=replay order (replay order still splits across sibling bundles)",
                        "query_two=query-#2 (2 internally aligned query-#2 states still fan out across split bundles)",
                    ],
                    "changed_bucket_keys": ["default_order"],
                    "exact_changed_bucket_lines": [
                        "after_reset_order=after-reset order (bundle count: 100 -> 101)"
                    ],
                    "runtime_only_blocking_ready_bucket_keys": ["default_order", "replay_order"],
                    "runtime_only_blocking_ready_bucket_review_lines": [
                        "default_order=default order -> epsilon.md, beta.md, zeta.md [dominant; 3 bundles] (default order already has one dominant representative state)",
                        "replay_order=replay order -> beta.md, epsilon.md, zeta.md [dominant; 3 bundles] (stale replay-order representative)",
                    ],
                    "runtime_only_blocking_unresolved_bucket_keys": [],
                    "runtime_only_blocking_bucket_coverage_lines": [
                        "default_order=default order -> epsilon.md, beta.md, zeta.md [dominant; 3 bundles] (default order already has one dominant representative state)",
                        "replay_order=replay order (missing narrowed-candidate coverage in this report)",
                        "query_two=query-#2 -> aligned importance branch [needs_deeper_review; 2 bundles] (query-#2 still fans out across sibling branches)",
                    ],
                    "runtime_only_blocking_bucket_count": 1,
                    "runtime_only_blocking_ready_bucket_count": 2,
                    "runtime_only_blocking_unresolved_bucket_count": 0,
                    "runtime_only_blocking_missing_candidate_bucket_count": 0,
                }
            }
        )

        self.assertIn(
            "- changed buckets: after_reset_order",
            rendered,
        )
        self.assertNotIn(
            "- changed buckets: default_order",
            rendered,
        )
        self.assertIn(
            "- runtime blocking buckets: default order, replay order, query-#2",
            rendered,
        )
        self.assertIn(
            "- runtime blocking bucket keys: default_order, replay_order, query_two",
            rendered,
        )
        self.assertIn(
            "- changed/runtime relation: disjoint",
            rendered,
        )
        self.assertIn(
            "- runtime blockers outside narrowed drift: default order, replay order, query-#2",
            rendered,
        )
        self.assertIn(
            "- runtime-only blocking bucket keys: default_order, replay_order, query_two",
            rendered,
        )
        self.assertIn(
            "- runtime-only blockers already represented in narrowed target: default order",
            rendered,
        )
        self.assertIn(
            "- runtime-only blockers missing narrowed-candidate coverage: replay order",
            rendered,
        )
        self.assertIn(
            "- runtime-only blockers still unresolved in narrowing: query-#2",
            rendered,
        )
        self.assertIn(
            "- changed/runtime counts: changed=1, shared=0, freeze-only=1, runtime-only=3",
            rendered,
        )
        self.assertIn(
            "- runtime-only narrowing counts: ready=1, unresolved=1, missing-candidate=1",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only ready bucket keys: default_order, replay_order",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_filters_stale_runtime_only_next_action_arrays_from_line_backed_split(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "line-backed narrowing evidence should override stale next-action arrays too",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["default_order", "replay_order", "query_two"],
                    "changed_bucket_keys": ["after_reset_order"],
                    "runtime_only_blocking_ready_bucket_next_actions": [
                        "default_order=default order: carry default order forward on its dominant representative state epsilon.md, beta.md, zeta.md",
                        "replay_order=replay order: stale replay-order ready action should disappear",
                    ],
                    "runtime_only_blocking_unresolved_bucket_next_actions": [
                        "query_two=query-#2: review the remaining query-#2 branch split before narrowing it",
                        "replay_order=replay order: stale replay-order unresolved action should disappear",
                    ],
                    "runtime_only_blocking_bucket_coverage_lines": [
                        "default_order=default order -> epsilon.md, beta.md, zeta.md [dominant; 3 bundles] (default order already has one dominant representative state)",
                        "replay_order=replay order (missing narrowed-candidate coverage in this report)",
                        "query_two=query-#2 -> aligned importance branch [needs_deeper_review; 2 bundles] (query-#2 still fans out across sibling branches)",
                    ],
                }
            }
        )

        self.assertIn(
            "- runtime-only ready bucket next actions: default_order=default order: carry default order forward on its dominant representative state epsilon.md, beta.md, zeta.md",
            rendered,
        )
        self.assertNotIn(
            "stale replay-order ready action should disappear",
            rendered,
        )
        self.assertIn(
            "- runtime-only unresolved bucket next actions: query_two=query-#2: review the remaining query-#2 branch split before narrowing it",
            rendered,
        )
        self.assertNotIn(
            "stale replay-order unresolved action should disappear",
            rendered,
        )
        self.assertIn(
            "- runtime-only missing-candidate next actions: replay_order=replay order: refresh narrowed-candidate status on the next family report",
            rendered,
        )
        self.assertIn(
            "- runtime-only blocker next action: replay_order=replay order: refresh narrowed-candidate status on the next family report and query_two=query-#2: review the remaining query-#2 branch split before narrowing it",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_drops_stale_shared_review_lines_when_line_backed_overlap_is_empty(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "line-backed drift and blocker evidence should be allowed to empty the shared side entirely",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["default_order"],
                    "blocking_bucket_review_lines": [
                        "default_order=default order (live blocker review line)",
                    ],
                    "changed_bucket_keys": ["default_order"],
                    "exact_changed_bucket_lines": [
                        "after_reset_order=after-reset order (live drift review line)",
                    ],
                    "runtime_blocking_changed_bucket_review_lines": [
                        "default_order=stale shared review line should disappear",
                    ],
                }
            }
        )

        self.assertIn("- changed/runtime relation: disjoint", rendered)
        self.assertNotIn(
            "stale shared review line should disappear",
            rendered,
        )
        self.assertNotIn(
            "- shared changed/runtime review lines:",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_falls_back_to_exact_changed_lines_for_shared_review_when_blocker_lines_are_missing(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "shared overlap should still stay visible when only the drift side carries the live line-backed review text",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["default_order"],
                    "changed_bucket_keys": ["default_order"],
                    "exact_changed_bucket_lines": [
                        "default_order=default order (live drift review line should backfill the shared side)"
                    ],
                    "runtime_blocking_changed_bucket_review_lines": [
                        "default_order=stale shared review line should disappear when the exact drift line is available"
                    ],
                }
            }
        )

        self.assertIn("- changed/runtime relation: identical", rendered)
        self.assertIn(
            "- shared changed/runtime review lines: default_order=default order (live drift review line should backfill the shared side)",
            rendered,
        )
        self.assertNotIn(
            "stale shared review line should disappear when the exact drift line is available",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_drops_stale_runtime_only_review_lines_when_line_backed_side_is_empty(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "line-backed overlap evidence should be allowed to empty the runtime-only side entirely",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["default_order"],
                    "blocking_bucket_review_lines": [
                        "default_order=default order (live blocker review line)",
                    ],
                    "changed_bucket_keys": ["default_order"],
                    "exact_changed_bucket_lines": [
                        "default_order=default order (live drift review line)",
                    ],
                    "runtime_only_blocking_bucket_review_lines": [
                        "default_order=stale runtime-only review line should disappear",
                    ],
                }
            }
        )

        self.assertIn("- changed/runtime relation: identical", rendered)
        self.assertNotIn(
            "stale runtime-only review line should disappear",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only blocker review lines:",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_drops_stale_runtime_only_ready_review_lines_when_line_backed_coverage_has_no_ready_side(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "line-backed coverage evidence should be allowed to empty the ready side entirely",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["replay_order", "query_two"],
                    "changed_bucket_keys": ["after_reset_order"],
                    "runtime_only_blocking_ready_bucket_review_lines": [
                        "replay_order=stale ready review line should disappear when no ready blockers remain",
                    ],
                    "runtime_only_blocking_unresolved_bucket_review_lines": [
                        "query_two=stale unresolved review line should be replaced by live coverage evidence",
                    ],
                    "runtime_only_blocking_bucket_coverage_lines": [
                        "replay_order=replay order (missing narrowed-candidate coverage in this report)",
                        "query_two=query-#2 -> aligned importance branch [needs_deeper_review; 2 bundles] (query-#2 still fans out across sibling branches)",
                    ],
                }
            }
        )

        self.assertNotIn(
            "stale ready review line should disappear when no ready blockers remain",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only ready bucket review lines:",
            rendered,
        )
        self.assertIn(
            "- runtime-only unresolved bucket review lines: query_two=query-#2 -> aligned importance branch [needs_deeper_review; 2 bundles] (query-#2 still fans out across sibling branches)",
            rendered,
        )
        self.assertNotIn(
            "stale unresolved review line should be replaced by live coverage evidence",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_drops_stale_runtime_only_next_actions_when_line_backed_side_is_empty(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "line-backed narrowing evidence should be allowed to empty one side entirely",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["replay_order", "query_two"],
                    "changed_bucket_keys": ["after_reset_order"],
                    "runtime_only_blocking_ready_bucket_next_actions": [
                        "replay_order=replay order: stale replay-order ready action should disappear when no ready blockers remain"
                    ],
                    "runtime_only_blocking_unresolved_bucket_next_actions": [
                        "query_two=query-#2: review the remaining query-#2 branch split before narrowing it"
                    ],
                    "runtime_only_blocking_bucket_coverage_lines": [
                        "replay_order=replay order (missing narrowed-candidate coverage in this report)",
                        "query_two=query-#2 -> aligned importance branch [needs_deeper_review; 2 bundles] (query-#2 still fans out across sibling branches)",
                    ],
                }
            }
        )

        self.assertNotIn(
            "stale replay-order ready action should disappear when no ready blockers remain",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only ready bucket next actions:",
            rendered,
        )
        self.assertIn(
            "- runtime-only unresolved bucket next actions: query_two=query-#2: review the remaining query-#2 branch split before narrowing it",
            rendered,
        )
        self.assertIn(
            "- runtime-only missing-candidate next actions: replay_order=replay order: refresh narrowed-candidate status on the next family report",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_drops_stale_runtime_only_next_actions_when_overlap_empties_runtime_only_side_without_coverage_lines(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "overlap-derived empty runtime-only side should also clear stale key-array-only next actions",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["default_order"],
                    "blocking_bucket_review_lines": [
                        "default_order=default order (live blocker review line)",
                    ],
                    "changed_bucket_keys": ["default_order"],
                    "exact_changed_bucket_lines": [
                        "default_order=default order (live drift review line)",
                    ],
                    "runtime_only_blocking_ready_bucket_keys": ["default_order"],
                    "runtime_only_blocking_ready_bucket_next_actions": [
                        "default_order=default order: stale ready action should disappear when the overlap empties the runtime-only side"
                    ],
                    "runtime_only_blocking_unresolved_bucket_keys": ["default_order"],
                    "runtime_only_blocking_unresolved_bucket_next_actions": [
                        "default_order=default order: stale unresolved action should disappear when the overlap empties the runtime-only side"
                    ],
                }
            }
        )

        self.assertIn("- changed/runtime relation: identical", rendered)
        self.assertIn(
            "- runtime-only blocker narrowing status: no_runtime_only_blockers",
            rendered,
        )
        self.assertIn(
            "- runtime-only blocker next action: no separate runtime-only narrowing move is needed outside the carried contract drift",
            rendered,
        )
        self.assertNotIn(
            "stale ready action should disappear when the overlap empties the runtime-only side",
            rendered,
        )
        self.assertNotIn(
            "stale unresolved action should disappear when the overlap empties the runtime-only side",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only ready bucket next actions:",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only unresolved bucket next actions:",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reuses_stored_runtime_only_review_lines_when_top_level_blockers_are_key_array_only(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "stored runtime-only review lines should survive key-array-only reports when line-backed blocker evidence is absent",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["replay_order", "query_two"],
                    "changed_bucket_keys": ["after_reset_order"],
                    "runtime_only_blocking_bucket_review_lines": [
                        "replay_order=replay order (stored runtime-only replay blocker)",
                        "query_two=query-#2 (stored runtime-only query-two blocker)",
                    ],
                    "runtime_only_blocking_ready_bucket_keys": ["query_two"],
                    "runtime_only_blocking_ready_bucket_review_lines": [
                        "query_two=query-#2 -> aligned importance branch [dominant; 2 bundles] (stored query-two narrowed representative)",
                    ],
                    "runtime_only_blocking_unresolved_bucket_keys": ["replay_order"],
                    "runtime_only_blocking_unresolved_bucket_review_lines": [
                        "replay_order=replay order -> beta.md, epsilon.md, zeta.md [needs_deeper_review; 2 bundles] (stored replay-order narrowed candidate)",
                    ],
                    "runtime_only_blocking_bucket_coverage_lines": [
                        "replay_order=replay order -> beta.md, epsilon.md, zeta.md [needs_deeper_review; 2 bundles] (stored replay-order narrowed candidate)",
                        "query_two=query-#2 -> aligned importance branch [dominant; 2 bundles] (stored query-two narrowed representative)",
                    ],
                    "runtime_only_blocking_ready_bucket_next_actions": [
                        "query_two=query-#2: carry the dominant query-#2 branch forward",
                    ],
                    "runtime_only_blocking_unresolved_bucket_next_actions": [
                        "replay_order=replay order: review the remaining replay-order branch split before narrowing it",
                    ],
                }
            }
        )

        self.assertIn(
            "- runtime-only blocker review lines: replay_order=replay order (stored runtime-only replay blocker) and query_two=query-#2 (stored runtime-only query-two blocker)",
            rendered,
        )
        self.assertIn(
            "- runtime-only ready bucket review lines: query_two=query-#2 -> aligned importance branch [dominant; 2 bundles] (stored query-two narrowed representative)",
            rendered,
        )
        self.assertIn(
            "- runtime-only unresolved bucket review lines: replay_order=replay order -> beta.md, epsilon.md, zeta.md [needs_deeper_review; 2 bundles] (stored replay-order narrowed candidate)",
            rendered,
        )
        self.assertIn(
            "- runtime-only candidate coverage status: complete",
            rendered,
        )
        self.assertIn(
            "- runtime-only blocker narrowing status: runtime_only_blockers_mixed_readiness",
            rendered,
        )
        self.assertIn(
            "- runtime-only blocker next action: replay_order=replay order: review the remaining replay-order branch split before narrowing it",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_drops_stale_runtime_only_review_lines_when_overlap_empties_runtime_only_side_without_coverage_lines(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "overlap-derived empty runtime-only side should also clear stale key-array-only review lines",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["default_order"],
                    "blocking_bucket_review_lines": [
                        "default_order=default order (live blocker review line)",
                    ],
                    "changed_bucket_keys": ["default_order"],
                    "exact_changed_bucket_lines": [
                        "default_order=default order (live drift review line)",
                    ],
                    "runtime_only_blocking_ready_bucket_keys": ["default_order"],
                    "runtime_only_blocking_ready_bucket_review_lines": [
                        "default_order=default order: stale ready review line should disappear when the overlap empties the runtime-only side"
                    ],
                    "runtime_only_blocking_unresolved_bucket_keys": ["default_order"],
                    "runtime_only_blocking_unresolved_bucket_review_lines": [
                        "default_order=default order: stale unresolved review line should disappear when the overlap empties the runtime-only side"
                    ],
                }
            }
        )

        self.assertIn("- changed/runtime relation: identical", rendered)
        self.assertIn(
            "- runtime-only blocker narrowing status: no_runtime_only_blockers",
            rendered,
        )
        self.assertNotIn(
            "stale ready review line should disappear when the overlap empties the runtime-only side",
            rendered,
        )
        self.assertNotIn(
            "stale unresolved review line should disappear when the overlap empties the runtime-only side",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only ready bucket review lines:",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only unresolved bucket review lines:",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_filters_stale_runtime_only_review_line_arrays_without_coverage_lines(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "stored key-array narrowing evidence should also filter stale review lines when no coverage lines were carried",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["default_order", "replay_order", "query_two"],
                    "changed_bucket_keys": ["after_reset_order"],
                    "runtime_only_blocking_ready_bucket_keys": ["default_order", "replay_order"],
                    "runtime_only_blocking_ready_bucket_review_lines": [
                        "default_order=default order -> epsilon.md, beta.md, zeta.md [dominant; 3 bundles] (default order already has one dominant representative state)",
                        "replay_order=replay order -> beta.md, epsilon.md, zeta.md [dominant; 2 bundles] (replay order should stay on the ready side)",
                    ],
                    "runtime_only_blocking_unresolved_bucket_keys": ["query_two", "replay_order"],
                    "runtime_only_blocking_unresolved_bucket_review_lines": [
                        "query_two=query-#2 -> aligned importance branch [needs_deeper_review; 2 bundles] (query-#2 still fans out across sibling branches)",
                        "replay_order=replay order -> stale replay-order unresolved review line should disappear after the ready/unresolved split is re-applied",
                    ],
                }
            }
        )

        self.assertIn(
            "- runtime-only ready bucket review lines: default_order=default order -> epsilon.md, beta.md, zeta.md [dominant; 3 bundles] (default order already has one dominant representative state) and replay_order=replay order -> beta.md, epsilon.md, zeta.md [dominant; 2 bundles] (replay order should stay on the ready side)",
            rendered,
        )
        self.assertIn(
            "- runtime-only unresolved bucket review lines: query_two=query-#2 -> aligned importance branch [needs_deeper_review; 2 bundles] (query-#2 still fans out across sibling branches)",
            rendered,
        )
        self.assertNotIn(
            "stale replay-order unresolved review line should disappear after the ready/unresolved split is re-applied",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_filters_stale_shared_review_lines_from_key_arrays_without_overlap_lines(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "stored key arrays should still filter stale shared review lines when no live overlap lines were carried",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["default_order", "query_two"],
                    "changed_bucket_keys": ["default_order", "after_reset_order"],
                    "runtime_blocking_changed_bucket_review_lines": [
                        "default_order=default order (shared default-order line should stay)",
                        "query_two=query-#2 (stale shared query-#2 line should disappear after the key-array overlap is re-applied)",
                    ],
                }
            }
        )

        self.assertIn(
            "- shared changed/runtime review lines: default_order=default order (shared default-order line should stay)",
            rendered,
        )
        self.assertNotIn(
            "stale shared query-#2 line should disappear after the key-array overlap is re-applied",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_blends_partial_live_shared_review_lines_with_stored_overlap_lines(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "partial live shared overlap lines should backfill the remaining current buckets from stored overlap lines",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["default_order", "query_two"],
                    "changed_bucket_details": [
                        {"bucket_key": "default_order"},
                        {"bucket_key": "query_two"},
                        {"bucket_key": "after_reset_order"},
                    ],
                    "exact_changed_bucket_lines": [
                        "default_order=default order (live shared default-order line should stay)",
                    ],
                    "runtime_blocking_changed_bucket_review_lines": [
                        "default_order=default order (stale default-order shared line should be replaced by the live drift line)",
                        "query_two=query-#2 (stored shared query-#2 line should backfill the missing live overlap line)",
                    ],
                }
            }
        )

        self.assertIn(
            "- shared changed/runtime review lines: default_order=default order (live shared default-order line should stay) and query_two=query-#2 (stored shared query-#2 line should backfill the missing live overlap line)",
            rendered,
        )
        self.assertNotIn(
            "stale default-order shared line should be replaced by the live drift line",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_filters_stale_runtime_only_blocker_review_lines_from_key_arrays_without_overlap_lines(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "stored key arrays should still filter stale runtime-only blocker review lines when no live overlap lines were carried",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["default_order", "replay_order", "query_two"],
                    "changed_bucket_keys": ["default_order", "after_reset_order"],
                    "runtime_only_blocking_bucket_review_lines": [
                        "replay_order=replay order (live replay-order runtime-only line should stay)",
                        "query_two=query-#2 (live query-#2 runtime-only line should stay)",
                        "default_order=default order (stale default-order runtime-only line should disappear after the key-array split is re-applied)",
                    ],
                }
            }
        )

        self.assertIn(
            "- runtime-only blocker review lines: replay_order=replay order (live replay-order runtime-only line should stay) and query_two=query-#2 (live query-#2 runtime-only line should stay)",
            rendered,
        )
        self.assertNotIn(
            "stale default-order runtime-only line should disappear after the key-array split is re-applied",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_keeps_stored_runtime_only_review_lines_when_only_exact_changed_lines_are_live(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "exact changed lines alone should not erase stored runtime-only blocker review lines when the blocker side is still key-array-only",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["default_order", "replay_order", "query_two"],
                    "changed_bucket_keys": ["default_order"],
                    "exact_changed_bucket_lines": [
                        "default_order=default order (live drift review line should stay on the shared side only)",
                    ],
                    "runtime_only_blocking_bucket_review_lines": [
                        "replay_order=replay order (stored replay-order runtime-only line should stay)",
                        "query_two=query-#2 (stored query-#2 runtime-only line should stay)",
                    ],
                }
            }
        )

        self.assertIn(
            "- runtime-only blocker review lines: replay_order=replay order (stored replay-order runtime-only line should stay) and query_two=query-#2 (stored query-#2 runtime-only line should stay)",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only blocker review lines: default_order=",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_does_not_invent_missing_coverage_lines_from_key_array_only_ready_unresolved_split(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "stored ready/unresolved key arrays without carried review lines should stay coverage-complete without inventing missing-candidate lines",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["replay_order", "query_two"],
                    "changed_bucket_keys": ["after_reset_order"],
                    "runtime_only_blocking_ready_bucket_keys": ["replay_order"],
                    "runtime_only_blocking_unresolved_bucket_keys": ["query_two"],
                }
            }
        )

        self.assertIn(
            "- runtime-only candidate coverage status: complete",
            rendered,
        )
        self.assertIn(
            "- runtime-only candidate coverage summary: every runtime-only seam blocker outside the carried drift has narrowed-candidate coverage in this report",
            rendered,
        )
        self.assertIn(
            "- runtime-only ready bucket keys: replay_order",
            rendered,
        )
        self.assertIn(
            "- runtime-only unresolved bucket keys: query_two",
            rendered,
        )
        self.assertIn(
            "- runtime-only narrowing counts: ready=1, unresolved=1, missing-candidate=0",
            rendered,
        )
        self.assertNotIn(
            "missing narrowed-candidate coverage in this report",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only candidate coverage lines:",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only blockers missing narrowed-candidate coverage:",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only missing-candidate bucket keys:",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_drops_partial_key_array_only_runtime_only_candidate_status_as_unavailable(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "stored key arrays without carried review lines should not invent missing candidate status for unmentioned runtime-only blockers",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["default_order", "replay_order", "query_two"],
                    "changed_bucket_keys": ["after_reset_order"],
                    "runtime_only_blocking_ready_bucket_keys": ["replay_order"],
                }
            }
        )

        self.assertIn(
            "- runtime-only blocker narrowing status: candidate_status_unavailable",
            rendered,
        )
        self.assertIn(
            "- runtime-only candidate coverage status: candidate_status_unavailable",
            rendered,
        )
        self.assertIn(
            "- runtime-only blocker next action: refresh narrowed-candidate status for the runtime-only seam blockers on the next family report",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only ready bucket keys:",
            rendered,
        )
        self.assertNotIn(
            "missing narrowed-candidate coverage in this report",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only candidate coverage lines:",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only blockers missing narrowed-candidate coverage:",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only missing-candidate bucket keys:",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_blends_partial_line_backed_runtime_only_candidate_status_with_complete_key_arrays(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "partial line-backed candidate evidence should still be able to reuse a complete stored key-array split for the remaining runtime-only blockers",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["default_order", "replay_order", "query_two"],
                    "changed_bucket_keys": ["default_order"],
                    "runtime_only_blocking_ready_bucket_review_lines": [
                        "replay_order=replay order -> dominant replay branch [dominant; 1 bundle] (replay order already has a stable narrowed target)"
                    ],
                    "runtime_only_blocking_ready_bucket_keys": ["replay_order"],
                    "runtime_only_blocking_unresolved_bucket_keys": ["query_two"],
                    "runtime_only_blocking_unresolved_bucket_review_lines": [
                        "query_two=query-#2 -> aligned importance branch [needs_deeper_review; 2 bundles] (query-#2 still fans out across sibling branches)"
                    ],
                }
            }
        )

        self.assertIn(
            "- runtime-only candidate coverage status: complete",
            rendered,
        )
        self.assertIn(
            "- runtime-only blocker narrowing status: runtime_only_blockers_mixed_readiness",
            rendered,
        )
        self.assertIn(
            "- runtime-only ready bucket keys: replay_order",
            rendered,
        )
        self.assertIn(
            "- runtime-only unresolved bucket keys: query_two",
            rendered,
        )
        self.assertIn(
            "replay_order=replay order -> dominant replay branch [dominant; 1 bundle] (replay order already has a stable narrowed target)",
            rendered,
        )
        self.assertIn(
            "query_two=query-#2 -> aligned importance branch [needs_deeper_review; 2 bundles] (query-#2 still fans out across sibling branches)",
            rendered,
        )
        self.assertNotIn(
            "candidate_status_unavailable",
            rendered,
        )
        self.assertNotIn(
            "missing narrowed-candidate coverage in this report",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only missing-candidate bucket keys:",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_blends_partial_line_backed_runtime_only_candidate_status_with_carried_bucket_candidates(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "partial line-backed candidate evidence should still reuse carried bucket candidates when older key arrays were not preserved",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["default_order", "replay_order", "query_two"],
                    "changed_bucket_keys": ["default_order"],
                    "runtime_only_blocking_ready_bucket_review_lines": [
                        "replay_order=replay order -> dominant replay branch [dominant; 1 bundle] (replay order already has a stable narrowed target)"
                    ],
                    "bucket_candidates": [
                        {
                            "bucket_key": "replay_order",
                            "bucket_label": "replay order",
                            "status": "dominant",
                            "state_label_preview": "dominant replay branch",
                            "bundle_count": 1,
                            "summary": "replay order already has a stable narrowed target",
                            "next_action": "carry replay order forward on its dominant representative state dominant replay branch",
                        },
                        {
                            "bucket_key": "query_two",
                            "bucket_label": "query-#2",
                            "status": "needs_deeper_review",
                            "state_label_preview": "aligned importance branch",
                            "bundle_count": 2,
                            "summary": "query-#2 still fans out across sibling branches",
                            "next_action": "review the remaining query-#2 branch split before narrowing it",
                        },
                    ],
                }
            }
        )

        self.assertIn(
            "- runtime-only candidate coverage status: complete",
            rendered,
        )
        self.assertIn(
            "- runtime-only blocker narrowing status: runtime_only_blockers_mixed_readiness",
            rendered,
        )
        self.assertIn(
            "- runtime-only ready bucket keys: replay_order",
            rendered,
        )
        self.assertIn(
            "- runtime-only unresolved bucket keys: query_two",
            rendered,
        )
        self.assertIn(
            "- runtime-only unresolved bucket review lines: query_two=query-#2 -> aligned importance branch [needs_deeper_review; 2 bundles] (query-#2 still fans out across sibling branches)",
            rendered,
        )
        self.assertIn(
            "- runtime-only unresolved bucket next actions: query_two=query-#2: review the remaining query-#2 branch split before narrowing it",
            rendered,
        )
        self.assertNotIn(
            "candidate_status_unavailable",
            rendered,
        )
        self.assertNotIn(
            "missing narrowed-candidate coverage in this report",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_blends_partial_line_backed_runtime_only_candidate_status_with_union_complete_key_arrays(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "partial line-backed candidate evidence should stay usable when the carried key arrays cover the remaining runtime-only blockers",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["default_order", "replay_order", "query_two"],
                    "changed_bucket_keys": ["after_reset_order"],
                    "runtime_only_blocking_ready_bucket_review_lines": [
                        "replay_order=replay order -> dominant replay branch [dominant; 1 bundle] (replay order already has a stable narrowed target)"
                    ],
                    "runtime_only_blocking_ready_bucket_keys": ["replay_order"],
                    "runtime_only_blocking_unresolved_bucket_keys": ["default_order", "query_two"],
                }
            }
        )

        self.assertIn(
            "- runtime-only candidate coverage status: complete",
            rendered,
        )
        self.assertIn(
            "- runtime-only blocker narrowing status: runtime_only_blockers_mixed_readiness",
            rendered,
        )
        self.assertIn(
            "- runtime-only ready bucket keys: replay_order",
            rendered,
        )
        self.assertIn(
            "- runtime-only unresolved bucket keys: default_order, query_two",
            rendered,
        )
        self.assertNotIn(
            "candidate_status_unavailable",
            rendered,
        )
        self.assertNotIn(
            "missing narrowed-candidate coverage in this report",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only missing-candidate bucket keys:",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_drops_partial_line_backed_runtime_only_candidate_status_as_unavailable_when_combined_coverage_is_incomplete(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "partial line-backed candidate evidence should not invent missing coverage for the runtime-only blockers that were never carried",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["default_order", "replay_order", "query_two"],
                    "changed_bucket_keys": ["after_reset_order"],
                    "runtime_only_blocking_ready_bucket_review_lines": [
                        "replay_order=replay order -> dominant replay branch [dominant; 1 bundle] (replay order already has a stable narrowed target)"
                    ],
                    "runtime_only_blocking_ready_bucket_keys": ["replay_order"],
                }
            }
        )

        self.assertIn(
            "- runtime-only blocker narrowing status: candidate_status_unavailable",
            rendered,
        )
        self.assertIn(
            "- runtime-only candidate coverage status: candidate_status_unavailable",
            rendered,
        )
        self.assertIn(
            "- runtime-only blocker next action: refresh narrowed-candidate status for the runtime-only seam blockers on the next family report",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only ready bucket keys:",
            rendered,
        )
        self.assertNotIn(
            "replay order already has a stable narrowed target",
            rendered,
        )
        self.assertNotIn(
            "missing narrowed-candidate coverage in this report",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only candidate coverage lines:",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only missing-candidate bucket keys:",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_drops_stale_runtime_only_missing_candidate_fields_when_line_backed_side_is_empty(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "line-backed overlap evidence should be allowed to empty the runtime-only side including stale missing-candidate carry fields",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["default_order"],
                    "blocking_bucket_review_lines": [
                        "default_order=default order (live blocker review line)",
                    ],
                    "changed_bucket_keys": ["default_order"],
                    "exact_changed_bucket_lines": [
                        "default_order=default order (live drift review line)",
                    ],
                    "runtime_only_blocking_missing_candidate_bucket_keys": ["default_order"],
                    "runtime_only_blocking_missing_candidate_bucket_labels": ["default order"],
                    "runtime_only_blocking_missing_candidate_bucket_review_lines": [
                        "default_order=stale missing-candidate review line should disappear when no runtime-only blockers remain",
                    ],
                    "runtime_only_blocking_missing_candidate_bucket_next_actions": [
                        "default_order=default order: stale missing-candidate action should disappear when no runtime-only blockers remain",
                    ],
                    "runtime_only_blocking_missing_candidate_bucket_count": 1,
                    "runtime_only_blocking_bucket_count": 1,
                    "runtime_only_blocking_bucket_coverage_lines": [
                        "default_order=stale coverage line should disappear when no runtime-only blockers remain",
                    ],
                }
            }
        )

        self.assertIn("- changed/runtime relation: identical", rendered)
        self.assertIn(
            "- runtime-only blocker narrowing status: no_runtime_only_blockers",
            rendered,
        )
        self.assertIn(
            "- runtime-only candidate coverage status: no_runtime_only_blockers",
            rendered,
        )
        self.assertIn(
            "- runtime-only blocker next action: no separate runtime-only narrowing move is needed outside the carried contract drift",
            rendered,
        )
        self.assertNotIn(
            "stale missing-candidate review line should disappear when no runtime-only blockers remain",
            rendered,
        )
        self.assertNotIn(
            "stale missing-candidate action should disappear when no runtime-only blockers remain",
            rendered,
        )
        self.assertNotIn(
            "stale coverage line should disappear when no runtime-only blockers remain",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only blockers missing narrowed-candidate coverage:",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only missing-candidate bucket keys:",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only missing-candidate bucket review lines:",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only candidate coverage lines:",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only missing-candidate next actions:",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only narrowing counts:",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_treats_statusless_runtime_only_coverage_lines_as_unresolved_not_missing(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "statusless live coverage should stay on the unresolved side instead of being downgraded into missing coverage",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["replay_order", "query_two"],
                    "changed_bucket_keys": ["after_reset_order"],
                    "runtime_only_blocking_bucket_coverage_lines": [
                        "replay_order=replay order (live carried coverage line without candidate status)",
                        "query_two=query-#2 -> aligned importance branch [needs_deeper_review; 2 bundles] (query-#2 still fans out across sibling branches)",
                    ],
                }
            }
        )

        self.assertIn(
            "- runtime-only blocker narrowing status: runtime_only_blockers_unresolved",
            rendered,
        )
        self.assertIn(
            "- runtime-only candidate coverage status: complete",
            rendered,
        )
        self.assertIn(
            "- runtime-only unresolved bucket keys: replay_order, query_two",
            rendered,
        )
        self.assertIn(
            "- runtime-only unresolved bucket review lines: replay_order=replay order (carried narrowed-candidate coverage says this runtime-only blocker still needs more narrowed-target review, but the detailed review line is unavailable in this report) and query_two=query-#2 -> aligned importance branch [needs_deeper_review; 2 bundles] (query-#2 still fans out across sibling branches)",
            rendered,
        )
        self.assertIn(
            "- runtime-only candidate coverage lines: replay_order=replay order (carried narrowed-candidate coverage says this runtime-only blocker still needs more narrowed-target review, but the detailed review line is unavailable in this report) and query_two=query-#2 -> aligned importance branch [needs_deeper_review; 2 bundles] (query-#2 still fans out across sibling branches)",
            rendered,
        )
        self.assertIn(
            "- runtime-only unresolved bucket next actions: replay_order=replay order: review the remaining replay order branch fanout before narrowing this seam and query_two=query-#2: review the remaining query-#2 branch fanout before narrowing this seam",
            rendered,
        )
        self.assertIn(
            "- runtime-only blocker next action: replay_order=replay order: review the remaining replay order branch fanout before narrowing this seam and query_two=query-#2: review the remaining query-#2 branch fanout before narrowing this seam",
            rendered,
        )
        self.assertNotIn(
            "live carried coverage line without candidate status",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only blockers missing narrowed-candidate coverage:",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only missing-candidate bucket keys:",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only missing-candidate next actions:",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_preserves_stored_ready_runtime_only_candidate_when_coverage_line_is_statusless(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "statusless carried coverage should not downgrade a stored ready runtime-only blocker",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["replay_order", "query_two"],
                    "changed_bucket_keys": ["after_reset_order"],
                    "runtime_only_blocking_bucket_coverage_lines": [
                        "replay_order=replay order (live carried coverage line without candidate status)",
                        "query_two=query-#2 -> aligned importance branch [needs_deeper_review; 2 bundles] (query-#2 still fans out across sibling branches)",
                    ],
                    "runtime_only_blocking_ready_bucket_keys": ["replay_order"],
                    "runtime_only_blocking_ready_bucket_review_lines": [
                        "replay_order=replay order -> beta.md, epsilon.md, zeta.md [dominant; 3 bundles] (replay order already has one dominant representative state)"
                    ],
                }
            }
        )

        self.assertIn(
            "- runtime-only blocker narrowing status: runtime_only_blockers_mixed_readiness",
            rendered,
        )
        self.assertIn(
            "- runtime-only candidate coverage status: complete",
            rendered,
        )
        self.assertIn(
            "- runtime-only ready bucket keys: replay_order",
            rendered,
        )
        self.assertIn(
            "- runtime-only unresolved bucket keys: query_two",
            rendered,
        )
        self.assertIn(
            "- runtime-only ready bucket review lines: replay_order=replay order -> beta.md, epsilon.md, zeta.md [dominant; 3 bundles] (replay order already has one dominant representative state)",
            rendered,
        )
        self.assertIn(
            "- runtime-only candidate coverage lines: replay_order=replay order -> beta.md, epsilon.md, zeta.md [dominant; 3 bundles] (replay order already has one dominant representative state) and query_two=query-#2 -> aligned importance branch [needs_deeper_review; 2 bundles] (query-#2 still fans out across sibling branches)",
            rendered,
        )
        self.assertNotIn(
            "live carried coverage line without candidate status",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_infers_ready_runtime_only_candidate_when_statusless_coverage_only_has_key_carry(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "statusless carried coverage should still surface an explicit ready classification when only the key-level carry survives",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["replay_order", "query_two"],
                    "changed_bucket_keys": ["after_reset_order"],
                    "runtime_only_blocking_bucket_coverage_lines": [
                        "replay_order=replay order (live carried coverage line without candidate status)",
                        "query_two=query-#2 -> aligned importance branch [needs_deeper_review; 2 bundles] (query-#2 still fans out across sibling branches)",
                    ],
                    "runtime_only_blocking_ready_bucket_keys": ["replay_order"],
                }
            }
        )

        self.assertIn(
            "- runtime-only blocker narrowing status: runtime_only_blockers_mixed_readiness",
            rendered,
        )
        self.assertIn(
            "- runtime-only ready bucket keys: replay_order",
            rendered,
        )
        self.assertIn(
            "- runtime-only ready bucket review lines: replay_order=replay order (carried narrowed-candidate coverage says this runtime-only blocker is already represented in the narrowed target, but the detailed representative review line is unavailable in this report)",
            rendered,
        )
        self.assertIn(
            "- runtime-only candidate coverage lines: replay_order=replay order (carried narrowed-candidate coverage says this runtime-only blocker is already represented in the narrowed target, but the detailed representative review line is unavailable in this report) and query_two=query-#2 -> aligned importance branch [needs_deeper_review; 2 bundles] (query-#2 still fans out across sibling branches)",
            rendered,
        )
        self.assertNotIn(
            "live carried coverage line without candidate status",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_drops_statusless_runtime_only_candidate_status_to_unavailable_when_key_only_carry_conflicts(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "statusless carried coverage should not pick a side when ready and unresolved key-only carry conflict",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["replay_order", "query_two"],
                    "changed_bucket_keys": ["after_reset_order"],
                    "runtime_only_blocking_bucket_coverage_lines": [
                        "replay_order=replay order (live carried coverage line without candidate status)",
                        "query_two=query-#2 -> aligned importance branch [needs_deeper_review; 2 bundles] (query-#2 still fans out across sibling branches)",
                    ],
                    "runtime_only_blocking_ready_bucket_keys": ["replay_order"],
                    "runtime_only_blocking_unresolved_bucket_keys": ["replay_order"],
                }
            }
        )

        self.assertIn(
            "- runtime-only blocker narrowing status: candidate_status_unavailable",
            rendered,
        )
        self.assertIn(
            "- runtime-only candidate coverage status: candidate_status_unavailable",
            rendered,
        )
        self.assertIn(
            "- runtime-only blocker next action: refresh a non-statusless narrowed-candidate review line for the conflicting runtime-only seam blockers on the next family report",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only ready bucket keys:",
            rendered,
        )
        self.assertNotIn(
            "- runtime-only unresolved bucket keys:",
            rendered,
        )
        self.assertNotIn(
            "live carried coverage line without candidate status",
            rendered,
        )
        self.assertNotIn(
            "already represented in the narrowed target",
            rendered,
        )
        self.assertNotIn(
            "still needs more narrowed-target review",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_freeze_vs_runtime_overlap_between_changed_and_runtime_blocking_buckets(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "carried drift and sibling fanout still block the next move",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": ["default_order", "query_two"],
                    "blocking_bucket_labels": ["default order", "query-#2"],
                    "changed_bucket_keys": ["default_order", "later_query_drift", "query_two"],
                    "changed_runtime_overlap_status": "partial_overlap",
                    "changed_runtime_overlap_summary": "some carried drift buckets still block runtime retarget, while others belong only to freeze review or only to runtime review",
                    "runtime_blocking_changed_bucket_keys": ["default_order", "query_two"],
                    "runtime_blocking_changed_bucket_labels": ["default order", "query-#2"],
                    "runtime_blocking_changed_bucket_review_lines": [
                        "default_order=default order (shared default-order state still fans out across conflicting query-#2 branches)",
                        "query_two=query-#2 (2 internally aligned query-#2 states still fan out across split bundles)",
                    ],
                    "changed_bucket_count": 3,
                    "runtime_blocking_changed_bucket_count": 2,
                    "freeze_only_changed_bucket_count": 1,
                    "runtime_only_blocking_bucket_count": 0,
                }
            }
        )

        self.assertIn(
            "- changed/runtime relation: partial_overlap",
            rendered,
        )
        self.assertIn(
            "- changed/runtime summary: some carried drift buckets still block runtime retarget, while others belong only to freeze review or only to runtime review",
            rendered,
        )
        self.assertIn(
            "- changed buckets still blocking runtime retarget: default order, query-#2",
            rendered,
        )
        self.assertIn(
            "- changed/runtime-blocking bucket keys: default_order, query_two",
            rendered,
        )
        self.assertIn(
            "- shared changed/runtime review lines: default_order=default order (shared default-order state still fans out across conflicting query-#2 branches) and query_two=query-#2 (2 internally aligned query-#2 states still fan out across split bundles)",
            rendered,
        )
        self.assertIn(
            "- changed buckets outside runtime blockers: later-query drift",
            rendered,
        )
        self.assertIn(
            "- changed/runtime counts: changed=3, shared=2, freeze-only=1, runtime-only=0",
            rendered,
        )
        self.assertNotIn("- runtime-only blocking bucket keys:", rendered)
        self.assertNotIn("- runtime blockers outside narrowed drift:", rendered)
        self.assertIn(
            "- freeze-only changed bucket keys: later_query_drift",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_drops_stale_runtime_blocking_labels_when_blocking_side_is_empty(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "stale blocking labels should not survive once the blocking side is empty",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "blocking_bucket_keys": [],
                    "blocking_bucket_labels": ["default order"],
                    "changed_bucket_keys": ["after_reset_order"],
                }
            }
        )

        self.assertNotIn("- runtime blocking buckets:", rendered)
        self.assertNotIn("default order", rendered)
        self.assertIn("- changed buckets: after_reset_order", rendered)

    def test_render_split_bundle_branch_selector_summary_reports_freeze_vs_runtime_context_completeness_by_side(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "freeze-ready still needs exact branch context while runtime retarget stays blocked",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_continuity",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "continuity_status": "no_prior_contract",
                    "continuity_reason": "missing_context_metadata",
                    "context_sensitive_bucket_keys": ["later_query_drift"],
                    "previous_context_metadata_complete": False,
                    "current_context_metadata_complete": True,
                    "previous_missing_context_metadata_bucket_keys": ["later_query_drift"],
                    "current_missing_context_metadata_bucket_keys": [],
                    "missing_context_metadata_bucket_keys": ["later_query_drift"],
                }
            }
        )

        self.assertIn("- context-sensitive buckets: later_query_drift", rendered)
        self.assertIn("- branch-context completeness: previous=no, current=yes", rendered)
        self.assertIn("- previous missing context buckets: later_query_drift", rendered)
        self.assertIn("- missing context metadata buckets: later_query_drift", rendered)

    def test_render_split_bundle_branch_selector_summary_reports_freeze_vs_runtime_decision_stored_change_classification_source(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "the family already has a freeze-ready narrower target candidate, but carried contract drift still blocks freezing it and sibling branch fanout still blocks runtime retarget",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "continuity_status": "contract_changed",
                    "continuity_reason": "bucket_contract_drift",
                    "contract_change_signal": "metadata_only",
                    "changed_bucket_keys": ["later_query_drift"],
                    "metadata_only_changed_bucket_keys": ["later_query_drift"],
                    "representative_state_changed_bucket_keys": [],
                    "change_classification_source": "stored_fields",
                    "change_classification_detail_complete": False,
                }
            }
        )

        self.assertIn(
            "- change classification source: stored_fields (detail-complete=no)",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_recomputes_stale_focus_change_review_summary(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "compatibility_target_contract_continuity": {
                    "status": "contract_changed",
                    "status_reason": "bucket_contract_drift",
                    "exact_match": False,
                    "summary": "same representative state labels, but metadata drifted",
                    "changed_bucket_keys": ["default_order", "replay_order", "after_reset_order"],
                    "changed_bucket_count": 3,
                    "contract_change_signal": "metadata_only",
                    "changed_field_profile": "bundle_count_only",
                    "metadata_only_changed_bucket_keys": ["default_order", "replay_order", "after_reset_order"],
                    "metadata_only_changed_bucket_count": 3,
                    "representative_state_changed_bucket_keys": [],
                    "representative_state_changed_bucket_count": 0,
                    "changed_field_counts": {"bundle_count": 3},
                    "exact_changed_bucket_lines": [
                        "default_order=default order (bundle count: 98 -> 99)",
                        "replay_order=replay order (bundle count: 75 -> 76)",
                        "after_reset_order=after-reset order (bundle count: 92 -> 93)",
                    ],
                    "focus_changed_bucket_transition_lines": [
                        "default_order=default order (bundle count: 98 -> 99)",
                    ],
                    "focus_change_review_summary": "field-profile=bundle_count_only | field-counts=bundle count=3 | focus-lines=default_order=default order (bundle count: 98 -> 99)",
                }
            }
        )

        self.assertIn(
            "- focus change review summary: field-profile=bundle_count_only | field-counts=bundle count=3 | focus-lines=default_order=default order (bundle count: 98 -> 99) | outside-focus-lines=replay_order=replay order (bundle count: 75 -> 76) and after_reset_order=after-reset order (bundle count: 92 -> 93)",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_recomputes_stale_derived_continuity_fields(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "compatibility_target_contract_continuity": {
                    "status": "contract_changed",
                    "status_reason": "bucket_contract_drift",
                    "exact_match": False,
                    "summary": "same representative state labels, but metadata drifted",
                    "changed_bucket_keys": ["default_order"],
                    "changed_bucket_count": 1,
                    "contract_change_signal": "representative_state_changed",
                    "metadata_only_changed_bucket_keys": [],
                    "metadata_only_changed_bucket_count": 0,
                    "representative_state_changed_bucket_keys": ["default_order"],
                    "representative_state_changed_bucket_count": 1,
                    "changed_field_counts": {"bundle_count": 99},
                    "changed_field_profile": "bundle_count_only",
                    "changed_bucket_transition_summaries": ["stale transition"],
                    "changed_bucket_transition_summary_map": {
                        "default_order": "stale default order",
                    },
                    "exact_changed_bucket_lines": ["default_order=stale default order"],
                    "focus_changed_bucket_transition_lines": ["default_order=stale default order"],
                    "change_review_summary": "stale change review summary",
                    "focus_change_review_summary": "stale focus review summary",
                    "changed_bucket_details": [
                        {
                            "bucket_key": "default_order",
                            "bucket_label": "default order",
                            "previous_state_label": "epsilon.md, beta.md, zeta.md",
                            "current_state_label": "epsilon.md, beta.md, zeta.md",
                            "previous_context_bucket_label": "<none>",
                            "current_context_bucket_label": "<none>",
                            "previous_context_state_label": "<none>",
                            "current_context_state_label": "<none>",
                            "previous_candidate_status": "stable",
                            "current_candidate_status": "dominant",
                            "previous_bundle_count": 97,
                            "current_bundle_count": 98,
                            "changed_fields": ["candidate_status", "bundle_count"],
                            "changed_field_labels": "candidate status and bundle count",
                            "changed_field_transitions": [
                                "candidate status: stable -> dominant",
                                "bundle count: 97 -> 98",
                            ],
                            "metadata_only": True,
                        },
                        {
                            "bucket_key": "replay_order",
                            "bucket_label": "replay order",
                            "previous_state_label": "beta.md, epsilon.md, zeta.md",
                            "current_state_label": "beta.md, epsilon.md, zeta.md",
                            "previous_context_bucket_label": "<none>",
                            "current_context_bucket_label": "<none>",
                            "previous_context_state_label": "<none>",
                            "current_context_state_label": "<none>",
                            "previous_candidate_status": "dominant",
                            "current_candidate_status": "dominant",
                            "previous_bundle_count": 75,
                            "current_bundle_count": 76,
                            "changed_fields": ["bundle_count"],
                            "changed_field_labels": "bundle count",
                            "changed_field_transitions": ["bundle count: 75 -> 76"],
                            "metadata_only": True,
                        },
                    ],
                }
            }
        )

        self.assertIn(
            "- changed buckets: default_order, replay_order",
            rendered,
        )
        self.assertIn(
            "- contract change signal: metadata_only",
            rendered,
        )
        self.assertIn(
            "- changed bucket counts: total=2, metadata-only=2, representative-state=0",
            rendered,
        )
        self.assertIn(
            "- change classification source: details (detail-complete=yes)",
            rendered,
        )
        self.assertIn(
            "- changed field counts: candidate status=1, bundle count=2",
            rendered,
        )
        self.assertIn(
            "- changed field profile: candidate_status_and_bundle_count",
            rendered,
        )
        self.assertIn(
            "- change review summary: field-profile=candidate_status_and_bundle_count | field-counts=candidate status=1, bundle count=2 | transitions=default order (candidate status: stable -> dominant; bundle count: 97 -> 98) and replay order (bundle count: 75 -> 76)",
            rendered,
        )
        self.assertIn(
            "- exact changed bucket lines: default_order=default order (candidate status: stable -> dominant; bundle count: 97 -> 98) and replay_order=replay order (bundle count: 75 -> 76)",
            rendered,
        )
        self.assertIn(
            "- focus continuity lines: default_order=default order (candidate status: stable -> dominant; bundle count: 97 -> 98)",
            rendered,
        )
        self.assertIn(
            "- focus change review summary: field-profile=candidate_status_and_bundle_count | field-counts=candidate status=1, bundle count=2 | focus-lines=default_order=default order (candidate status: stable -> dominant; bundle count: 97 -> 98) | outside-focus-lines=replay_order=replay order (bundle count: 75 -> 76)",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_recomputes_stale_derived_freeze_gate_fields(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "compatibility_target_freeze_gate": {
                    "status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "continuity_status": "contract_changed",
                    "contract_change_signal": "representative_state_changed",
                    "changed_bucket_keys": ["default_order"],
                    "changed_bucket_count": 1,
                    "metadata_only_changed_bucket_keys": [],
                    "metadata_only_changed_bucket_count": 0,
                    "representative_state_changed_bucket_keys": ["default_order"],
                    "representative_state_changed_bucket_count": 1,
                    "changed_field_counts": {"bundle_count": 99},
                    "changed_field_profile": "bundle_count_only",
                    "changed_bucket_transition_summaries": ["stale transition"],
                    "changed_bucket_transition_summary_map": {
                        "default_order": "stale default order",
                    },
                    "exact_changed_bucket_lines": ["default_order=stale default order"],
                    "focus_changed_bucket_transition_lines": ["default_order=stale default order"],
                    "change_review_summary": "stale change review summary",
                    "focus_change_review_summary": "stale focus review summary",
                    "changed_bucket_details": [
                        {
                            "bucket_key": "default_order",
                            "bucket_label": "default order",
                            "previous_state_label": "epsilon.md, beta.md, zeta.md",
                            "current_state_label": "epsilon.md, beta.md, zeta.md",
                            "previous_context_bucket_label": "<none>",
                            "current_context_bucket_label": "<none>",
                            "previous_context_state_label": "<none>",
                            "current_context_state_label": "<none>",
                            "previous_candidate_status": "stable",
                            "current_candidate_status": "dominant",
                            "previous_bundle_count": 97,
                            "current_bundle_count": 98,
                            "changed_fields": ["candidate_status", "bundle_count"],
                            "changed_field_labels": "candidate status and bundle count",
                            "changed_field_transitions": [
                                "candidate status: stable -> dominant",
                                "bundle count: 97 -> 98",
                            ],
                            "metadata_only": True,
                        },
                        {
                            "bucket_key": "replay_order",
                            "bucket_label": "replay order",
                            "previous_state_label": "beta.md, epsilon.md, zeta.md",
                            "current_state_label": "beta.md, epsilon.md, zeta.md",
                            "previous_context_bucket_label": "<none>",
                            "current_context_bucket_label": "<none>",
                            "previous_context_state_label": "<none>",
                            "current_context_state_label": "<none>",
                            "previous_candidate_status": "dominant",
                            "current_candidate_status": "dominant",
                            "previous_bundle_count": 75,
                            "current_bundle_count": 76,
                            "changed_fields": ["bundle_count"],
                            "changed_field_labels": "bundle count",
                            "changed_field_transitions": ["bundle count: 75 -> 76"],
                            "metadata_only": True,
                        },
                    ],
                }
            }
        )

        self.assertIn(
            "- contract change signal: metadata_only",
            rendered,
        )
        self.assertIn(
            "- changed buckets: default_order and replay_order",
            rendered,
        )
        self.assertIn(
            "- change classification source: details (detail-complete=yes)",
            rendered,
        )
        self.assertIn(
            "- changed bucket counts: total=2, metadata-only=2, representative-state=0",
            rendered,
        )
        self.assertIn(
            "- changed field counts: candidate status=1, bundle count=2",
            rendered,
        )
        self.assertIn(
            "- changed field profile: candidate_status_and_bundle_count",
            rendered,
        )
        self.assertIn(
            "- change review summary: field-profile=candidate_status_and_bundle_count | field-counts=candidate status=1, bundle count=2 | transitions=default order (candidate status: stable -> dominant; bundle count: 97 -> 98) and replay order (bundle count: 75 -> 76)",
            rendered,
        )
        self.assertIn(
            "- exact changed bucket lines: default_order=default order (candidate status: stable -> dominant; bundle count: 97 -> 98) and replay_order=replay order (bundle count: 75 -> 76)",
            rendered,
        )
        self.assertIn(
            "- focus continuity lines: default_order=default order (candidate status: stable -> dominant; bundle count: 97 -> 98)",
            rendered,
        )
        self.assertIn(
            "- focus change review summary: field-profile=candidate_status_and_bundle_count | field-counts=candidate status=1, bundle count=2 | focus-lines=default_order=default order (candidate status: stable -> dominant; bundle count: 97 -> 98) | outside-focus-lines=replay_order=replay order (bundle count: 75 -> 76)",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_stored_change_classification_source_when_details_are_partial(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "compatibility_target_freeze_gate": {
                    "status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "continuity_status": "contract_changed",
                    "changed_bucket_keys": ["later_query_drift"],
                    "changed_bucket_count": 1,
                    "metadata_only_changed_bucket_keys": ["later_query_drift"],
                    "metadata_only_changed_bucket_count": 1,
                    "representative_state_changed_bucket_keys": [],
                    "representative_state_changed_bucket_count": 0,
                    "changed_bucket_details": [
                        {
                            "bucket_key": "later_query_drift",
                            "bucket_label": "later-query drift",
                        }
                    ],
                }
            }
        )

        self.assertIn(
            "- change classification source: stored_fields (detail-complete=no)",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_preserves_stored_exact_changed_bucket_lines_for_uncovered_partial_detail_buckets(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "compatibility_target_contract_continuity": {
                    "status": "contract_changed",
                    "status_reason": "bucket_contract_drift",
                    "exact_match": False,
                    "summary": "partial live detail coverage should not drop stored current changed-bucket lines",
                    "changed_bucket_keys": ["default_order", "query_two"],
                    "changed_bucket_count": 2,
                    "contract_change_signal": "representative_state_changed",
                    "metadata_only_changed_bucket_keys": [],
                    "metadata_only_changed_bucket_count": 0,
                    "representative_state_changed_bucket_keys": ["default_order", "query_two"],
                    "representative_state_changed_bucket_count": 2,
                    "exact_changed_bucket_lines": [
                        "default_order=default order (state label: epsilon.md, beta.md, zeta.md -> beta.md, epsilon.md, zeta.md)",
                        "query_two=query-#2 (state label: vec: definition of retrieval in data processing -> vec: definition of retrieval and its importance)",
                    ],
                    "focus_changed_bucket_transition_lines": [
                        "default_order=default order (state label: epsilon.md, beta.md, zeta.md -> beta.md, epsilon.md, zeta.md)",
                    ],
                    "changed_bucket_details": [
                        {
                            "bucket_key": "default_order",
                            "bucket_label": "default order",
                            "previous_state_label": "epsilon.md, beta.md, zeta.md",
                            "current_state_label": "beta.md, epsilon.md, zeta.md",
                            "previous_context_bucket_label": "<none>",
                            "current_context_bucket_label": "<none>",
                            "previous_context_state_label": "<none>",
                            "current_context_state_label": "<none>",
                            "previous_candidate_status": "stable",
                            "current_candidate_status": "stable",
                            "previous_bundle_count": 3,
                            "current_bundle_count": 3,
                            "changed_fields": ["state_label"],
                            "changed_field_labels": "state label",
                            "changed_field_transitions": [
                                "state label: epsilon.md, beta.md, zeta.md -> beta.md, epsilon.md, zeta.md",
                            ],
                            "metadata_only": False,
                        }
                    ],
                }
            }
        )

        self.assertIn(
            "- changed buckets: default_order, query_two",
            rendered,
        )
        self.assertIn(
            "- representative-state changed buckets: default_order, query_two",
            rendered,
        )
        self.assertIn(
            "- exact changed bucket lines: default_order=default order (state label: epsilon.md, beta.md, zeta.md -> beta.md, epsilon.md, zeta.md) and query_two=query-#2 (state label: vec: definition of retrieval in data processing -> vec: definition of retrieval and its importance)",
            rendered,
        )
        self.assertIn(
            "- focus change review summary: field-profile=representative_state_only | field-counts=state label=1 | focus-lines=default_order=default order (state label: epsilon.md, beta.md, zeta.md -> beta.md, epsilon.md, zeta.md) | outside-focus-lines=query_two=query-#2 (state label: vec: definition of retrieval in data processing -> vec: definition of retrieval and its importance)",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_recomputes_stale_freeze_vs_runtime_change_fields(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "freeze_vs_runtime_decision": {
                    "status": "freeze_candidate_runtime_blocked",
                    "summary": "the family already has a freeze-ready narrower target candidate, but carried contract drift still blocks freezing it and sibling branch fanout still blocks runtime retarget",
                    "runtime_retarget_status": "blocked_by_branch_fanout",
                    "allow_runtime_retarget": False,
                    "freeze_gate_status": "blocked_on_contract_change",
                    "allow_freeze": False,
                    "contract_status": "ready_to_freeze",
                    "continuity_status": "contract_changed",
                    "continuity_reason": "bucket_contract_drift",
                    "contract_change_signal": "representative_state_changed",
                    "changed_bucket_keys": ["default_order"],
                    "changed_bucket_count": 1,
                    "metadata_only_changed_bucket_keys": [],
                    "metadata_only_changed_bucket_count": 0,
                    "representative_state_changed_bucket_keys": ["default_order"],
                    "representative_state_changed_bucket_count": 1,
                    "changed_field_counts": {"bundle_count": 99},
                    "changed_field_profile": "bundle_count_only",
                    "changed_bucket_transition_summaries": ["stale transition"],
                    "changed_bucket_transition_summary_map": {
                        "default_order": "stale default order",
                    },
                    "exact_changed_bucket_lines": ["default_order=stale default order"],
                    "focus_changed_bucket_transition_lines": [
                        "default_order=stale default order"
                    ],
                    "change_review_summary": "stale change review summary",
                    "focus_change_review_summary": "stale focus review summary",
                    "changed_bucket_details": [
                        {
                            "bucket_key": "default_order",
                            "bucket_label": "default order",
                            "previous_state_label": "epsilon.md, beta.md, zeta.md",
                            "current_state_label": "epsilon.md, beta.md, zeta.md",
                            "previous_context_bucket_label": "<none>",
                            "current_context_bucket_label": "<none>",
                            "previous_context_state_label": "<none>",
                            "current_context_state_label": "<none>",
                            "previous_candidate_status": "stable",
                            "current_candidate_status": "dominant",
                            "previous_bundle_count": 97,
                            "current_bundle_count": 98,
                            "changed_fields": ["candidate_status", "bundle_count"],
                            "changed_field_labels": "candidate status and bundle count",
                            "changed_field_transitions": [
                                "candidate status: stable -> dominant",
                                "bundle count: 97 -> 98",
                            ],
                            "metadata_only": True,
                        },
                        {
                            "bucket_key": "replay_order",
                            "bucket_label": "replay order",
                            "previous_state_label": "beta.md, epsilon.md, zeta.md",
                            "current_state_label": "beta.md, epsilon.md, zeta.md",
                            "previous_context_bucket_label": "<none>",
                            "current_context_bucket_label": "<none>",
                            "previous_context_state_label": "<none>",
                            "current_context_state_label": "<none>",
                            "previous_candidate_status": "dominant",
                            "current_candidate_status": "dominant",
                            "previous_bundle_count": 75,
                            "current_bundle_count": 76,
                            "changed_fields": ["bundle_count"],
                            "changed_field_labels": "bundle count",
                            "changed_field_transitions": ["bundle count: 75 -> 76"],
                            "metadata_only": True,
                        },
                    ],
                }
            }
        )

        self.assertIn(
            "- contract change signal: metadata_only",
            rendered,
        )
        self.assertIn(
            "- changed buckets: default_order, replay_order",
            rendered,
        )
        self.assertIn(
            "- changed/runtime counts: changed=2, shared=0, freeze-only=2, runtime-only=0",
            rendered,
        )
        self.assertIn(
            "- change classification source: details (detail-complete=yes)",
            rendered,
        )
        self.assertIn(
            "- changed field counts: candidate status=1, bundle count=2",
            rendered,
        )
        self.assertIn(
            "- changed field profile: candidate_status_and_bundle_count",
            rendered,
        )
        self.assertIn(
            "- change review summary: field-profile=candidate_status_and_bundle_count | field-counts=candidate status=1, bundle count=2 | transitions=default order (candidate status: stable -> dominant; bundle count: 97 -> 98) and replay order (bundle count: 75 -> 76)",
            rendered,
        )
        self.assertIn(
            "- exact changed bucket lines: default_order=default order (candidate status: stable -> dominant; bundle count: 97 -> 98) and replay_order=replay order (bundle count: 75 -> 76)",
            rendered,
        )
        self.assertIn(
            "- focus continuity lines: default_order=default order (candidate status: stable -> dominant; bundle count: 97 -> 98)",
            rendered,
        )
        self.assertIn(
            "- focus change review summary: field-profile=candidate_status_and_bundle_count | field-counts=candidate status=1, bundle count=2 | focus-lines=default_order=default order (candidate status: stable -> dominant; bundle count: 97 -> 98) | outside-focus-lines=replay_order=replay order (bundle count: 75 -> 76)",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_freeze_gate_contract_keys(self) -> None:
        rendered = MODULE.render_split_bundle_branch_selector_summary(
            {
                "compatibility_target_freeze_gate": {
                    "status": "ready_to_freeze",
                    "allow_freeze": True,
                    "summary": "freeze-ready is backed by exact contract continuity",
                    "previous_contract_key": "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
                    "current_contract_key": "default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
                }
            }
        )

        self.assertIn(
            "- previous contract key: default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
            rendered,
        )
        self.assertIn(
            "- current contract key: default_order=epsilon.md, beta.md, zeta.md | query_two=aligned importance branch",
            rendered,
        )

    def test_compatibility_target_narrowing_candidate_keeps_full_state_label_when_preview_truncates(self) -> None:
        full_state_label = "epsilon.md, beta.md, zeta.md, alpha.md, delta.md, gamma.md, importance.md, significance.md, replay.md, reset.md"

        candidate = MODULE.summarize_branch_selector_compatibility_target_narrowing_candidate_from_surface_summary(
            {
                "label": "default order",
                "state_count": 2,
                "dominant_state_label": full_state_label,
                "dominant_state_label_preview": MODULE.preview_text(full_state_label, limit=48),
                "dominant_state_bundle_count": 2,
                "top_state_bundle_count": 2,
                "top_state_tie_count": 1,
            }
        )

        self.assertEqual(candidate["status"], "dominant")
        self.assertEqual(candidate["state_label"], full_state_label)
        self.assertNotEqual(candidate["state_label_preview"], full_state_label)

    def test_render_split_bundle_branch_selector_summary_reports_query_two_lockstep_note(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
        ]

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertIn("query #2 internal alignment:", rendered)
        self.assertIn(
            "aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-a]",
            rendered,
        )
        self.assertIn(
            "selector note: within each same-path split bundle, request/revealed/cached query #2 stay internally aligned, but the aligned query-#2 branch still flips across bundles, so the surviving selector remains upstream of a request-vs-typed-plan-only split",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_maintained_query_two_family_annotations(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            )
        ]
        reports[0]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec:definition+significance+retrieval",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertIn(
            "aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-a] -> maintained query-#2 families: request=best query-document-second-query-family-1 [run-1] (#1: ...) :: vec:definition+significance+retrieval; revealed=best revealed-second-typed-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; typed-plan=best typed-plan-second-non-hyde-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance [split-a]",
            rendered,
        )
        self.assertIn(
            "selector note: at least one internally aligned query-#2 state still only best-matches maintained replay/revealed/cached query-#2 families instead of exact-matching them, so same-path query-#2 lockstep is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_stable_qmd_replay_order_note(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "zeta.md", "epsilon.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                replay_order=["beta.md", "zeta.md", "epsilon.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
        ]
        for report, family_id, value_preview in [
            (
                reports[0],
                "query-document-second-query-family-1",
                "vec:definition+significance+retrieval",
            ),
            (
                reports[1],
                "query-document-second-query-family-2",
                "lex: importance of retrieval and research",
            ),
        ]:
            report["maintained_family_summary"] = {
                "query_document_second_query": {
                    "families": [
                        {
                            "family_id": family_id,
                            "run_labels": ["run-1"],
                            "value_preview": value_preview,
                        }
                    ],
                    "run_to_family_id": {"run-1": family_id},
                },
                "revealed_second_typed_query": {
                    "families": [
                        {
                            "family_id": family_id.replace("query-document", "revealed"),
                            "run_labels": ["run-1"],
                            "value_preview": value_preview.replace("+", " ").replace("vec:definition", "vec: definition of").replace("retrieval", "retrieval"),
                        }
                    ],
                    "run_to_family_id": {"run-1": family_id.replace("query-document", "revealed")},
                },
                "typed_plan_second_non_hyde_query": {
                    "families": [
                        {
                            "family_id": family_id.replace("query-document", "typed-plan").replace("second-query", "second-non-hyde-query"),
                            "run_labels": ["run-1"],
                            "value_preview": value_preview.replace("+", " ").replace("vec:definition", "vec: definition of").replace("retrieval", "retrieval"),
                        }
                    ],
                    "run_to_family_id": {
                        "run-1": family_id.replace("query-document", "typed-plan").replace("second-query", "second-non-hyde-query")
                    },
                },
            }

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertEqual(summary["tracked_surface_count"], 9)
        self.assertEqual(summary["stable_surface_count"], 4)
        self.assertEqual(summary["varying_surface_count"], 5)
        self.assertIn("qmd replay order", summary["stable_surfaces"])
        self.assertEqual(
            summary["stable_surface_summaries"],
            [
                {
                    "surface_key": "replay_order",
                    "label": "qmd replay order",
                    "state_count": 1,
                    "bundle_fanout_counts": [2],
                    "dominant_state_label_preview": mock.ANY,
                    "dominant_state_bundle_count": 2,
                    "top_state_bundle_count": 2,
                    "top_state_tie_count": 1,
                },
                {
                    "surface_key": "query_document_source",
                    "label": "query-document source",
                    "state_count": 1,
                    "bundle_fanout_counts": [2],
                    "dominant_state_label_preview": mock.ANY,
                    "dominant_state_bundle_count": 2,
                    "top_state_bundle_count": 2,
                    "top_state_tie_count": 1,
                },
                {
                    "surface_key": "reset_order",
                    "label": "cache-reset order",
                    "state_count": 1,
                    "bundle_fanout_counts": [2],
                    "dominant_state_label_preview": mock.ANY,
                    "dominant_state_bundle_count": 2,
                    "top_state_bundle_count": 2,
                    "top_state_tie_count": 1,
                },
                {
                    "surface_key": "reset_typed_plan_second_non_hyde_query",
                    "label": "cache-reset typed-plan query #2",
                    "state_count": 1,
                    "bundle_fanout_counts": [2],
                    "dominant_state_label_preview": mock.ANY,
                    "dominant_state_bundle_count": 2,
                    "top_state_bundle_count": 2,
                    "top_state_tie_count": 1,
                },
            ],
        )
        self.assertEqual(
            summary["varying_surface_summaries"],
            [
                {
                    "surface_key": "default_order",
                    "label": "default order",
                    "state_count": 2,
                    "bundle_fanout_counts": [1, 1],
                    "dominant_state_label_preview": None,
                    "dominant_state_bundle_count": 0,
                    "top_state_bundle_count": 1,
                    "top_state_tie_count": 2,
                },
                {
                    "surface_key": "smart_query_default_alignment",
                    "label": "smart-query/default-order alignment",
                    "state_count": 2,
                    "bundle_fanout_counts": [1, 1],
                    "dominant_state_label_preview": None,
                    "dominant_state_bundle_count": 0,
                    "top_state_bundle_count": 1,
                    "top_state_tie_count": 2,
                },
                {
                    "surface_key": "query_document_second_query",
                    "label": "request query #2",
                    "state_count": 2,
                    "bundle_fanout_counts": [1, 1],
                    "dominant_state_label_preview": None,
                    "dominant_state_bundle_count": 0,
                    "top_state_bundle_count": 1,
                    "top_state_tie_count": 2,
                },
                {
                    "surface_key": "revealed_second_typed_query",
                    "label": "revealed query #2",
                    "state_count": 2,
                    "bundle_fanout_counts": [1, 1],
                    "dominant_state_label_preview": None,
                    "dominant_state_bundle_count": 0,
                    "top_state_bundle_count": 1,
                    "top_state_tie_count": 2,
                },
                {
                    "surface_key": "typed_plan_second_non_hyde_query",
                    "label": "typed-plan query #2",
                    "state_count": 2,
                    "bundle_fanout_counts": [1, 1],
                    "dominant_state_label_preview": None,
                    "dominant_state_bundle_count": 0,
                    "top_state_bundle_count": 1,
                    "top_state_tie_count": 2,
                },
            ],
        )
        self.assertTrue(summary["stable_replay_order_with_default_query_two_fanout_present"])
        self.assertTrue(
            summary[
                "stable_replay_order_with_default_query_two_fanout_with_non_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertIn(
            "selector note: the same-path split bundles can still keep one qmd replay-order state while qmd default order and default query #2 fan out, so exact qmd replay overlap is also non-closing evidence for the upstream selector",
            rendered,
        )
        self.assertIn(
            "selector note: the same-path split bundles can still keep one qmd replay-order state while qmd default order and default query #2 fan out and only best-match maintained query-#2 families, so exact qmd replay overlap is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )
        self.assertIn(
            "stable surfaces (4/9): qmd replay order (1 state), query-document source (1 state), cache-reset order (1 state), cache-reset typed-plan query #2 (1 state)",
            rendered,
        )
        self.assertIn(
            "varying surfaces (5/9): default order (2 states; bundle fanout 1/1; top tie 2 states [1 bundle each])",
            rendered,
        )
        self.assertIn("smart-query/default-order alignment (2 states; bundle fanout 1/1; top tie 2 states [1 bundle each])", rendered)
        self.assertIn("request query #2 (2 states; bundle fanout 1/1; top tie 2 states [1 bundle each])", rendered)
        self.assertIn("revealed query #2 (2 states; bundle fanout 1/1; top tie 2 states [1 bundle each])", rendered)
        self.assertIn("typed-plan query #2 (2 states; bundle fanout 1/1; top tie 2 states [1 bundle each])", rendered)

    def test_render_split_bundle_branch_selector_summary_reports_exact_qmd_replay_overlap_with_shared_exact_maintained_family(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "zeta.md", "epsilon.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["beta.md", "zeta.md", "epsilon.md"],
                replay_order=["beta.md", "zeta.md", "epsilon.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
        ]
        shared_exact_summary = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        for report in reports:
            report["family_summary"].update(
                {
                    "split_query_document_second_query_exact_family_id": "query-document-second-query-family-1",
                    "split_revealed_second_typed_query_exact_family_id": "revealed-second-typed-query-family-1",
                    "split_typed_plan_second_non_hyde_query_exact_family_id": "typed-plan-second-non-hyde-query-family-1",
                }
            )
            report["maintained_family_summary"] = shared_exact_summary

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            summary["replay_order_default_order_query_two_correlation"][
                "shared_replay_order_state_default_order_query_two_fanout_with_shared_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertIn("qmd-replay/default-order/query-#2 fanout:", rendered)
        self.assertIn(
            "beta.md, zeta.md, epsilon.md [split-a, split-b] -> default/query-#2: epsilon.md, beta.md, zeta.md [split-a] => aligned lex:importance+retrieval :: request=lex:importance+retrieval; revealed=lex: importance of retrieval; typed-plan=lex: importance of retrieval [split-a]; beta.md, zeta.md, epsilon.md [split-b] => aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-b] -> maintained query-#2 families: request=exact query-document-second-query-family-1 [run-1] :: vec: definition of retrieval and its significance; revealed=exact revealed-second-typed-query-family-1 [run-1] :: vec: definition of retrieval and its significance; typed-plan=exact typed-plan-second-non-hyde-query-family-1 [run-1] :: vec: definition of retrieval and its significance [split-a, split-b] (shared exact maintained family across default/query-#2 fanout)",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared qmd replay-order state still spans conflicting default-order states and conflicting internally aligned query-#2 branches even while exact-matching the same maintained query-#2 family, so exact qmd replay overlap is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_exact_reset_order_overlap_with_shared_exact_maintained_family(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["beta.md", "zeta.md", "epsilon.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["beta.md", "zeta.md", "epsilon.md"],
                reset_order=["beta.md", "zeta.md", "epsilon.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
        ]
        shared_exact_summary = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        for report in reports:
            report["family_summary"].update(
                {
                    "split_query_document_second_query_exact_family_id": "query-document-second-query-family-1",
                    "split_revealed_second_typed_query_exact_family_id": "revealed-second-typed-query-family-1",
                    "split_typed_plan_second_non_hyde_query_exact_family_id": "typed-plan-second-non-hyde-query-family-1",
                }
            )
            report["maintained_family_summary"] = shared_exact_summary

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            summary["reset_order_default_order_query_two_correlation"][
                "shared_reset_order_state_default_order_query_two_fanout_with_shared_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertIn(
            "selector note: at least one shared cache-reset order state still spans conflicting default-order states and conflicting internally aligned query-#2 branches even while exact-matching the same maintained query-#2 family, so exact raw cache-reset-order overlap is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_smart_query_green_bundle_note(self) -> None:
        reports = [
            self._report(
                bundle_label="split-green",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-red-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-red-b",
                default_order=["beta.md", "zeta.md", "epsilon.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="#1: epsilon.md != beta.md",
            ),
        ]

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertIn("smart-query/default-order alignment:", rendered)
        self.assertIn(
            "exact smart-query default-order match :: smart-query=zeta.md, epsilon.md, beta.md [split-green] -> qmd default: zeta.md, epsilon.md, beta.md [split-green] | maintained qmd order: best run-1 (#1: epsilon.md != zeta.md) :: zeta.md, epsilon.md, beta.md [split-green] | query-document source: exact query-document-source-family-1 :: qmd-state-typed-plan [split-green] | query-#2: aligned lex:importance+retrieval :: request=lex:importance+retrieval; revealed=lex: importance of retrieval; typed-plan=lex: importance of retrieval [split-green]",
            rendered,
        )
        self.assertIn(
            "mismatch vs smart-query :: smart-query=zeta.md, epsilon.md, beta.md [split-red-a, split-red-b] -> qmd default: epsilon.md, beta.md, zeta.md [split-red-a]; beta.md, zeta.md, epsilon.md [split-red-b] | maintained qmd order: best run-1 (none) :: epsilon.md, beta.md, zeta.md [split-red-a]; best run-1 (#1: epsilon.md != beta.md) :: beta.md, zeta.md, epsilon.md [split-red-b] | query-document source: exact query-document-source-family-1 :: qmd-state-typed-plan [split-red-a, split-red-b] | query-#2: aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-red-a]; aligned vec:definition+retrieval+data :: request=vec:definition+retrieval+data; revealed=vec: definition of retrieval in data processing; typed-plan=vec: definition of retrieval in data processing [split-red-b] (shared replay/query-document source across query-#2 fanout; exact smart-query/qmd-replay overlap on this diverging row)",
            rendered,
        )
        self.assertIn(
            "selector note: at least one same-path split bundle now exact-matches smart-query default order while sibling bundles on the same edited tree still diverge across qmd default-order/query-#2 states, so one immediate smart-query-matching green bundle is also non-closing evidence for the upstream selector",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared smart-query/default-order alignment state still spans conflicting internally aligned query-#2 branches, so smart-query/default-order alignment is also non-closing evidence for the upstream selector",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_exact_green_row_without_exact_maintained_order(self) -> None:
        reports = [
            self._report(
                bundle_label="split-green-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-green-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
        ]

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertIn(
            "- exact smart-query default-order match :: smart-query=zeta.md, epsilon.md, beta.md [split-green-a, split-green-b] -> qmd default: zeta.md, epsilon.md, beta.md [split-green-a, split-green-b] | maintained qmd order: best run-1 (#1: epsilon.md != zeta.md) :: zeta.md, epsilon.md, beta.md [split-green-a, split-green-b] | query-document source: exact query-document-source-family-1 :: qmd-state-typed-plan [split-green-a, split-green-b] | query-#2: aligned lex:importance+retrieval :: request=lex:importance+retrieval; revealed=lex: importance of retrieval; typed-plan=lex: importance of retrieval [split-green-a]; aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-green-b] (still lacks exact maintained qmd-order overlap across query-#2 fanout; shared replay/query-document source across query-#2 fanout; exact smart-query/qmd-replay overlap across query-#2 fanout)",
            rendered,
        )
        self.assertIn(
            "selector note: at least one exact smart-query/default-order alignment state still spans conflicting internally aligned query-#2 branches while no bundle in that shared green row exact-matches maintained qmd order, so that smart-query-matching green family is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_includes_maintained_families_for_smart_query_alignment(self) -> None:
        reports = [
            self._report(
                bundle_label="split-green-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-green-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
        ]
        reports[0]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "lex: importance of retrieval and research",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "lex: importance of retrieval and research",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "lex: importance of retrieval and research",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        reports[1]["best_matches"]["query_document_second_query"]["run_label"] = "run-2"
        reports[1]["best_matches"]["revealed_second_typed_query"]["run_label"] = "run-2"
        reports[1]["best_matches"]["typed_plan_second_non_hyde_query"]["run_label"] = "run-2"
        reports[1]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-2",
                        "run_labels": ["run-2"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-2": "query-document-second-query-family-2"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-2",
                        "run_labels": ["run-2"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-2": "revealed-second-typed-query-family-2"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-2",
                        "run_labels": ["run-2"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-2": "typed-plan-second-non-hyde-query-family-2"},
            },
        }

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertIn(
            "- exact smart-query default-order match :: smart-query=zeta.md, epsilon.md, beta.md [split-green-a, split-green-b] -> qmd default: zeta.md, epsilon.md, beta.md [split-green-a, split-green-b] | maintained qmd order: best run-1 (#1: epsilon.md != zeta.md) :: zeta.md, epsilon.md, beta.md [split-green-a, split-green-b] | query-document source: exact query-document-source-family-1 :: qmd-state-typed-plan [split-green-a, split-green-b] | query-#2: aligned lex:importance+retrieval :: request=lex:importance+retrieval; revealed=lex: importance of retrieval; typed-plan=lex: importance of retrieval [split-green-a]; aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-green-b] -> maintained query-#2 families: request=best query-document-second-query-family-1 [run-1] (#1: ...) :: lex: importance of retrieval and research; revealed=best revealed-second-typed-query-family-1 [run-1] (#1: ...) :: lex: importance of retrieval and research; typed-plan=best typed-plan-second-non-hyde-query-family-1 [run-1] (#1: ...) :: lex: importance of retrieval and research [split-green-a]; request=best query-document-second-query-family-2 [run-2] (#1: ...) :: vec: definition of retrieval and its significance; revealed=best revealed-second-typed-query-family-2 [run-2] (#1: ...) :: vec: definition of retrieval and its significance; typed-plan=best typed-plan-second-non-hyde-query-family-2 [run-2] (#1: ...) :: vec: definition of retrieval and its significance [split-green-b] (still lacks exact maintained qmd-order overlap across query-#2 fanout; shared replay/query-document source across query-#2 fanout; exact smart-query/qmd-replay overlap across query-#2 fanout)",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared smart-query/default-order alignment state still spans conflicting maintained query-#2 family annotations while only best-matching maintained query-#2 families, so smart-query/default-order alignment is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_shared_best_maintained_family_across_smart_query_query_two_fanout(self) -> None:
        reports = [
            self._report(
                bundle_label="split-green-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-green-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
        ]
        maintained_family_summary = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        for report in reports:
            report["maintained_family_summary"] = maintained_family_summary

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertIn(
            "- exact smart-query default-order match :: smart-query=zeta.md, epsilon.md, beta.md [split-green-a, split-green-b] -> qmd default: zeta.md, epsilon.md, beta.md [split-green-a, split-green-b] | maintained qmd order: best run-1 (#1: epsilon.md != zeta.md) :: zeta.md, epsilon.md, beta.md [split-green-a, split-green-b] | query-document source: exact query-document-source-family-1 :: qmd-state-typed-plan [split-green-a, split-green-b] | query-#2: aligned lex:importance+retrieval :: request=lex:importance+retrieval; revealed=lex: importance of retrieval; typed-plan=lex: importance of retrieval [split-green-a]; aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-green-b] -> maintained query-#2 families: request=best query-document-second-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; revealed=best revealed-second-typed-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; typed-plan=best typed-plan-second-non-hyde-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance [split-green-a, split-green-b] (still lacks exact maintained qmd-order overlap across query-#2 fanout; shared replay/query-document source across query-#2 fanout; exact smart-query/qmd-replay overlap across query-#2 fanout; shared best maintained family across query-#2 fanout; exact local green row still lacks stable raw cache-reset-order overlap and shared exact maintained-family overlap)",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared smart-query/default-order alignment state still spans conflicting internally aligned query-#2 branches while those branches only best-match the same maintained query-#2 family, so even one shared best maintained match is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )
        self.assertIn(
            "selector note: the checked smart-query/default-order alignment family still shares one maintained query-#2 family across query-#2 fanout, but it still lacks both stable raw cache-reset-order overlap and shared exact maintained-family overlap, so that shared maintained-family overlap is still non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )
        self.assertIn(
            "selector note: at least one exact smart-query/default-order alignment state still shares one maintained query-#2 family across query-#2 fanout while lacking both stable raw cache-reset-order overlap and shared exact maintained-family overlap, so even that exact local green family is still non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_shared_exact_maintained_family_without_stable_reset_order(self) -> None:
        reports = [
            self._report(
                bundle_label="split-green-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-green-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["beta.md", "zeta.md", "epsilon.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
        ]
        shared_exact_summary = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        for report in reports:
            report["family_summary"].update(
                {
                    "split_query_document_second_query_exact_family_id": "query-document-second-query-family-1",
                    "split_revealed_second_typed_query_exact_family_id": "revealed-second-typed-query-family-1",
                    "split_typed_plan_second_non_hyde_query_exact_family_id": "typed-plan-second-non-hyde-query-family-1",
                }
            )
            report["maintained_family_summary"] = shared_exact_summary

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_query_two_fanout_with_shared_exact_maintained_query_two_family_state_without_stable_reset_order_present"
            ]
        )
        self.assertIn(
            "- exact smart-query default-order match :: smart-query=zeta.md, epsilon.md, beta.md [split-green-a, split-green-b] -> qmd default: zeta.md, epsilon.md, beta.md [split-green-a, split-green-b] | maintained qmd order: best run-1 (none) :: zeta.md, epsilon.md, beta.md [split-green-a, split-green-b] | query-document source: exact query-document-source-family-1 :: qmd-state-typed-plan [split-green-a, split-green-b] | query-#2: aligned lex:importance+retrieval :: request=lex:importance+retrieval; revealed=lex: importance of retrieval; typed-plan=lex: importance of retrieval [split-green-a]; aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-green-b] | cache-reset order: epsilon.md, beta.md, zeta.md [split-green-a]; beta.md, zeta.md, epsilon.md [split-green-b] -> maintained query-#2 families: request=exact query-document-second-query-family-1 [run-1] :: vec: definition of retrieval and its significance; revealed=exact revealed-second-typed-query-family-1 [run-1] :: vec: definition of retrieval and its significance; typed-plan=exact typed-plan-second-non-hyde-query-family-1 [run-1] :: vec: definition of retrieval and its significance [split-green-a, split-green-b] (shared replay/query-document source across query-#2 fanout; exact smart-query/qmd-replay overlap across query-#2 fanout; shared exact maintained family across query-#2 fanout; still lacks stable raw cache-reset-order overlap)",
            rendered,
        )
        self.assertIn(
            "selector note: the checked smart-query/default-order alignment family still exact-matches one maintained query-#2 family across query-#2 fanout, but it still lacks stable raw cache-reset-order overlap on that same family, so that shared exact maintained-family overlap is still non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_exact_green_row_without_exact_maintained_order_even_with_stable_reset_and_shared_exact_family(self) -> None:
        reports = [
            self._report(
                bundle_label="split-green-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-green-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
        ]
        shared_exact_summary = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        for report in reports:
            report["family_summary"].update(
                {
                    "split_query_document_second_query_exact_family_id": "query-document-second-query-family-1",
                    "split_revealed_second_typed_query_exact_family_id": "revealed-second-typed-query-family-1",
                    "split_typed_plan_second_non_hyde_query_exact_family_id": "typed-plan-second-non-hyde-query-family-1",
                }
            )
            report["maintained_family_summary"] = shared_exact_summary

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_reset_order_and_shared_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertIn(
            "- exact smart-query default-order match :: smart-query=zeta.md, epsilon.md, beta.md [split-green-a, split-green-b] -> qmd default: zeta.md, epsilon.md, beta.md [split-green-a, split-green-b] | maintained qmd order: best run-1 (#1: epsilon.md != zeta.md) :: zeta.md, epsilon.md, beta.md [split-green-a, split-green-b] | query-document source: exact query-document-source-family-1 :: qmd-state-typed-plan [split-green-a, split-green-b] | query-#2: aligned lex:importance+retrieval :: request=lex:importance+retrieval; revealed=lex: importance of retrieval; typed-plan=lex: importance of retrieval [split-green-a]; aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-green-b] | cache-reset order: epsilon.md, beta.md, zeta.md [split-green-a, split-green-b] -> maintained query-#2 families: request=exact query-document-second-query-family-1 [run-1] :: vec: definition of retrieval and its significance; revealed=exact revealed-second-typed-query-family-1 [run-1] :: vec: definition of retrieval and its significance; typed-plan=exact typed-plan-second-non-hyde-query-family-1 [run-1] :: vec: definition of retrieval and its significance [split-green-a, split-green-b] (still lacks exact maintained qmd-order overlap across query-#2 fanout; shared replay/query-document source across query-#2 fanout; stable raw cache-reset order across query-#2 fanout; exact smart-query/qmd-replay overlap across query-#2 fanout; shared exact maintained family across query-#2 fanout)",
            rendered,
        )
        self.assertIn(
            "selector note: at least one exact smart-query/default-order alignment state still lacks exact maintained qmd-order overlap even though that same green row already keeps one raw cache-reset order state and exact-matches one maintained query-#2 family across query-#2 fanout, so even that sharper exact local green family is still non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_exact_green_family_with_stable_runtime_env_focus_and_no_exact_maintained_order(self) -> None:
        reports = [
            self._report(
                bundle_label="split-green-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
            self._report(
                bundle_label="split-green-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
        ]
        shared_best_summary = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        for report in reports:
            report["maintained_family_summary"] = shared_best_summary

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_present"
            ]
        )
        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_and_shared_non_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertIn(
            "still lacks exact maintained qmd-order overlap across query-#2 fanout; shared replay/query-document source across query-#2 fanout; exact smart-query/qmd-replay overlap across query-#2 fanout; stable runtime-env focus across query-#2 fanout; shared best maintained family across query-#2 fanout",
            rendered,
        )
        self.assertIn(
            "selector note: at least one exact smart-query/default-order alignment state still lacks exact maintained qmd-order overlap even though that same green row already keeps one runtime-env focus-path state while conflicting internally aligned query-#2 branches fan out, so even that host-sensitive exact local green family is still non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )
        self.assertIn(
            "selector note: at least one exact smart-query/default-order alignment state still lacks exact maintained qmd-order overlap even though that same green row already keeps one runtime-env focus-path state while conflicting internally aligned query-#2 branches fan out and only best-matches the same maintained query-#2 family, so even that host-sensitive exact local green family is still non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_exact_green_runtime_env_and_separate_stable_reset_rows(self) -> None:
        reports = [
            self._report(
                bundle_label="split-green-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
            self._report(
                bundle_label="split-green-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
            self._report(
                bundle_label="split-reset-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-reset-b",
                default_order=["beta.md", "zeta.md", "epsilon.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:effective+retrieval",
                revealed_query_two="lex: importance of effective retrieval",
                typed_plan_query_two="lex: importance of effective retrieval",
                default_order_divergence="#1: epsilon.md != beta.md",
            ),
        ]
        shared_best_summary = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        for report in reports:
            report["maintained_family_summary"] = shared_best_summary

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_and_separate_stable_reset_order_present"
            ]
        )
        self.assertIn(
            "selector note: the checked smart-query/default-order evidence still splits two sharper host-sensitive non-closing subcases across different rows: at least one exact green alignment row keeps one runtime-env focus-path state while still lacking exact maintained qmd-order overlap across query-#2 fanout, and at least one shared alignment state keeps stable raw cache-reset order across that fanout, but the raw cache-reset-order overlap still does not land on that same exact green row",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_exact_green_family_with_stable_runtime_env_focus_reset_order_and_shared_exact_family_but_no_exact_maintained_order(self) -> None:
        reports = [
            self._report(
                bundle_label="split-green-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
            self._report(
                bundle_label="split-green-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
        ]
        shared_exact_summary = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        for report in reports:
            report["family_summary"].update(
                {
                    "split_query_document_second_query_exact_family_id": "query-document-second-query-family-1",
                    "split_revealed_second_typed_query_exact_family_id": "revealed-second-typed-query-family-1",
                    "split_typed_plan_second_non_hyde_query_exact_family_id": "typed-plan-second-non-hyde-query-family-1",
                }
            )
            report["maintained_family_summary"] = shared_exact_summary

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_and_stable_reset_order_and_shared_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertIn(
            "still lacks exact maintained qmd-order overlap across query-#2 fanout; shared replay/query-document source across query-#2 fanout; stable raw cache-reset order across query-#2 fanout; exact smart-query/qmd-replay overlap across query-#2 fanout; stable runtime-env focus across query-#2 fanout; shared exact maintained family across query-#2 fanout",
            rendered,
        )
        self.assertIn(
            "selector note: at least one exact smart-query/default-order alignment state still lacks exact maintained qmd-order overlap even though that same green row already keeps one runtime-env focus-path state, one raw cache-reset order state, and exact-matches one maintained query-#2 family across query-#2 fanout, so even that host-sensitive sharper exact local green family is still non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_exact_green_family_with_stable_runtime_env_focus(self) -> None:
        reports = [
            self._report(
                bundle_label="split-green-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
            self._report(
                bundle_label="split-green-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
        ]
        shared_best_summary = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        for report in reports:
            report["maintained_family_summary"] = shared_best_summary

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_exact_match_query_two_fanout_with_stable_runtime_env_state_present"
            ]
        )
        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_exact_match_query_two_fanout_with_stable_runtime_env_state_and_shared_non_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertIn(
            "| runtime-env focus: HOME=same-value, PWD=same-value [split-green-a, split-green-b]",
            rendered,
        )
        self.assertIn(
            "stable runtime-env focus across query-#2 fanout; shared best maintained family across query-#2 fanout",
            rendered,
        )
        self.assertIn(
            "selector note: at least one exact smart-query/default-order alignment state still keeps one runtime-env focus-path state while conflicting internally aligned query-#2 branches fan out, so even that exact local green family is still non-closing evidence for the host-sensitive upstream selector",
            rendered,
        )
        self.assertIn(
            "selector note: at least one exact smart-query/default-order alignment state still keeps one runtime-env focus-path state while conflicting internally aligned query-#2 branches fan out and only best-match the same maintained query-#2 family, so even that exact local green family is still non-closing evidence for the maintained host-sensitive query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_stable_reset_order_across_smart_query_query_two_fanout(self) -> None:
        reports = [
            self._report(
                bundle_label="split-green-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-green-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
        ]

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_present"
            ]
        )
        self.assertIn(
            "- exact smart-query default-order match :: smart-query=zeta.md, epsilon.md, beta.md [split-green-a, split-green-b] -> qmd default: zeta.md, epsilon.md, beta.md [split-green-a, split-green-b] | maintained qmd order: best run-1 (#1: epsilon.md != zeta.md) :: zeta.md, epsilon.md, beta.md [split-green-a, split-green-b] | query-document source: exact query-document-source-family-1 :: qmd-state-typed-plan [split-green-a, split-green-b] | query-#2: aligned lex:importance+retrieval :: request=lex:importance+retrieval; revealed=lex: importance of retrieval; typed-plan=lex: importance of retrieval [split-green-a]; aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-green-b] | cache-reset order: epsilon.md, beta.md, zeta.md [split-green-a, split-green-b] (still lacks exact maintained qmd-order overlap across query-#2 fanout; shared replay/query-document source across query-#2 fanout; stable raw cache-reset order across query-#2 fanout; exact smart-query/qmd-replay overlap across query-#2 fanout)",
            rendered,
        )
        self.assertIn(
            "stable raw cache-reset order across query-#2 fanout",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared smart-query/default-order alignment state still keeps one raw cache-reset order state while conflicting internally aligned query-#2 branches fan out, so smart-query/default-order alignment plus stable raw cache-reset order is also non-closing evidence for the upstream selector",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_stable_reset_order_across_smart_query_query_two_fanout_with_maintained_family_annotations(self) -> None:
        reports = [
            self._report(
                bundle_label="split-green-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-green-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
        ]
        maintained_family_summary = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        for report in reports:
            report["maintained_family_summary"] = maintained_family_summary

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_and_non_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_and_shared_maintained_query_two_family_state_present"
            ]
        )
        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_and_shared_non_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertIn(
            "- exact smart-query default-order match :: smart-query=zeta.md, epsilon.md, beta.md [split-green-a, split-green-b] -> qmd default: zeta.md, epsilon.md, beta.md [split-green-a, split-green-b] | maintained qmd order: best run-1 (#1: epsilon.md != zeta.md) :: zeta.md, epsilon.md, beta.md [split-green-a, split-green-b] | query-document source: exact query-document-source-family-1 :: qmd-state-typed-plan [split-green-a, split-green-b] | query-#2: aligned lex:importance+retrieval :: request=lex:importance+retrieval; revealed=lex: importance of retrieval; typed-plan=lex: importance of retrieval [split-green-a]; aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-green-b] | cache-reset order: epsilon.md, beta.md, zeta.md [split-green-a, split-green-b] -> maintained query-#2 families: request=best query-document-second-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; revealed=best revealed-second-typed-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; typed-plan=best typed-plan-second-non-hyde-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance [split-green-a, split-green-b] (still lacks exact maintained qmd-order overlap across query-#2 fanout; shared replay/query-document source across query-#2 fanout; stable raw cache-reset order across query-#2 fanout; exact smart-query/qmd-replay overlap across query-#2 fanout; shared best maintained family across query-#2 fanout)",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared smart-query/default-order alignment state still keeps one raw cache-reset order state while conflicting internally aligned query-#2 branches fan out and only best-match maintained query-#2 families, so smart-query/default-order alignment plus stable raw cache-reset order is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared smart-query/default-order alignment state still keeps one raw cache-reset order state while conflicting internally aligned query-#2 branches fan out and those branches only best-match the same maintained query-#2 family, so even smart-query/default-order alignment plus stable raw cache-reset order plus one shared best maintained match is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_exact_smart_query_after_reset_overlap_across_mismatch_fanout(self) -> None:
        reports = [
            self._report(
                bundle_label="split-red-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-red-b",
                default_order=["beta.md", "zeta.md", "epsilon.md"],
                reset_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != beta.md",
            ),
        ]
        maintained_family_summary = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        for report in reports:
            report["maintained_family_summary"] = maintained_family_summary

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_query_two_fanout_with_reset_order_matching_smart_query_default_order_present"
            ]
        )
        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_query_two_fanout_with_reset_order_matching_smart_query_default_order_and_shared_query_document_source_and_shared_non_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertIn(
            "- mismatch vs smart-query :: smart-query=zeta.md, epsilon.md, beta.md [split-red-a, split-red-b] -> qmd default: epsilon.md, beta.md, zeta.md [split-red-a]; beta.md, zeta.md, epsilon.md [split-red-b] | maintained qmd order: best run-1 (#1: epsilon.md != zeta.md) :: epsilon.md, beta.md, zeta.md [split-red-a]; best run-1 (#1: epsilon.md != beta.md) :: beta.md, zeta.md, epsilon.md [split-red-b] | query-document source: exact query-document-source-family-1 :: qmd-state-typed-plan [split-red-a, split-red-b] | query-#2: aligned lex:importance+retrieval :: request=lex:importance+retrieval; revealed=lex: importance of retrieval; typed-plan=lex: importance of retrieval [split-red-a]; aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-red-b] | cache-reset order: zeta.md, epsilon.md, beta.md [split-red-a, split-red-b] -> maintained query-#2 families: request=best query-document-second-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; revealed=best revealed-second-typed-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; typed-plan=best typed-plan-second-non-hyde-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance [split-red-a, split-red-b] (shared replay/query-document source across query-#2 fanout; stable raw cache-reset order across query-#2 fanout; exact smart-query/qmd-replay overlap on this diverging row; exact smart-query/qmd-after-reset overlap across query-#2 fanout; shared best maintained family across query-#2 fanout)",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared smart-query/default-order alignment state still exact-matches one raw cache-reset order state while conflicting internally aligned query-#2 branches fan out, so even exact smart-query/qmd-after-reset overlap is also non-closing evidence for the upstream selector",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared smart-query/default-order alignment state still exact-matches one raw cache-reset order state while conflicting internally aligned query-#2 branches fan out and those bundles still share one replay/query-document source state while only best-matching one maintained query-#2 family across that fanout, so even exact smart-query/qmd-after-reset overlap plus stable replay-source provenance plus one shared best maintained-family overlap is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_separate_exact_green_and_exact_after_reset_states(self) -> None:
        reports = [
            self._report(
                bundle_label="split-green-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-green-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-red-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-red-b",
                default_order=["beta.md", "zeta.md", "epsilon.md"],
                reset_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:effective+retrieval",
                revealed_query_two="lex: importance of effective retrieval",
                typed_plan_query_two="lex: importance of effective retrieval",
                default_order_divergence="#1: epsilon.md != beta.md",
            ),
        ]

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_query_two_fanout_with_replay_order_matching_smart_query_default_order_present"
            ]
        )
        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_exact_match_query_two_fanout_with_separate_replay_and_reset_order_matching_smart_query_default_order_present"
            ]
        )
        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_exact_match_query_two_fanout_with_separate_reset_order_matching_smart_query_default_order_present"
            ]
        )
        self.assertIn(
            "selector note: at least one exact smart-query/default-order alignment state still exact-matches one qmd replay-order state while conflicting internally aligned query-#2 branches fan out, so even exact smart-query/qmd-replay overlap is also non-closing evidence for the upstream selector",
            rendered,
        )
        self.assertIn(
            "exact smart-query/qmd-after-reset overlap only appears on a different checked row",
            rendered,
        )
        self.assertIn(
            "exact smart-query/qmd-replay overlap only appears on a different checked row",
            rendered,
        )
        self.assertIn(
            "selector note: the checked smart-query/default-order evidence still splits two tempting greener subcases across different rows: at least one exact green alignment row exact-matches smart-query/qmd default order and one qmd replay-order state across query-#2 fanout, and at least one shared alignment row exact-matches one raw cache-reset order state there, but that exact smart-query/qmd-after-reset overlap still does not land on the same exact green replay row",
            rendered,
        )
        self.assertIn(
            "selector note: the checked smart-query/default-order evidence still splits two tempting green subcases across different rows: at least one exact green alignment row exact-matches smart-query/qmd default order across query-#2 fanout, and at least one shared alignment row exact-matches one raw cache-reset order state there, but that exact smart-query/qmd-after-reset overlap still does not land on the same exact green row",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_separate_exact_green_and_exact_maintained_order_states(self) -> None:
        reports = [
            self._report(
                bundle_label="split-green-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-green-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-maintained-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-maintained-b",
                default_order=["beta.md", "zeta.md", "epsilon.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:effective+retrieval",
                revealed_query_two="lex: importance of effective retrieval",
                typed_plan_query_two="lex: importance of effective retrieval",
                default_order_divergence="none",
            ),
        ]

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_exact_match_query_two_fanout_with_separate_exact_maintained_default_order_state_present"
            ]
        )
        self.assertIn(
            "selector note: the checked smart-query/default-order evidence still splits two tempting green subcases across different rows: at least one exact green alignment row exact-matches smart-query/qmd default order across query-#2 fanout, and at least one shared alignment row exact-matches maintained qmd order there, but that exact maintained-order overlap still does not land on the same exact green row",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_separate_triple_aligned_green_and_exact_maintained_order_states(self) -> None:
        reports = [
            self._report(
                bundle_label="split-green-triple",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                replay_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-green-sibling",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                replay_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["beta.md", "zeta.md", "epsilon.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-maintained-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-maintained-b",
                default_order=["beta.md", "zeta.md", "epsilon.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:effective+retrieval",
                revealed_query_two="lex: importance of effective retrieval",
                typed_plan_query_two="lex: importance of effective retrieval",
                default_order_divergence="none",
            ),
        ]

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_exact_match_query_two_fanout_with_overlapping_replay_and_reset_order_matching_smart_query_default_order_and_separate_exact_maintained_default_order_state_present"
            ]
        )
        self.assertIn(
            "selector note: the checked smart-query/default-order evidence still splits two sharper green subcases across different rows: at least one exact green alignment row already contains one locally triple-aligned smart-query/qmd-default/qmd-replay/qmd-after-reset bundle, and at least one shared alignment row exact-matches maintained qmd order across query-#2 fanout, but that exact maintained-order overlap still does not land on the same triple-aligned green row",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_locally_triple_aligned_green_bundle_as_non_closing(self) -> None:
        reports = [
            self._report(
                bundle_label="split-green-triple",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                replay_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-green-sibling",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                replay_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["beta.md", "zeta.md", "epsilon.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
        ]

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_overlapping_replay_and_reset_order_matching_smart_query_default_order_present"
            ]
        )
        self.assertIn(
            "contains locally triple-aligned smart-query/qmd-default/qmd-replay/qmd-after-reset bundle",
            rendered,
        )
        self.assertIn(
            "selector note: at least one exact smart-query/default-order alignment state already contains one bundle where qmd default, qmd replay, and raw cache-reset order all exact-match smart-query default order, but no bundle in that same green row exact-matches maintained qmd order and sibling bundles there still fan out across internally aligned query-#2 branches, so even that locally triple-aligned bundle is still non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_triple_aligned_green_bundle_with_maintained_reset_drift(self) -> None:
        reports = [
            self._report(
                bundle_label="split-green-triple",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                replay_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-green-sibling",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                replay_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
        ]
        for report in reports:
            report["cache_reset"]["best_matches"]["reset_order"] = {
                "run_label": "run-1",
                "first_divergence": "#1: beta.md != zeta.md",
                "split_value_preview": "zeta.md, epsilon.md, beta.md",
            }

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_exact_match_query_two_fanout_with_overlapping_replay_and_reset_order_matching_smart_query_default_order_without_exact_maintained_reset_order_state_present"
            ]
        )
        self.assertIn(
            "maintained cache-reset order: best run-1 (#1: beta.md != zeta.md) :: zeta.md, epsilon.md, beta.md [split-green-triple, split-green-sibling]",
            rendered,
        )
        self.assertIn(
            "still lacks exact maintained cache-reset-order overlap across query-#2 fanout",
            rendered,
        )
        self.assertIn(
            "selector note: at least one exact smart-query/default-order alignment state already contains one bundle where qmd default, qmd replay, and raw cache-reset order all exact-match smart-query default order, but no bundle in that same green row exact-matches maintained cache-reset order and sibling bundles there still fan out across internally aligned query-#2 branches, so even that locally triple-aligned bundle still leaves maintained reset-family drift visible beneath the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_green_dual_align_row_and_separate_reset_snapback_failure(self) -> None:
        reports = [
            self._report(
                bundle_label="split-green-dual-reset",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                smart_query_replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: alpha.md != epsilon.md",
            ),
            self._report(
                bundle_label="split-reset-snapback-failure",
                default_order=["zeta.md", "beta.md", "epsilon.md"],
                replay_order=["zeta.md", "beta.md", "epsilon.md"],
                smart_query_replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: alpha.md != zeta.md",
            ),
        ]

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_exact_smart_query_default_and_replay_alignment_with_reset_snapback_and_separate_non_exact_reset_snapback_present"
            ]
        )
        self.assertIn(
            "qmd-after-reset still snaps back to smart-query default on this diverging row",
            rendered,
        )
        self.assertIn(
            "selector note: the checked smart-query/default-order evidence now also contains a sharper same-family split: at least one locally dual-aligned row already exact-matches smart-query/qmd default order, exact-matches smart-query/qmd replay, and still sends qmd-after-reset back to that same smart-query/default row, while a separate non-exact row still sends qmd-after-reset back there even though qmd default no longer exact-matches smart-query default and qmd replay no longer exact-matches smart-query replay, so that greener local row is still non-closing evidence for qmd default/replay/reset branch fanout rather than a stable smart-query closure",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_locally_dual_aligned_default_and_replay_bundle_as_non_closing(self) -> None:
        reports = [
            self._report(
                bundle_label="split-green-dual",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                smart_query_replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["alpha.md", "epsilon.md", "beta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-green-dual-sibling",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["gamma.md", "epsilon.md", "beta.md"],
                smart_query_replay_order=["delta.md", "epsilon.md", "beta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
        ]

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_exact_smart_query_replay_alignment_present"
            ]
        )
        self.assertIn(
            "contains locally dual-aligned smart-query/qmd-default + smart-query-replay/qmd-replay bundle",
            rendered,
        )
        self.assertIn(
            "selector note: at least one exact smart-query/default-order alignment state already contains one bundle where smart-query default exact-matches qmd default and smart-query replay exact-matches qmd replay, but no bundle in that same green row exact-matches maintained qmd order and sibling bundles there still fan out across internally aligned query-#2 branches, so even that locally dual-aligned default/replay bundle is still non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_separate_exact_default_and_non_exact_replay_rows(self) -> None:
        reports = [
            self._report(
                bundle_label="split-default-green-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["delta.md", "epsilon.md", "beta.md"],
                smart_query_replay_order=["gamma.md", "epsilon.md", "beta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: alpha.md != epsilon.md",
            ),
            self._report(
                bundle_label="split-default-green-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["delta.md", "epsilon.md", "beta.md"],
                smart_query_replay_order=["gamma.md", "epsilon.md", "beta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: alpha.md != epsilon.md",
            ),
            self._report(
                bundle_label="split-replay-only-a",
                default_order=["epsilon.md", "alpha.md", "beta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                smart_query_replay_order=["beta.md", "epsilon.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-replay-only-b",
                default_order=["epsilon.md", "zeta.md", "beta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                smart_query_replay_order=["beta.md", "epsilon.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="lex:effective+retrieval",
                revealed_query_two="lex: importance of effective retrieval",
                typed_plan_query_two="lex: importance of effective retrieval",
                default_order_divergence="none",
            ),
        ]

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_exact_smart_query_default_alignment_with_separate_non_exact_smart_query_replay_alignment_present"
            ]
        )
        self.assertIn(
            "exact smart-query/qmd-replay overlap on this diverging row",
            rendered,
        )
        self.assertIn(
            "exact smart-query/qmd-default overlap only appears on a different checked row",
            rendered,
        )
        self.assertIn(
            "exact smart-query/qmd-replay overlap only appears on a different checked row",
            rendered,
        )
        self.assertIn(
            "selector note: the checked smart-query/default-order evidence now also contains the same-family default-vs-replay tradeoff seen in live reruns: at least one non-exact row already exact-matches smart-query/qmd replay while a separate exact local green row exact-matches smart-query/qmd default order even though qmd replay no longer exact-matches smart-query there, so replay closure and default closure are still splitting across sibling rows instead of landing on one stable bundle",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_green_reset_snapback_family_with_maintained_reset_drift(self) -> None:
        reports = [
            self._report(
                bundle_label="split-green-dual-reset",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                smart_query_replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: alpha.md != epsilon.md",
            ),
            self._report(
                bundle_label="split-reset-snapback-failure",
                default_order=["zeta.md", "beta.md", "epsilon.md"],
                replay_order=["zeta.md", "beta.md", "epsilon.md"],
                smart_query_replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: alpha.md != zeta.md",
            ),
        ]
        for report in reports:
            report["cache_reset"]["best_matches"]["reset_order"] = {
                "run_label": "run-1",
                "first_divergence": "#1: beta.md != epsilon.md",
                "split_value_preview": "epsilon.md, beta.md, zeta.md",
            }

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_exact_smart_query_default_and_replay_alignment_with_reset_snapback_without_exact_maintained_reset_order_state_present"
            ]
        )
        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_exact_smart_query_default_and_replay_alignment_with_reset_snapback_without_exact_maintained_reset_order_state_and_separate_non_exact_reset_snapback_present"
            ]
        )
        self.assertIn(
            "locally green reset-snapback row still lacks exact maintained cache-reset-order overlap",
            rendered,
        )
        self.assertIn(
            "selector note: the same checked family also keeps the reset-side residual explicit: even on the locally green reset-snapback row where qmd default and qmd replay already exact-match smart-query and qmd-after-reset returns to that same smart-query/default row, no bundle in that green row exact-matches maintained cache-reset order, and a separate non-exact sibling row still snaps qmd-after-reset back there too, so the remaining reset seam is maintained reset-family drift rather than a local qmd-after-reset mismatch",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_separate_stable_reset_and_shared_best_alignment_states(self) -> None:
        reports = [
            self._report(
                bundle_label="split-stable-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-stable-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-shared-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-shared-b",
                default_order=["beta.md", "zeta.md", "epsilon.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:effective+retrieval",
                revealed_query_two="lex: importance of effective retrieval",
                typed_plan_query_two="lex: importance of effective retrieval",
                default_order_divergence="#1: epsilon.md != beta.md",
            ),
        ]
        reports[0]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [{"family_id": "query-document-second-query-family-1", "run_labels": ["run-1"], "value_preview": "vec: definition of retrieval and its significance"}],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [{"family_id": "revealed-second-typed-query-family-1", "run_labels": ["run-1"], "value_preview": "vec: definition of retrieval and its significance"}],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [{"family_id": "typed-plan-second-non-hyde-query-family-1", "run_labels": ["run-1"], "value_preview": "vec: definition of retrieval and its significance"}],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        reports[1]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [{"family_id": "query-document-second-query-family-2", "run_labels": ["run-1"], "value_preview": "lex: importance of retrieval in practice"}],
                "run_to_family_id": {"run-1": "query-document-second-query-family-2"},
            },
            "revealed_second_typed_query": {
                "families": [{"family_id": "revealed-second-typed-query-family-2", "run_labels": ["run-1"], "value_preview": "lex: importance of retrieval in practice"}],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-2"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [{"family_id": "typed-plan-second-non-hyde-query-family-2", "run_labels": ["run-1"], "value_preview": "lex: importance of retrieval in practice"}],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-2"},
            },
        }
        shared_best_summary = {
            "query_document_second_query": {
                "families": [{"family_id": "query-document-second-query-family-3", "run_labels": ["run-1"], "value_preview": "vec: definition of retrieval and its significance"}],
                "run_to_family_id": {"run-1": "query-document-second-query-family-3"},
            },
            "revealed_second_typed_query": {
                "families": [{"family_id": "revealed-second-typed-query-family-3", "run_labels": ["run-1"], "value_preview": "vec: definition of retrieval and its significance"}],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-3"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [{"family_id": "typed-plan-second-non-hyde-query-family-3", "run_labels": ["run-1"], "value_preview": "vec: definition of retrieval and its significance"}],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-3"},
            },
        }
        reports[2]["maintained_family_summary"] = shared_best_summary
        reports[3]["maintained_family_summary"] = shared_best_summary

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_query_two_fanout_with_separate_stable_reset_order_and_shared_non_exact_maintained_query_two_family_states_present"
            ]
        )
        self.assertIn(
            "selector note: the checked smart-query/default-order alignment family still splits the two sharper non-closing subcases across different rows: at least one shared alignment state keeps stable raw cache-reset order across query-#2 fanout, and at least one shared alignment state only best-matches one maintained query-#2 family across that fanout, but no single shared alignment row does both at once",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_separate_stable_reset_and_shared_exact_alignment_states(self) -> None:
        reports = [
            self._report(
                bundle_label="split-stable-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-stable-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-shared-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-shared-b",
                default_order=["beta.md", "zeta.md", "epsilon.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:effective+retrieval",
                revealed_query_two="lex: importance of effective retrieval",
                typed_plan_query_two="lex: importance of effective retrieval",
                default_order_divergence="#1: epsilon.md != beta.md",
            ),
        ]
        reports[0]["family_summary"].update(
            {
                "split_query_document_second_query_exact_family_id": "query-document-second-query-family-1",
                "split_revealed_second_typed_query_exact_family_id": "revealed-second-typed-query-family-1",
                "split_typed_plan_second_non_hyde_query_exact_family_id": "typed-plan-second-non-hyde-query-family-1",
            }
        )
        reports[0]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [{"family_id": "query-document-second-query-family-1", "run_labels": ["run-1"], "value_preview": "lex: importance of retrieval"}],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [{"family_id": "revealed-second-typed-query-family-1", "run_labels": ["run-1"], "value_preview": "lex: importance of retrieval"}],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [{"family_id": "typed-plan-second-non-hyde-query-family-1", "run_labels": ["run-1"], "value_preview": "lex: importance of retrieval"}],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        reports[1]["family_summary"].update(
            {
                "split_query_document_second_query_exact_family_id": "query-document-second-query-family-2",
                "split_revealed_second_typed_query_exact_family_id": "revealed-second-typed-query-family-2",
                "split_typed_plan_second_non_hyde_query_exact_family_id": "typed-plan-second-non-hyde-query-family-2",
            }
        )
        reports[1]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [{"family_id": "query-document-second-query-family-2", "run_labels": ["run-2"], "value_preview": "vec: definition of retrieval and its importance"}],
                "run_to_family_id": {"run-2": "query-document-second-query-family-2"},
            },
            "revealed_second_typed_query": {
                "families": [{"family_id": "revealed-second-typed-query-family-2", "run_labels": ["run-2"], "value_preview": "vec: definition of retrieval and its importance"}],
                "run_to_family_id": {"run-2": "revealed-second-typed-query-family-2"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [{"family_id": "typed-plan-second-non-hyde-query-family-2", "run_labels": ["run-2"], "value_preview": "vec: definition of retrieval and its importance"}],
                "run_to_family_id": {"run-2": "typed-plan-second-non-hyde-query-family-2"},
            },
        }
        shared_exact_summary = {
            "query_document_second_query": {
                "families": [{"family_id": "query-document-second-query-family-3", "run_labels": ["run-3"], "value_preview": "vec: definition of retrieval in data processing"}],
                "run_to_family_id": {"run-3": "query-document-second-query-family-3"},
            },
            "revealed_second_typed_query": {
                "families": [{"family_id": "revealed-second-typed-query-family-3", "run_labels": ["run-3"], "value_preview": "vec: definition of retrieval in data processing"}],
                "run_to_family_id": {"run-3": "revealed-second-typed-query-family-3"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [{"family_id": "typed-plan-second-non-hyde-query-family-3", "run_labels": ["run-3"], "value_preview": "vec: definition of retrieval in data processing"}],
                "run_to_family_id": {"run-3": "typed-plan-second-non-hyde-query-family-3"},
            },
        }
        for report in reports[2:]:
            report["family_summary"].update(
                {
                    "split_query_document_second_query_exact_family_id": "query-document-second-query-family-3",
                    "split_revealed_second_typed_query_exact_family_id": "revealed-second-typed-query-family-3",
                    "split_typed_plan_second_non_hyde_query_exact_family_id": "typed-plan-second-non-hyde-query-family-3",
                }
            )
            report["maintained_family_summary"] = shared_exact_summary

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_query_two_fanout_with_separate_stable_reset_order_and_shared_maintained_query_two_family_states_present"
            ]
        )
        self.assertFalse(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_query_two_fanout_with_separate_stable_reset_order_and_shared_non_exact_maintained_query_two_family_states_present"
            ]
        )
        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_query_two_fanout_with_separate_stable_reset_order_and_shared_exact_maintained_query_two_family_states_present"
            ]
        )
        self.assertIn(
            "selector note: the checked smart-query/default-order alignment family still splits the two sharper non-closing subcases across different rows: at least one shared alignment state keeps stable raw cache-reset order across query-#2 fanout, and at least one shared alignment state still exact-matches one maintained query-#2 family across that fanout, but no single shared alignment row does both at once",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_stable_raw_cache_reset_order_note(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["beta.md", "zeta.md", "epsilon.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="#1: epsilon.md != beta.md",
            ),
        ]

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(summary["stable_reset_order_with_default_query_two_fanout_present"])
        self.assertIn(
            "selector note: the same-path split bundles can still keep one raw cache-reset order state while qmd default order and default query #2 fan out, so stable raw cache-reset order is also non-closing evidence for the upstream selector",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_stable_raw_cache_reset_order_note_with_maintained_family_annotations(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["beta.md", "zeta.md", "epsilon.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="#1: epsilon.md != beta.md",
            ),
        ]
        reports[0]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            summary[
                "stable_reset_order_with_default_query_two_fanout_with_non_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertIn(
            "selector note: the same-path split bundles can still keep one raw cache-reset order state while qmd default order and default query #2 fan out and only best-match maintained query-#2 families, so stable raw cache-reset order is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_reset_order_default_order_query_two_fanout(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["beta.md", "zeta.md", "epsilon.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="#1: epsilon.md != beta.md",
            ),
        ]

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        correlation = summary["reset_order_default_order_query_two_correlation"]
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            correlation["shared_reset_order_state_default_order_query_two_fanout_present"]
        )
        self.assertIn("cache-reset-order/default-order/query-#2 fanout:", rendered)
        self.assertIn(
            "epsilon.md, beta.md, zeta.md [split-a, split-b] -> default/query-#2: best run-1 (none) :: epsilon.md, beta.md, zeta.md [split-a] => aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-a]",
            rendered,
        )
        self.assertIn(
            "best run-1 (#1: epsilon.md != beta.md) :: beta.md, zeta.md, epsilon.md [split-b] => aligned vec:definition+retrieval+data :: request=vec:definition+retrieval+data; revealed=vec: definition of retrieval in data processing; typed-plan=vec: definition of retrieval in data processing [split-b]",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared cache-reset order state still spans conflicting default-order states and conflicting internally aligned query-#2 branches, so exact raw cache-reset-order overlap is also non-closing evidence for the upstream selector",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_reset_order_default_order_query_two_fanout_with_reset_query_two_fanout(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                reset_request_query_two="vec:definition+importance+retrieval",
                reset_revealed_query_two="vec: definition of retrieval and its importance",
                reset_typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["beta.md", "zeta.md", "epsilon.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                reset_request_query_two="lex:importance+effective+retrieval",
                reset_revealed_query_two="lex: importance of effective retrieval",
                reset_typed_plan_query_two="lex: importance of effective retrieval",
                default_order_divergence="#1: epsilon.md != beta.md",
            ),
        ]

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        correlation = summary["reset_order_default_order_query_two_correlation"]
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            correlation[
                "shared_reset_order_state_default_order_query_two_reset_query_two_fanout_present"
            ]
        )
        self.assertIn(
            "aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-a] -> cache-reset query-#2: aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-a]",
            rendered,
        )
        self.assertIn(
            "aligned vec:definition+retrieval+data :: request=vec:definition+retrieval+data; revealed=vec: definition of retrieval in data processing; typed-plan=vec: definition of retrieval in data processing [split-b] -> cache-reset query-#2: aligned lex:importance+retrieval+efficiency :: request=lex:importance+effective+retrieval; revealed=lex: importance of effective retrieval; typed-plan=lex: importance of effective retrieval [split-b]",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared cache-reset order state still spans conflicting default-order states, conflicting internally aligned query-#2 branches, and conflicting cache-reset query #2 branches, so exact raw cache-reset-order overlap is also non-closing evidence for the reset-side selector",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_reset_order_default_order_query_two_fanout_with_maintained_family_annotations(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["beta.md", "zeta.md", "epsilon.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="#1: epsilon.md != beta.md",
            ),
        ]
        reports[0]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        reports[1]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-2",
                        "run_labels": ["run-2"],
                        "value_preview": "lex: importance of retrieval and research",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-2"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-2",
                        "run_labels": ["run-2"],
                        "value_preview": "lex: importance of retrieval and research",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-2"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-2",
                        "run_labels": ["run-2"],
                        "value_preview": "lex: importance of retrieval and research",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-2"},
            },
        }
        reports[1]["branch_selector_summary"] = {
            "entries": [
                {
                    "surface": "default-order",
                    "family_id": "maintained-order-family-1",
                }
            ]
        }

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        correlation = summary["reset_order_default_order_query_two_correlation"]
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            correlation[
                "shared_reset_order_state_default_order_query_two_maintained_query_two_family_fanout_present"
            ]
        )
        self.assertIn(
            "epsilon.md, beta.md, zeta.md [split-a, split-b] -> default/query-#2: best run-1 (none) :: epsilon.md, beta.md, zeta.md [split-a] => aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-a] -> maintained query-#2 families: request=best query-document-second-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; revealed=best revealed-second-typed-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; typed-plan=best typed-plan-second-non-hyde-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance [split-a]",
            rendered,
        )
        self.assertIn(
            "best run-1 (#1: epsilon.md != beta.md) :: beta.md, zeta.md, epsilon.md [split-b] => aligned vec:definition+retrieval+data :: request=vec:definition+retrieval+data; revealed=vec: definition of retrieval in data processing; typed-plan=vec: definition of retrieval in data processing [split-b] -> maintained query-#2 families: request=best query-document-second-query-family-2 [run-2] (#1: ...) :: lex: importance of retrieval and research; revealed=best revealed-second-typed-query-family-2 [run-2] (#1: ...) :: lex: importance of retrieval and research; typed-plan=best typed-plan-second-non-hyde-query-family-2 [run-2] (#1: ...) :: lex: importance of retrieval and research [split-b]",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared cache-reset order state still spans conflicting default-order states, conflicting internally aligned query-#2 branches, and conflicting maintained query-#2 family annotations, so exact raw cache-reset-order overlap is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_reset_order_default_order_query_two_reset_query_two_fanout_with_maintained_family_annotations(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                reset_request_query_two="vec:definition+importance+retrieval",
                reset_revealed_query_two="vec: definition of retrieval and its importance",
                reset_typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["beta.md", "zeta.md", "epsilon.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                reset_request_query_two="lex:importance+effective+retrieval",
                reset_revealed_query_two="lex: importance of effective retrieval",
                reset_typed_plan_query_two="lex: importance of effective retrieval",
                default_order_divergence="#1: epsilon.md != beta.md",
            ),
        ]
        reports[0]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        correlation = summary["reset_order_default_order_query_two_correlation"]
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            correlation[
                "shared_reset_order_state_default_order_query_two_reset_query_two_fanout_with_non_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertIn(
            "cache-reset query-#2: aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-a] -> maintained query-#2 families: request=best query-document-second-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; revealed=best revealed-second-typed-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; typed-plan=best typed-plan-second-non-hyde-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance [split-a]",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared cache-reset order state still spans conflicting default-order states, conflicting internally aligned query-#2 branches, and conflicting cache-reset query #2 branches while only best-matching maintained query-#2 families, so exact raw cache-reset-order overlap is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_reset_order_default_order_query_two_reset_query_two_fanout_with_exact_maintained_family_fanout(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                reset_request_query_two="vec:definition+importance+retrieval",
                reset_revealed_query_two="vec: definition of retrieval and its importance",
                reset_typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["beta.md", "zeta.md", "epsilon.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                reset_request_query_two="lex:importance+effective+retrieval",
                reset_revealed_query_two="lex: importance of effective retrieval",
                reset_typed_plan_query_two="lex: importance of effective retrieval",
                default_order_divergence="#1: epsilon.md != beta.md",
            ),
        ]
        reports[0]["family_summary"].update(
            {
                "split_query_document_second_query_exact_family_id": "query-document-second-query-family-1",
                "split_revealed_second_typed_query_exact_family_id": "revealed-second-typed-query-family-1",
                "split_typed_plan_second_non_hyde_query_exact_family_id": "typed-plan-second-non-hyde-query-family-1",
            }
        )
        reports[0]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its importance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its importance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its importance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        reports[1]["family_summary"].update(
            {
                "split_query_document_second_query_exact_family_id": "query-document-second-query-family-2",
                "split_revealed_second_typed_query_exact_family_id": "revealed-second-typed-query-family-2",
                "split_typed_plan_second_non_hyde_query_exact_family_id": "typed-plan-second-non-hyde-query-family-2",
            }
        )
        reports[1]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-2",
                        "run_labels": ["run-2"],
                        "value_preview": "vec: definition of retrieval in data processing",
                    }
                ],
                "run_to_family_id": {"run-2": "query-document-second-query-family-2"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-2",
                        "run_labels": ["run-2"],
                        "value_preview": "vec: definition of retrieval in data processing",
                    }
                ],
                "run_to_family_id": {"run-2": "revealed-second-typed-query-family-2"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-2",
                        "run_labels": ["run-2"],
                        "value_preview": "vec: definition of retrieval in data processing",
                    }
                ],
                "run_to_family_id": {"run-2": "typed-plan-second-non-hyde-query-family-2"},
            },
        }

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        correlation = summary["reset_order_default_order_query_two_correlation"]
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            correlation[
                "shared_reset_order_state_default_order_query_two_reset_query_two_maintained_query_two_family_fanout_present"
            ]
        )
        self.assertIn(
            "cache-reset query-#2: aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-a] -> maintained query-#2 families: request=exact query-document-second-query-family-1 [run-1] :: vec: definition of retrieval and its importance; revealed=exact revealed-second-typed-query-family-1 [run-1] :: vec: definition of retrieval and its importance; typed-plan=exact typed-plan-second-non-hyde-query-family-1 [run-1] :: vec: definition of retrieval and its importance [split-a]",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared cache-reset order state still spans conflicting default-order states, conflicting internally aligned query-#2 branches, conflicting cache-reset query #2 branches, and conflicting maintained query-#2 family annotations, so exact raw cache-reset-order overlap is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_default_order_query_two_fanout(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-c",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
        ]
        reports[0]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        reports[1]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-2",
                        "run_labels": ["run-2"],
                        "value_preview": "lex: importance of retrieval and research",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-2"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-2",
                        "run_labels": ["run-2"],
                        "value_preview": "lex: importance of retrieval and research",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-2"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-2",
                        "run_labels": ["run-2"],
                        "value_preview": "lex: importance of retrieval and research",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-2"},
            },
        }

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertIn("default-order/query-#2 coupling:", rendered)
        self.assertIn(
            "best run-1 (none) :: epsilon.md, beta.md, zeta.md [split-a, split-c] -> aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-a]; aligned vec:definition+retrieval+data :: request=vec:definition+retrieval+data; revealed=vec: definition of retrieval in data processing; typed-plan=vec: definition of retrieval in data processing [split-c] -> maintained query-#2 families: request=best query-document-second-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; revealed=best revealed-second-typed-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; typed-plan=best typed-plan-second-non-hyde-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance [split-a]; request=best query-document-second-query-family-2 [run-2] (#1: ...) :: lex: importance of retrieval and research; revealed=best revealed-second-typed-query-family-2 [run-2] (#1: ...) :: lex: importance of retrieval and research; typed-plan=best typed-plan-second-non-hyde-query-family-2 [run-2] (#1: ...) :: lex: importance of retrieval and research [split-c]",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared default-order state still fans out across conflicting internally aligned query-#2 branches, so final-order overlap is also non-closing evidence for the upstream selector",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared default-order state still fans out across conflicting maintained query-#2 family annotations, so final-order overlap is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_default_order_query_two_reset_order_fanout(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
        ]

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        self.assertTrue(
            summary["default_order_query_two_reset_order_correlation"][
                "shared_default_order_state_query_two_reset_order_coupled_present"
            ]
        )
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertIn("default-order/query-#2/reset-order fanout:", rendered)
        self.assertIn(
            "best run-1 (none) :: epsilon.md, beta.md, zeta.md [split-a, split-b] (branch coupling: one-to-one query-#2→cache-reset-order) -> aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-a] => cache-reset: beta.md, epsilon.md, zeta.md [split-a]",
            rendered,
        )
        self.assertIn(
            "aligned vec:definition+retrieval+data :: request=vec:definition+retrieval+data; revealed=vec: definition of retrieval in data processing; typed-plan=vec: definition of retrieval in data processing [split-b] => cache-reset: epsilon.md, beta.md, zeta.md [split-b]",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared default-order state still spans conflicting internally aligned query-#2 branches and conflicting cache-reset order states, so exact maintained-order overlap is also non-closing evidence for the upstream selector",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared default-order state still keeps each conflicting query-#2 branch on its own cache-reset order, so even one-to-one query-#2→cache-reset-order coupling is also non-closing evidence for the upstream selector",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_default_order_query_two_reset_order_fanout_with_branch_local_maintained_family_annotations(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
        ]
        reports[0]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        reports[1]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-2",
                        "run_labels": ["run-2"],
                        "value_preview": "lex: importance of retrieval and research",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-2"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-2",
                        "run_labels": ["run-2"],
                        "value_preview": "lex: importance of retrieval and research",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-2"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-2",
                        "run_labels": ["run-2"],
                        "value_preview": "lex: importance of retrieval and research",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-2"},
            },
        }

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        self.assertTrue(
            summary["default_order_query_two_reset_order_correlation"][
                "shared_default_order_state_query_two_reset_order_coupled_with_non_exact_maintained_query_two_family_state_present"
            ]
        )
        correlation_states = summary["default_order_query_two_reset_order_correlation"]["states"]
        query_two_states = correlation_states[0]["query_two_states"]
        self.assertEqual(
            query_two_states[0]["maintained_query_two_family_states"][0]["bundle_labels"],
            ["split-a"],
        )
        self.assertEqual(
            query_two_states[1]["maintained_query_two_family_states"][0]["bundle_labels"],
            ["split-b"],
        )

        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertIn(
            "best run-1 (none) :: epsilon.md, beta.md, zeta.md [split-a, split-b] (branch coupling: one-to-one query-#2→cache-reset-order) -> aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-a] => cache-reset: beta.md, epsilon.md, zeta.md [split-a] -> maintained query-#2 families: request=best query-document-second-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; revealed=best revealed-second-typed-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; typed-plan=best typed-plan-second-non-hyde-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance [split-a]",
            rendered,
        )
        self.assertIn(
            "aligned vec:definition+retrieval+data :: request=vec:definition+retrieval+data; revealed=vec: definition of retrieval in data processing; typed-plan=vec: definition of retrieval in data processing [split-b] => cache-reset: epsilon.md, beta.md, zeta.md [split-b] -> maintained query-#2 families: request=best query-document-second-query-family-2 [run-2] (#1: ...) :: lex: importance of retrieval and research; revealed=best revealed-second-typed-query-family-2 [run-2] (#1: ...) :: lex: importance of retrieval and research; typed-plan=best typed-plan-second-non-hyde-query-family-2 [run-2] (#1: ...) :: lex: importance of retrieval and research [split-b]",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared default-order state still spans conflicting internally aligned query-#2 branches and conflicting cache-reset order states while only best-matching maintained query-#2 families, so exact maintained-order overlap is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared default-order state still keeps each conflicting query-#2 branch on its own cache-reset order while only best-matching maintained query-#2 families, so even one-to-one query-#2→cache-reset-order coupling is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_default_order_query_two_reset_order_fanout_with_shared_exact_maintained_family(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
        ]
        shared_exact_summary = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        for report in reports:
            report["family_summary"].update(
                {
                    "split_query_document_second_query_exact_family_id": "query-document-second-query-family-1",
                    "split_revealed_second_typed_query_exact_family_id": "revealed-second-typed-query-family-1",
                    "split_typed_plan_second_non_hyde_query_exact_family_id": "typed-plan-second-non-hyde-query-family-1",
                }
            )
            report["maintained_family_summary"] = shared_exact_summary

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        self.assertTrue(
            summary["default_order_query_two_reset_order_correlation"][
                "shared_default_order_state_query_two_reset_order_coupled_with_shared_exact_maintained_query_two_family_state_present"
            ]
        )

        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertIn(
            "(shared exact maintained family across query-#2/reset-order fanout)",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared default-order state still spans conflicting internally aligned query-#2 branches and conflicting cache-reset order states while exact-matching one maintained query-#2 family across that fanout, so exact maintained-order overlap is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared default-order state still keeps each conflicting query-#2 branch on its own cache-reset order while exact-matching one maintained query-#2 family across that fanout, so even one-to-one query-#2→cache-reset-order coupling is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_runtime_env_query_two_fanout(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
            self._report(
                bundle_label="split-c",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
        ]

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertIn("runtime-env/query-#2 coupling:", rendered)
        self.assertIn(
            "HOME=same-value, PWD=same-value [split-a, split-c] -> aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-a]; aligned vec:definition+retrieval+data :: request=vec:definition+retrieval+data; revealed=vec: definition of retrieval in data processing; typed-plan=vec: definition of retrieval in data processing [split-c]",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared runtime-env path state still fans out across conflicting internally aligned query-#2 branches, so the remaining HOME/XDG path drift is also non-closing evidence for the upstream selector",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_runtime_env_default_order_query_two_fanout_with_maintained_family_annotations(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
        ]
        reports[0]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        reports[1]["maintained_family_summary"] = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-2",
                        "run_labels": ["run-2"],
                        "value_preview": "lex: importance of retrieval and research",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-2"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-2",
                        "run_labels": ["run-2"],
                        "value_preview": "lex: importance of retrieval and research",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-2"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-2",
                        "run_labels": ["run-2"],
                        "value_preview": "lex: importance of retrieval and research",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-2"},
            },
        }

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        correlation = summary["runtime_env_default_order_query_two_correlation"]
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(correlation["shared_runtime_env_state_default_order_query_two_fanout_present"])
        self.assertIn("runtime-env/default-order/query-#2 fanout:", rendered)
        self.assertIn(
            "HOME=same-value, PWD=same-value [split-a, split-b] -> default/query-#2: best run-1 (#1: epsilon.md != zeta.md) :: zeta.md, epsilon.md, beta.md [split-a] => aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-a] -> cache-reset order: <none> [split-a] -> smart-query/default-order alignment: exact smart-query default-order match :: smart-query=zeta.md, epsilon.md, beta.md [split-a] -> maintained query-#2 families: request=best query-document-second-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; revealed=best revealed-second-typed-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; typed-plan=best typed-plan-second-non-hyde-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance [split-a]; best run-1 (none) :: epsilon.md, beta.md, zeta.md [split-b] => aligned vec:definition+retrieval+data :: request=vec:definition+retrieval+data; revealed=vec: definition of retrieval in data processing; typed-plan=vec: definition of retrieval in data processing [split-b] -> cache-reset order: <none> [split-b] -> smart-query/default-order alignment: mismatch vs smart-query :: smart-query=zeta.md, epsilon.md, beta.md [split-b] -> maintained query-#2 families: request=best query-document-second-query-family-2 [run-2] (#1: ...) :: lex: importance of retrieval and research; revealed=best revealed-second-typed-query-family-2 [run-2] (#1: ...) :: lex: importance of retrieval and research; typed-plan=best typed-plan-second-non-hyde-query-family-2 [run-2] (#1: ...) :: lex: importance of retrieval and research [split-b]",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared runtime-env path state still spans conflicting default-order states and conflicting internally aligned query-#2 branches while only best-matching maintained query-#2 families, so even stable runtime-env focus is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_runtime_env_default_order_query_two_shared_query_document_source(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
        ]

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        correlation = summary["runtime_env_default_order_query_two_correlation"]
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(correlation["shared_runtime_env_state_default_order_query_two_fanout_present"])
        self.assertTrue(
            correlation[
                "shared_runtime_env_state_default_order_query_two_fanout_with_shared_query_document_source_state_present"
            ]
        )
        self.assertFalse(
            correlation[
                "shared_runtime_env_state_default_order_query_two_stable_reset_order_and_shared_query_document_source_state_present"
            ]
        )
        self.assertIn(
            "-> query-document source: exact query-document-source-family-1 :: qmd-state-typed-plan [split-a, split-b]",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared runtime-env path state still spans conflicting default-order states and conflicting internally aligned query-#2 branches while those bundles still share one replay/query-document source state, so even stable runtime-env focus plus stable replay-source provenance is also non-closing evidence for the host-sensitive upstream selector",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_runtime_env_default_order_query_two_shared_query_document_source_with_shared_best_maintained_family(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
        ]
        shared_best_summary = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        for report in reports:
            report["maintained_family_summary"] = shared_best_summary

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        correlation = summary["runtime_env_default_order_query_two_correlation"]
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            correlation[
                "shared_runtime_env_state_default_order_query_two_fanout_with_shared_query_document_source_and_shared_non_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertIn(
            "(shared replay/query-document source across default/query-#2 fanout; shared best maintained family across default/query-#2 fanout)",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared runtime-env path state still spans conflicting default-order states and conflicting internally aligned query-#2 branches while those bundles still share one replay/query-document source state and only best-match one maintained query-#2 family across that fanout, so even stable runtime-env focus plus stable replay-source provenance plus one shared best maintained-family overlap is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_smart_query_alignment_shared_query_document_source_with_shared_best_maintained_family(self) -> None:
        reports = [
            self._report(
                bundle_label="split-green-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-green-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
        ]
        shared_best_summary = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        for report in reports:
            report["maintained_family_summary"] = shared_best_summary

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_query_two_fanout_with_shared_query_document_source_and_shared_non_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertIn(
            "| query-document source: exact query-document-source-family-1 :: qmd-state-typed-plan [split-green-a, split-green-b]",
            rendered,
        )
        self.assertIn(
            "shared replay/query-document source across query-#2 fanout; exact smart-query/qmd-replay overlap across query-#2 fanout; shared best maintained family across query-#2 fanout",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared smart-query/default-order alignment state still spans conflicting internally aligned query-#2 branches while those bundles still share one replay/query-document source state and only best-match one maintained query-#2 family across that fanout, so even smart-query/default-order alignment plus stable replay-source provenance plus one shared best maintained-family overlap is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_smart_query_alignment_shared_query_document_source_with_shared_exact_maintained_family(self) -> None:
        reports = [
            self._report(
                bundle_label="split-green-a",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="lex:importance+retrieval",
                revealed_query_two="lex: importance of retrieval",
                typed_plan_query_two="lex: importance of retrieval",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
            self._report(
                bundle_label="split-green-b",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
            ),
        ]
        shared_exact_summary = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        for report in reports:
            report["family_summary"].update(
                {
                    "split_query_document_second_query_exact_family_id": "query-document-second-query-family-1",
                    "split_revealed_second_typed_query_exact_family_id": "revealed-second-typed-query-family-1",
                    "split_typed_plan_second_non_hyde_query_exact_family_id": "typed-plan-second-non-hyde-query-family-1",
                }
            )
            report["maintained_family_summary"] = shared_exact_summary

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            summary["smart_query_default_alignment"][
                "shared_smart_query_alignment_query_two_fanout_with_shared_query_document_source_and_shared_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertIn(
            "| query-document source: exact query-document-source-family-1 :: qmd-state-typed-plan [split-green-a, split-green-b]",
            rendered,
        )
        self.assertIn(
            "shared replay/query-document source across query-#2 fanout; exact smart-query/qmd-replay overlap across query-#2 fanout; shared exact maintained family across query-#2 fanout",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared smart-query/default-order alignment state still spans conflicting internally aligned query-#2 branches while those bundles still share one replay/query-document source state and still exact-match one maintained query-#2 family across that fanout, so even smart-query/default-order alignment plus stable replay-source provenance plus shared exact maintained-family overlap is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_runtime_env_default_order_query_two_stable_reset_order(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
            self._report(
                bundle_label="split-c",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
        ]

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        correlation = summary["runtime_env_default_order_query_two_correlation"]
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(correlation["shared_runtime_env_state_default_order_query_two_fanout_present"])
        self.assertTrue(
            correlation[
                "shared_runtime_env_state_default_order_query_two_stable_reset_order_present"
            ]
        )
        self.assertIn("stable cache-reset order across query-#2 fanout", rendered)
        self.assertIn(
            "selector note: at least one shared runtime-env path state still spans conflicting default-order states and conflicting internally aligned query-#2 branches while a shared default-order row already keeps stable raw cache-reset order across that query-#2 fanout, so even stable runtime-env focus plus stable raw cache-reset order is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_runtime_env_default_order_query_two_stable_reset_order_with_shared_best_maintained_family(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
            self._report(
                bundle_label="split-c",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
        ]
        shared_best_summary = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        for report in reports:
            report["maintained_family_summary"] = shared_best_summary

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        correlation = summary["runtime_env_default_order_query_two_correlation"]
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            correlation[
                "shared_runtime_env_state_default_order_query_two_stable_reset_order_and_shared_non_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertIn(
            "selector note: at least one shared runtime-env path state still spans conflicting default-order states and conflicting internally aligned query-#2 branches while a shared default-order row already keeps stable raw cache-reset order and those branches only best-match one maintained query-#2 family across that fanout, so even stable runtime-env focus plus stable raw cache-reset order plus one shared best maintained-family overlap is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_runtime_env_default_order_query_two_stable_reset_order_with_shared_exact_maintained_family(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
            self._report(
                bundle_label="split-c",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["zeta.md", "epsilon.md", "beta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
        ]
        shared_exact_summary = {
            "query_document_second_query": {
                "families": [
                    {
                        "family_id": "query-document-second-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
            },
            "revealed_second_typed_query": {
                "families": [
                    {
                        "family_id": "revealed-second-typed-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
            },
            "typed_plan_second_non_hyde_query": {
                "families": [
                    {
                        "family_id": "typed-plan-second-non-hyde-query-family-1",
                        "run_labels": ["run-1"],
                        "value_preview": "vec: definition of retrieval and its significance",
                    }
                ],
                "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
            },
        }
        for report in reports:
            report["family_summary"].update(
                {
                    "split_query_document_second_query_exact_family_id": "query-document-second-query-family-1",
                    "split_revealed_second_typed_query_exact_family_id": "revealed-second-typed-query-family-1",
                    "split_typed_plan_second_non_hyde_query_exact_family_id": "typed-plan-second-non-hyde-query-family-1",
                }
            )
            report["maintained_family_summary"] = shared_exact_summary

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        correlation = summary["runtime_env_default_order_query_two_correlation"]
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            correlation[
                "shared_runtime_env_state_default_order_query_two_stable_reset_order_and_shared_exact_maintained_query_two_family_state_present"
            ]
        )
        self.assertIn(
            "(stable cache-reset order across query-#2 fanout; shared exact maintained family across query-#2 fanout)",
            rendered,
        )
        self.assertIn(
            "selector note: at least one shared runtime-env path state still spans conflicting default-order states and conflicting internally aligned query-#2 branches while a shared default-order row already keeps stable raw cache-reset order and those branches still exact-match one maintained query-#2 family across that fanout, so even stable runtime-env focus plus stable raw cache-reset order plus shared exact maintained-family overlap is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_runtime_env_default_order_query_two_reset_order_coupling(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
            self._report(
                bundle_label="split-c",
                default_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="#1: epsilon.md != zeta.md",
                semantic_focus_paths={
                    "runtime_env": {
                        "HOME": "same-value",
                        "PWD": "same-value",
                    }
                },
            ),
        ]

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        correlation = summary["runtime_env_default_order_query_two_correlation"]
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(correlation["shared_runtime_env_state_default_order_query_two_fanout_present"])
        self.assertTrue(
            correlation[
                "shared_runtime_env_state_default_order_query_two_reset_order_coupled_present"
            ]
        )
        self.assertIn(
            "aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-a] -> cache-reset order: beta.md, epsilon.md, zeta.md [split-a]",
            rendered,
        )
        self.assertIn(
            "aligned vec:definition+retrieval+data :: request=vec:definition+retrieval+data; revealed=vec: definition of retrieval in data processing; typed-plan=vec: definition of retrieval in data processing [split-b] -> cache-reset order: epsilon.md, beta.md, zeta.md [split-b]",
            rendered,
        )
        self.assertIn("(one-to-one query-#2→cache-reset-order)", rendered)
        self.assertIn(
            "selector note: at least one shared runtime-env path state still spans conflicting default-order states and conflicting internally aligned query-#2 branches while a shared default-order row already keeps one-to-one query-#2→cache-reset-order coupling, so even stable runtime-env focus still leaves an exposed reset-branch residual under the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_query_two_multi_order_fanout(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["epsilon.md", "zeta.md", "beta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
        ]

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertIn("query-#2/order-family fanout:", rendered)
        self.assertIn(
            "aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-a, split-b] (order-fanout: replay + cache-reset) -> default: epsilon.md, beta.md, zeta.md [split-a, split-b] | replay: epsilon.md, beta.md, zeta.md [split-a]; epsilon.md, zeta.md, beta.md [split-b] | cache-reset: epsilon.md, beta.md, zeta.md [split-a]; beta.md, epsilon.md, zeta.md [split-b]",
            rendered,
        )
        self.assertIn(
            "selector note: at least one internally aligned query-#2 state still fans out across multiple default/replay/reset order families, so exact aligned query-#2 overlap is also non-closing evidence for the upstream selector",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_query_two_multi_order_fanout_with_maintained_family_annotations(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["epsilon.md", "beta.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["epsilon.md", "zeta.md", "beta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
        ]
        for report in reports:
            report["maintained_family_summary"] = {
                "query_document_second_query": {
                    "families": [
                        {
                            "family_id": "query-document-second-query-family-1",
                            "run_labels": ["run-1"],
                            "value_preview": "vec: definition of retrieval and its significance",
                        }
                    ],
                    "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
                },
                "revealed_second_typed_query": {
                    "families": [
                        {
                            "family_id": "revealed-second-typed-query-family-1",
                            "run_labels": ["run-1"],
                            "value_preview": "vec: definition of retrieval and its significance",
                        }
                    ],
                    "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
                },
                "typed_plan_second_non_hyde_query": {
                    "families": [
                        {
                            "family_id": "typed-plan-second-non-hyde-query-family-1",
                            "run_labels": ["run-1"],
                            "value_preview": "vec: definition of retrieval and its significance",
                        }
                    ],
                    "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
                },
            }

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertIn(
            "aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-a, split-b] (order-fanout: replay + cache-reset) -> default: epsilon.md, beta.md, zeta.md [split-a, split-b] | replay: epsilon.md, beta.md, zeta.md [split-a]; epsilon.md, zeta.md, beta.md [split-b] | cache-reset: epsilon.md, beta.md, zeta.md [split-a]; beta.md, epsilon.md, zeta.md [split-b] -> maintained query-#2 families: request=best query-document-second-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; revealed=best revealed-second-typed-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; typed-plan=best typed-plan-second-non-hyde-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance [split-a, split-b]",
            rendered,
        )
        self.assertIn(
            "selector note: at least one internally aligned query-#2 state still fans out across multiple default/replay/reset order families while only best-matching maintained query-#2 families, so exact aligned query-#2 overlap is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_query_two_later_query_fanout(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                query_count=4,
                request_tail=["vec:importance+retrieval+used"],
                revealed_tail=["vec: importance of retrieval and how it is used"],
                typed_plan_tail=["vec: importance of retrieval and how it is used"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                query_count=5,
                request_tail=["vec:importance+retrieval+used", "vec:retrieval+contexts"],
                revealed_tail=[
                    "vec: importance of retrieval and how it is used",
                    "vec: retrieval in different contexts",
                ],
                typed_plan_tail=[
                    "vec: importance of retrieval and how it is used",
                    "vec: retrieval in different contexts",
                ],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
        ]

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertIn("query-#2/later-query fanout:", rendered)
        self.assertIn(
            "aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-a, split-b] (later-query fanout: query-count + request-tail + revealed-tail + typed-plan-tail) -> query-count: 4 [split-a]; 5 [split-b] | first-later-query (aligned): request: vec:importance+retrieval+used [split-a, split-b] | revealed: vec: importance of retrieval and how it is used [split-a, split-b] | typed-plan: vec:importance+retrieval+used [split-a, split-b] | request-tail: vec:importance+retrieval+used [split-a]; vec:importance+retrieval+used | vec:retrieval+contexts [split-b] | revealed-tail: vec: importance of retrieval and how it is used [split-a]; vec: importance of retrieval and how it is used | vec: retrieval in different contexts [split-b] | typed-plan-tail: vec:importance+retrieval+used [split-a]; vec:importance+retrieval+used | vec:retrieval+contexts [split-b]",
            rendered,
        )
        self.assertIn(
            "selector note: at least one internally aligned query-#2 state still fans out across later query-count or post-query-#2 query-tail families, so the surviving selector is not limited to choosing query #2 alone",
            rendered,
        )
        self.assertIn(
            "selector note: at least one internally aligned query-#2 state still stays aligned at the first post-query-#2 query while later query-count or deeper post-query-#2 tails fan out, so that same-path seam is visible only deeper in later-query drift rather than as an immediate later-query branch choice",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_tail_only_later_query_fanout_note(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+importance+retrieval+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+importance+retrieval+speculative"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:retrieval+development+speculative+understanding"],
                revealed_tail=[],
                typed_plan_tail=["hyde:retrieval+development+speculative+understanding"],
                request_query_two="vec:definition+importance+retrieval",
                revealed_query_two="vec: definition of retrieval and its importance",
                typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
        ]

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertIn(
            "aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-a, split-b] (later-query fanout: request-tail + typed-plan-tail) -> query-count: 4 [split-a, split-b] | first-later-query (branch fanout: request + typed-plan): request: hyde:definition+importance+retrieval+speculative [split-a]; hyde:retrieval+development+speculative+understanding [split-b] | revealed: <none> [split-a, split-b] | typed-plan: hyde:definition+importance+retrieval+speculative [split-a]; hyde:retrieval+development+speculative+understanding [split-b] | request-tail: hyde:definition+importance+retrieval+speculative [split-a]; hyde:retrieval+development+speculative+understanding [split-b] | revealed-tail: <none> [split-a, split-b] | typed-plan-tail: hyde:definition+importance+retrieval+speculative [split-a]; hyde:retrieval+development+speculative+understanding [split-b]",
            rendered,
        )
        self.assertIn(
            "selector note: at least one internally aligned query-#2 state already splits at the first post-query-#2 query across request/revealed/typed-plan later-query surfaces, so the active same-path seam is a later-query branch choice rather than only deeper tail drift",
            rendered,
        )
        self.assertIn(
            "selector note: at least one internally aligned query-#2 state still keeps query-count fixed while post-query-#2 tails fan out, so that branch stays explainable as later-tail drift rather than a later query-count split",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_query_two_later_query_order_family_fanout(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
        ]

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertIn("query-#2/later-query/order-family fanout:", rendered)
        self.assertIn(
            "aligned vec:definition+retrieval+data :: request=vec:definition+retrieval+data; revealed=vec: definition of retrieval in data processing; typed-plan=vec: definition of retrieval in data processing :: query-count: 4 | request-tail: hyde:definition+retrieval+data+speculative | revealed-tail: <none> | typed-plan-tail: hyde:definition+retrieval+data+speculative [split-a, split-b] (order-fanout: cache-reset only) -> default: epsilon.md, beta.md, zeta.md [split-a, split-b] | replay: beta.md, epsilon.md, zeta.md [split-a, split-b] | cache-reset: beta.md, epsilon.md, zeta.md [split-a]; epsilon.md, beta.md, zeta.md [split-b]",
            rendered,
        )
        self.assertIn(
            "selector note: at least one internally aligned query-#2 state still keeps query-count and post-query-#2 tails aligned while default/replay/reset order families fan out, so even a fully aligned later-query family is still non-closing evidence for the upstream selector",
            rendered,
        )
        self.assertIn(
            "selector note: at least one internally aligned query-#2 state still keeps later-query state aligned while default and replay order stay fixed but cache-reset order fans out, so the remaining direct-order drift is already isolated to the reset step",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_query_two_later_query_order_family_fanout_with_maintained_family_annotations(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
        ]
        for report in reports:
            report["maintained_family_summary"] = {
                "query_document_second_query": {
                    "families": [
                        {
                            "family_id": "query-document-second-query-family-1",
                            "run_labels": ["run-1"],
                            "value_preview": "vec: definition of retrieval and its significance",
                        }
                    ],
                    "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
                },
                "revealed_second_typed_query": {
                    "families": [
                        {
                            "family_id": "revealed-second-typed-query-family-1",
                            "run_labels": ["run-1"],
                            "value_preview": "vec: definition of retrieval and its significance",
                        }
                    ],
                    "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
                },
                "typed_plan_second_non_hyde_query": {
                    "families": [
                        {
                            "family_id": "typed-plan-second-non-hyde-query-family-1",
                            "run_labels": ["run-1"],
                            "value_preview": "vec: definition of retrieval and its significance",
                        }
                    ],
                    "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
                },
            }

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertIn(
            "aligned vec:definition+retrieval+data :: request=vec:definition+retrieval+data; revealed=vec: definition of retrieval in data processing; typed-plan=vec: definition of retrieval in data processing :: query-count: 4 | request-tail: hyde:definition+retrieval+data+speculative | revealed-tail: <none> | typed-plan-tail: hyde:definition+retrieval+data+speculative [split-a, split-b] (order-fanout: cache-reset only) -> default: epsilon.md, beta.md, zeta.md [split-a, split-b] | replay: beta.md, epsilon.md, zeta.md [split-a, split-b] | cache-reset: beta.md, epsilon.md, zeta.md [split-a]; epsilon.md, beta.md, zeta.md [split-b] -> maintained query-#2 families: request=best query-document-second-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; revealed=best revealed-second-typed-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; typed-plan=best typed-plan-second-non-hyde-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance [split-a, split-b]",
            rendered,
        )
        self.assertIn(
            "selector note: at least one internally aligned query-#2 state still keeps query-count and post-query-#2 tails aligned while default/replay/reset order families fan out and only best-matches maintained query-#2 families, so even a fully aligned later-query family is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_query_two_later_query_reset_query_two_fanout(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                reset_request_query_two="vec:definition+importance+retrieval",
                reset_revealed_query_two="vec: definition of retrieval and its importance",
                reset_typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
        ]

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertIn("query-#2/later-query/cache-reset-query-#2 fanout:", rendered)
        self.assertIn(
            "aligned vec:definition+retrieval+data :: request=vec:definition+retrieval+data; revealed=vec: definition of retrieval in data processing; typed-plan=vec: definition of retrieval in data processing :: query-count: 4 | request-tail: hyde:definition+retrieval+data+speculative | revealed-tail: <none> | typed-plan-tail: hyde:definition+retrieval+data+speculative [split-a, split-b] -> cache-reset query #2: missing [split-a]; aligned vec:definition+importance+retrieval :: request=vec:definition+importance+retrieval; revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-b]",
            rendered,
        )
        self.assertIn(
            "selector note: at least one internally aligned query-#2 state still keeps later-query state aligned while cache-reset query #2 itself fans out across revealed/typed-plan surfaces, so the reset residual is not limited to order selection alone",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_query_two_later_query_reset_query_two_fanout_with_maintained_family_annotations(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                reset_revealed_query_two="vec: definition of retrieval and its importance",
                reset_typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
        ]
        for report in reports:
            report["maintained_family_summary"] = {
                "query_document_second_query": {
                    "families": [
                        {
                            "family_id": "query-document-second-query-family-1",
                            "run_labels": ["run-1"],
                            "value_preview": "vec: definition of retrieval and its significance",
                        }
                    ],
                    "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
                },
                "revealed_second_typed_query": {
                    "families": [
                        {
                            "family_id": "revealed-second-typed-query-family-1",
                            "run_labels": ["run-1"],
                            "value_preview": "vec: definition of retrieval and its significance",
                        }
                    ],
                    "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
                },
                "typed_plan_second_non_hyde_query": {
                    "families": [
                        {
                            "family_id": "typed-plan-second-non-hyde-query-family-1",
                            "run_labels": ["run-1"],
                            "value_preview": "vec: definition of retrieval and its significance",
                        }
                    ],
                    "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
                },
            }

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertIn(
            "aligned vec:definition+retrieval+data :: request=vec:definition+retrieval+data; revealed=vec: definition of retrieval in data processing; typed-plan=vec: definition of retrieval in data processing :: query-count: 4 | request-tail: hyde:definition+retrieval+data+speculative | revealed-tail: <none> | typed-plan-tail: hyde:definition+retrieval+data+speculative [split-a, split-b] -> cache-reset query #2: missing [split-a]; aligned vec:definition+importance+retrieval :: revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-b] -> maintained query-#2 families: request=best query-document-second-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; revealed=best revealed-second-typed-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; typed-plan=best typed-plan-second-non-hyde-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance [split-a, split-b]",
            rendered,
        )
        self.assertIn(
            "selector note: at least one internally aligned query-#2 state still keeps later-query state aligned while cache-reset query #2 itself fans out and only best-matches maintained query-#2 families, so even the reset-query-#2 split is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_query_two_later_query_reset_query_two_reset_order_fanout(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                reset_revealed_query_two="vec: definition of retrieval and its importance",
                reset_typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                reset_revealed_query_two="vec: definition of retrieval and its importance",
                reset_typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
        ]

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertIn("query-#2/later-query/cache-reset-query-#2/reset-order fanout:", rendered)
        self.assertIn(
            "aligned vec:definition+retrieval+data :: request=vec:definition+retrieval+data; revealed=vec: definition of retrieval in data processing; typed-plan=vec: definition of retrieval in data processing :: query-count: 4 | request-tail: hyde:definition+retrieval+data+speculative | revealed-tail: <none> | typed-plan-tail: hyde:definition+retrieval+data+speculative :: aligned vec:definition+importance+retrieval :: revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-a, split-b] -> cache-reset order: beta.md, epsilon.md, zeta.md [split-a]; epsilon.md, beta.md, zeta.md [split-b]",
            rendered,
        )
        self.assertIn(
            "selector note: at least one internally aligned query-#2 state still keeps later-query state and cache-reset query #2 aligned while cache-reset order fans out, so even the conditioned reset branch is still non-closing evidence for the upstream selector",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_query_two_later_query_reset_query_two_reset_order_fanout_with_maintained_family_annotations(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                reset_revealed_query_two="vec: definition of retrieval and its importance",
                reset_typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                reset_revealed_query_two="vec: definition of retrieval and its importance",
                reset_typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
        ]
        for report in reports:
            report["maintained_family_summary"] = {
                "query_document_second_query": {
                    "families": [
                        {
                            "family_id": "query-document-second-query-family-1",
                            "run_labels": ["run-1"],
                            "value_preview": "vec: definition of retrieval and its significance",
                        }
                    ],
                    "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
                },
                "revealed_second_typed_query": {
                    "families": [
                        {
                            "family_id": "revealed-second-typed-query-family-1",
                            "run_labels": ["run-1"],
                            "value_preview": "vec: definition of retrieval and its significance",
                        }
                    ],
                    "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
                },
                "typed_plan_second_non_hyde_query": {
                    "families": [
                        {
                            "family_id": "typed-plan-second-non-hyde-query-family-1",
                            "run_labels": ["run-1"],
                            "value_preview": "vec: definition of retrieval and its significance",
                        }
                    ],
                    "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
                },
            }

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertIn(
            "aligned vec:definition+retrieval+data :: request=vec:definition+retrieval+data; revealed=vec: definition of retrieval in data processing; typed-plan=vec: definition of retrieval in data processing :: query-count: 4 | request-tail: hyde:definition+retrieval+data+speculative | revealed-tail: <none> | typed-plan-tail: hyde:definition+retrieval+data+speculative :: aligned vec:definition+importance+retrieval :: revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance [split-a, split-b] -> cache-reset order: beta.md, epsilon.md, zeta.md [split-a]; epsilon.md, beta.md, zeta.md [split-b] -> maintained query-#2 families: request=best query-document-second-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; revealed=best revealed-second-typed-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; typed-plan=best typed-plan-second-non-hyde-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance [split-a, split-b]",
            rendered,
        )
        self.assertIn(
            "selector note: at least one internally aligned query-#2 state still keeps later-query state and cache-reset query #2 aligned while cache-reset order fans out and only best-matches maintained query-#2 families, so even the conditioned reset branch is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_reset_branch_order_coupling(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                reset_revealed_query_two="vec: definition of retrieval and its importance",
                reset_typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-c",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["zeta.md", "epsilon.md", "beta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                reset_revealed_query_two="lex: importance of effective retrieval",
                reset_typed_plan_query_two="lex: importance of effective retrieval",
                default_order_divergence="none",
            ),
        ]

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        branch_coupling = summary["query_two_later_query_reset_branch_coupling"]
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertTrue(
            branch_coupling["shared_query_two_later_query_state_reset_branch_order_coupled_present"]
        )
        self.assertIn("query-#2/later-query/cache-reset-branch coupling:", rendered)
        self.assertIn(
            "aligned vec:definition+retrieval+data :: request=vec:definition+retrieval+data; revealed=vec: definition of retrieval in data processing; typed-plan=vec: definition of retrieval in data processing :: query-count: 4 | request-tail: hyde:definition+retrieval+data+speculative | revealed-tail: <none> | typed-plan-tail: hyde:definition+retrieval+data+speculative [split-a, split-b, split-c] (branch coupling: one-to-one reset-query-#2→reset-order) -> missing => beta.md, epsilon.md, zeta.md [split-a]; aligned vec:definition+importance+retrieval :: revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance => epsilon.md, beta.md, zeta.md [split-b]; aligned lex:importance+retrieval+efficiency :: revealed=lex: importance of effective retrieval; typed-plan=lex: importance of effective retrieval => zeta.md, epsilon.md, beta.md [split-c]",
            rendered,
        )
        self.assertIn(
            "selector note: at least one internally aligned query-#2 state still keeps later-query state aligned while each cache-reset query-#2 branch carries its own reset order, so the active same-path reset residual is now isolated to choosing a cache-reset branch with order coupled downstream",
            rendered,
        )

    def test_render_split_bundle_branch_selector_summary_reports_reset_branch_order_coupling_with_maintained_family_annotations(self) -> None:
        reports = [
            self._report(
                bundle_label="split-a",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["beta.md", "epsilon.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-b",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["epsilon.md", "beta.md", "zeta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                reset_revealed_query_two="vec: definition of retrieval and its importance",
                reset_typed_plan_query_two="vec: definition of retrieval and its importance",
                default_order_divergence="none",
            ),
            self._report(
                bundle_label="split-c",
                default_order=["epsilon.md", "beta.md", "zeta.md"],
                replay_order=["beta.md", "epsilon.md", "zeta.md"],
                reset_order=["zeta.md", "epsilon.md", "beta.md"],
                query_count=4,
                request_tail=["hyde:definition+retrieval+data+speculative"],
                revealed_tail=[],
                typed_plan_tail=["hyde:definition+retrieval+data+speculative"],
                request_query_two="vec:definition+retrieval+data",
                revealed_query_two="vec: definition of retrieval in data processing",
                typed_plan_query_two="vec: definition of retrieval in data processing",
                reset_revealed_query_two="lex: importance of effective retrieval",
                reset_typed_plan_query_two="lex: importance of effective retrieval",
                default_order_divergence="none",
            ),
        ]
        maintained_family_summaries = [
            {
                "query_document_second_query": {
                    "families": [
                        {
                            "family_id": "query-document-second-query-family-1",
                            "run_labels": ["run-1"],
                            "value_preview": "vec: definition of retrieval and its significance",
                        }
                    ],
                    "run_to_family_id": {"run-1": "query-document-second-query-family-1"},
                },
                "revealed_second_typed_query": {
                    "families": [
                        {
                            "family_id": "revealed-second-typed-query-family-1",
                            "run_labels": ["run-1"],
                            "value_preview": "vec: definition of retrieval and its significance",
                        }
                    ],
                    "run_to_family_id": {"run-1": "revealed-second-typed-query-family-1"},
                },
                "typed_plan_second_non_hyde_query": {
                    "families": [
                        {
                            "family_id": "typed-plan-second-non-hyde-query-family-1",
                            "run_labels": ["run-1"],
                            "value_preview": "vec: definition of retrieval and its significance",
                        }
                    ],
                    "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-1"},
                },
            },
            {
                "query_document_second_query": {
                    "families": [
                        {
                            "family_id": "query-document-second-query-family-2",
                            "run_labels": ["run-2"],
                            "value_preview": "lex: importance of retrieval and research",
                        }
                    ],
                    "run_to_family_id": {"run-1": "query-document-second-query-family-2"},
                },
                "revealed_second_typed_query": {
                    "families": [
                        {
                            "family_id": "revealed-second-typed-query-family-2",
                            "run_labels": ["run-2"],
                            "value_preview": "lex: importance of retrieval and research",
                        }
                    ],
                    "run_to_family_id": {"run-1": "revealed-second-typed-query-family-2"},
                },
                "typed_plan_second_non_hyde_query": {
                    "families": [
                        {
                            "family_id": "typed-plan-second-non-hyde-query-family-2",
                            "run_labels": ["run-2"],
                            "value_preview": "lex: importance of retrieval and research",
                        }
                    ],
                    "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-2"},
                },
            },
            {
                "query_document_second_query": {
                    "families": [
                        {
                            "family_id": "query-document-second-query-family-3",
                            "run_labels": ["run-3"],
                            "value_preview": "lex: importance of effective retrieval",
                        }
                    ],
                    "run_to_family_id": {"run-1": "query-document-second-query-family-3"},
                },
                "revealed_second_typed_query": {
                    "families": [
                        {
                            "family_id": "revealed-second-typed-query-family-3",
                            "run_labels": ["run-3"],
                            "value_preview": "lex: importance of effective retrieval",
                        }
                    ],
                    "run_to_family_id": {"run-1": "revealed-second-typed-query-family-3"},
                },
                "typed_plan_second_non_hyde_query": {
                    "families": [
                        {
                            "family_id": "typed-plan-second-non-hyde-query-family-3",
                            "run_labels": ["run-3"],
                            "value_preview": "lex: importance of effective retrieval",
                        }
                    ],
                    "run_to_family_id": {"run-1": "typed-plan-second-non-hyde-query-family-3"},
                },
            },
        ]
        for report, maintained_family_summary in zip(reports, maintained_family_summaries):
            report["maintained_family_summary"] = maintained_family_summary

        summary = MODULE.summarize_split_bundle_branch_selector_reports(reports)
        branch_coupling = summary["query_two_later_query_reset_branch_coupling"]
        reset_branches = branch_coupling["states"][0]["reset_branches"]
        rendered = MODULE.render_split_bundle_branch_selector_summary(summary)

        self.assertEqual(
            reset_branches[0]["maintained_query_two_family_states"][0]["bundle_labels"],
            ["split-a"],
        )
        self.assertEqual(
            reset_branches[1]["maintained_query_two_family_states"][0]["bundle_labels"],
            ["split-b"],
        )
        self.assertEqual(
            reset_branches[2]["maintained_query_two_family_states"][0]["bundle_labels"],
            ["split-c"],
        )
        self.assertIn(
            "aligned vec:definition+retrieval+data :: request=vec:definition+retrieval+data; revealed=vec: definition of retrieval in data processing; typed-plan=vec: definition of retrieval in data processing :: query-count: 4 | request-tail: hyde:definition+retrieval+data+speculative | revealed-tail: <none> | typed-plan-tail: hyde:definition+retrieval+data+speculative [split-a, split-b, split-c] (branch coupling: one-to-one reset-query-#2→reset-order) -> missing => beta.md, epsilon.md, zeta.md [split-a] -> maintained query-#2 families: request=best query-document-second-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; revealed=best revealed-second-typed-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance; typed-plan=best typed-plan-second-non-hyde-query-family-1 [run-1] (#1: ...) :: vec: definition of retrieval and its significance [split-a]; aligned vec:definition+importance+retrieval :: revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance => epsilon.md, beta.md, zeta.md [split-b] -> maintained query-#2 families: request=best query-document-second-query-family-2 [run-2] (#1: ...) :: lex: importance of retrieval and research; revealed=best revealed-second-typed-query-family-2 [run-2] (#1: ...) :: lex: importance of retrieval and research; typed-plan=best typed-plan-second-non-hyde-query-family-2 [run-2] (#1: ...) :: lex: importance of retrieval and research [split-b]; aligned lex:importance+retrieval+efficiency :: revealed=lex: importance of effective retrieval; typed-plan=lex: importance of effective retrieval => zeta.md, epsilon.md, beta.md [split-c] -> maintained query-#2 families: request=best query-document-second-query-family-3 [run-3] (#1: ...) :: lex: importance of effective retrieval; revealed=best revealed-second-typed-query-family-3 [run-3] (#1: ...) :: lex: importance of effective retrieval; typed-plan=best typed-plan-second-non-hyde-query-family-3 [run-3] (#1: ...) :: lex: importance of effective retrieval [split-c]",
            rendered,
        )
        self.assertNotIn(
            "aligned vec:definition+retrieval+data :: request=vec:definition+retrieval+data; revealed=vec: definition of retrieval in data processing; typed-plan=vec: definition of retrieval in data processing :: query-count: 4 | request-tail: hyde:definition+retrieval+data+speculative | revealed-tail: <none> | typed-plan-tail: hyde:definition+retrieval+data+speculative [split-a, split-b, split-c] (branch coupling: one-to-one reset-query-#2→reset-order) -> missing => beta.md, epsilon.md, zeta.md [split-a]; aligned vec:definition+importance+retrieval :: revealed=vec: definition of retrieval and its importance; typed-plan=vec: definition of retrieval and its importance => epsilon.md, beta.md, zeta.md [split-b]; aligned lex:importance+retrieval+efficiency :: revealed=lex: importance of effective retrieval; typed-plan=lex: importance of effective retrieval => zeta.md, epsilon.md, beta.md [split-c] -> maintained query-#2 families:",
            rendered,
        )
        self.assertIn(
            "selector note: at least one internally aligned query-#2 state still keeps later-query state aligned while each cache-reset query-#2 branch carries its own reset order and only best-matches maintained query-#2 families, so even the isolated reset-branch selector is also non-closing evidence for the maintained default query-#2 seam",
            rendered,
        )


if __name__ == "__main__":
    unittest.main()
