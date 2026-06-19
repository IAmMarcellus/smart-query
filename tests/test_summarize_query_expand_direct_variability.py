from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import pathlib
import tempfile
import unittest
from unittest import mock


MODULE_PATH = (
    pathlib.Path(__file__).resolve().parents[1]
    / "scripts"
    / "summarize_query_expand_direct_variability.py"
)
SPEC = importlib.util.spec_from_file_location(
    "summarize_query_expand_direct_variability", MODULE_PATH
)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


class SummarizeQueryExpandDirectVariabilityTests(unittest.TestCase):
    def write_summary(
        self,
        root: pathlib.Path,
        bundle_label: str,
        *,
        label: str,
        qmd_order: list[str],
        smart_query_order: list[str],
        qmd_replay_order: list[str] | None = None,
        smart_query_replay_order: list[str] | None = None,
        smart_query_replay_lex_only_order: list[str] | None = None,
        smart_query_replay_vec_only_order: list[str] | None = None,
        qmd_after_reset_order: list[str] | None = None,
        smart_query_after_reset_order: list[str] | None = None,
        qmd_prelude: list[str] | None = None,
        smart_query_prelude: list[str] | None = None,
    ) -> pathlib.Path:
        bundle_dir = root / bundle_label
        bundle_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "label": label,
            "qmd_order": [f"qmd://fixture/{name}" for name in qmd_order],
            "smart_query_order": [f"qmd://fixture/{name}" for name in smart_query_order],
            "qmd_replay_order": [f"qmd://fixture/{name}" for name in (qmd_replay_order or qmd_order)],
            "smart_query_replay_order": [
                f"qmd://fixture/{name}" for name in (smart_query_replay_order or smart_query_order)
            ],
            "smart_query_replay_lex_only_order": [
                f"qmd://fixture/{name}"
                for name in (smart_query_replay_lex_only_order or smart_query_replay_order or smart_query_order)
            ],
            "smart_query_replay_vec_only_order": [
                f"qmd://fixture/{name}"
                for name in (smart_query_replay_vec_only_order or smart_query_replay_order or smart_query_order)
            ],
            "qmd_after_llm_cache_reset_order": [
                f"qmd://fixture/{name}" for name in (qmd_after_reset_order or qmd_order)
            ],
            "smart_query_after_llm_cache_reset_order": [
                f"qmd://fixture/{name}"
                for name in (
                    smart_query_after_reset_order
                    or smart_query_replay_order
                    or smart_query_order
                )
            ],
            "qmd_expansion_prelude": qmd_prelude or ["expand: retrieval"],
            "smart_query_expansion_prelude": smart_query_prelude or [],
        }
        summary_path = bundle_dir / "summary.json"
        summary_path.write_text(json.dumps(payload), encoding="utf-8")
        return summary_path

    def test_summarize_reports_flags_qmd_only_variability_that_flips_match_status(self) -> None:
        reports = [
            {
                "bundle_label": "run-a",
                "label": "broader standalone expand candidate-limit",
                "qmd_order": ["epsilon.md", "alpha.md"],
                "smart_query_order": ["epsilon.md", "beta.md"],
                "qmd_replay_order": ["epsilon.md", "zeta.md"],
                "smart_query_replay_order": ["beta.md", "epsilon.md"],
                "smart_query_replay_lex_only_order": ["epsilon.md", "alpha.md"],
                "smart_query_replay_vec_only_order": ["epsilon.md", "beta.md"],
                "qmd_after_llm_cache_reset_order": ["zeta.md", "epsilon.md"],
                "smart_query_after_llm_cache_reset_order": ["epsilon.md", "beta.md"],
                "qmd_expansion_prelude": ["expand: retrieval", "lex: definition of retrieval in data"],
                "smart_query_expansion_prelude": ["lex: definition of retrieval in data"],
                "default_exact_match": False,
            },
            {
                "bundle_label": "run-b",
                "label": "broader standalone expand candidate-limit",
                "qmd_order": ["epsilon.md", "beta.md"],
                "smart_query_order": ["epsilon.md", "beta.md"],
                "qmd_replay_order": ["epsilon.md", "beta.md"],
                "smart_query_replay_order": ["zeta.md", "beta.md"],
                "smart_query_replay_lex_only_order": ["zeta.md", "beta.md"],
                "smart_query_replay_vec_only_order": ["epsilon.md", "beta.md"],
                "qmd_after_llm_cache_reset_order": ["epsilon.md", "beta.md"],
                "smart_query_after_llm_cache_reset_order": ["epsilon.md", "beta.md"],
                "qmd_expansion_prelude": ["expand: retrieval", "lex: definition of retrieval"],
                "smart_query_expansion_prelude": ["lex: definition of retrieval"],
                "default_exact_match": True,
            },
        ]

        summary = MODULE.summarize_reports(reports)

        self.assertEqual(
            summary["status"],
            "qmd_order_changes_flip_direct_parity_against_stable_smart_query_order",
        )
        self.assertEqual(summary["qmd_default_order_relation"], "changed")
        self.assertEqual(summary["smart_query_default_order_relation"], "stable")
        self.assertEqual(summary["exact_match_count"], 1)
        self.assertEqual(summary["smart_query_default_order_variants"], [["epsilon.md", "beta.md"]])
        self.assertEqual(
            summary["qmd_default_order_variants"],
            [["epsilon.md", "alpha.md"], ["epsilon.md", "beta.md"]],
        )
        self.assertEqual(
            summary["smart_query_replay_lex_only_order_variants"],
            [["epsilon.md", "alpha.md"], ["zeta.md", "beta.md"]],
        )
        self.assertEqual(
            summary["qmd_expansion_prelude_variants"],
            [
                ["expand: retrieval", "lex: definition of retrieval in data"],
                ["expand: retrieval", "lex: definition of retrieval"],
            ],
        )
        self.assertEqual(
            summary["smart_query_expansion_prelude_variants"],
            [
                ["lex: definition of retrieval in data"],
                ["lex: definition of retrieval"],
            ],
        )
        self.assertEqual(
            summary["smart_query_replay_vec_only_matches_qmd_default_count"],
            1,
        )
        self.assertEqual(
            summary["qmd_default_order_variant_frequencies"],
            [
                {
                    "order": ["epsilon.md", "alpha.md"],
                    "count": 1,
                    "bundle_labels": ["run-a"],
                    "default_exact_match_count": 0,
                },
                {
                    "order": ["epsilon.md", "beta.md"],
                    "count": 1,
                    "bundle_labels": ["run-b"],
                    "default_exact_match_count": 1,
                },
            ],
        )
        self.assertEqual(
            summary["qmd_vs_stable_smart_query_default_relation"],
            {
                "stable_reference_order": ["epsilon.md", "beta.md"],
                "stable_reference_document_pool": ["epsilon.md", "beta.md"],
                "qmd_variants_within_stable_reference_pool": False,
                "qmd_variants_same_length_as_stable_reference": True,
                "qmd_documents_outside_stable_reference_pool": ["alpha.md"],
                "qmd_variant_pool_relations": [
                    {
                        "order": ["epsilon.md", "alpha.md"],
                        "within_stable_reference_pool": False,
                        "documents_outside_stable_reference_pool": ["alpha.md"],
                    },
                    {
                        "order": ["epsilon.md", "beta.md"],
                        "within_stable_reference_pool": True,
                        "documents_outside_stable_reference_pool": [],
                    },
                ],
                "diagnosis": "qmd_variants_escape_stable_smart_query_default_pool",
            },
        )
        self.assertEqual(
            summary["runtime_retarget_posture"],
            "qmd_default_instability_keep_runtime_fixed",
        )
        self.assertEqual(summary["report_ordering_strategy"], "input_order")
        self.assertFalse(summary["runtime_retarget_justified"])
        self.assertFalse(summary["safe_to_call_slice_stable"])
        self.assertIn("only rerun if a genuinely new qmd branch shape appears", summary["recommended_next_step"])
        self.assertEqual(
            summary["latest_run_effect"],
            {
                "bundle_label": "run-b",
                "default_exact_match": True,
                "qmd_order": ["epsilon.md", "beta.md"],
                "smart_query_order": ["epsilon.md", "beta.md"],
                "qmd_replay_order": ["epsilon.md", "beta.md"],
                "smart_query_replay_order": ["zeta.md", "beta.md"],
                "smart_query_replay_lex_only_order": ["zeta.md", "beta.md"],
                "smart_query_replay_vec_only_order": ["epsilon.md", "beta.md"],
                "qmd_after_llm_cache_reset_order": ["epsilon.md", "beta.md"],
                "smart_query_after_llm_cache_reset_order": ["epsilon.md", "beta.md"],
                "qmd_expansion_prelude": ["expand: retrieval", "lex: definition of retrieval"],
                "smart_query_expansion_prelude": ["lex: definition of retrieval"],
                "qmd_default_variant_seen_before_latest_run": False,
                "smart_query_default_variant_seen_before_latest_run": True,
                "default_pair_seen_before_latest_run": False,
                "qmd_replay_variant_seen_before_latest_run": False,
                "qmd_after_llm_cache_reset_variant_seen_before_latest_run": False,
                "smart_query_after_llm_cache_reset_variant_seen_before_latest_run": True,
                "smart_query_replay_variant_seen_before_latest_run": False,
                "smart_query_replay_lex_only_variant_seen_before_latest_run": False,
                "smart_query_replay_vec_only_variant_seen_before_latest_run": True,
                "qmd_replay_matches_qmd_default": True,
                "qmd_after_llm_cache_reset_matches_qmd_default": True,
                "smart_query_after_llm_cache_reset_matches_qmd_default": True,
                "smart_query_replay_matches_qmd_default": False,
                "smart_query_replay_lex_only_matches_qmd_default": False,
                "smart_query_replay_vec_only_matches_qmd_default": True,
                "qmd_replay_match_increases_qmd_default_count": True,
                "qmd_after_llm_cache_reset_match_increases_qmd_default_count": True,
                "smart_query_after_llm_cache_reset_match_increases_qmd_default_count": True,
                "smart_query_replay_match_increases_qmd_default_count": False,
                "smart_query_replay_lex_only_match_increases_qmd_default_count": False,
                "smart_query_replay_vec_only_match_increases_qmd_default_count": True,
                "classification": "new_qmd_default_variant_against_existing_smart_query_default",
                "discussion_value": "widens_qmd_branch_family",
            },
        )
        self.assertEqual(summary["latest_run_bundle_label"], "run-b")
        self.assertTrue(summary["latest_run_default_exact_match"])
        self.assertEqual(summary["latest_run_qmd_order"], ["epsilon.md", "beta.md"])
        self.assertEqual(summary["latest_run_smart_query_order"], ["epsilon.md", "beta.md"])
        self.assertEqual(summary["latest_run_qmd_replay_order"], ["epsilon.md", "beta.md"])
        self.assertEqual(summary["latest_run_smart_query_replay_order"], ["zeta.md", "beta.md"])
        self.assertEqual(
            summary["latest_run_smart_query_expansion_prelude"],
            ["lex: definition of retrieval"],
        )
        self.assertTrue(summary["latest_run_qmd_replay_matches_qmd_default"])
        self.assertTrue(summary["latest_run_qmd_replay_match_increases_qmd_default_count"])
        self.assertTrue(summary["latest_run_qmd_after_llm_cache_reset_matches_qmd_default"])
        self.assertTrue(
            summary["latest_run_qmd_after_llm_cache_reset_match_increases_qmd_default_count"]
        )
        self.assertTrue(summary["latest_run_smart_query_after_llm_cache_reset_matches_qmd_default"])
        self.assertTrue(
            summary[
                "latest_run_smart_query_after_llm_cache_reset_match_increases_qmd_default_count"
            ]
        )
        self.assertFalse(summary["latest_run_smart_query_replay_matches_qmd_default"])
        self.assertFalse(
            summary["latest_run_smart_query_replay_match_increases_qmd_default_count"]
        )
        self.assertFalse(summary["latest_run_smart_query_replay_lex_only_matches_qmd_default"])
        self.assertFalse(
            summary["latest_run_smart_query_replay_lex_only_match_increases_qmd_default_count"]
        )
        self.assertTrue(summary["latest_run_smart_query_replay_vec_only_matches_qmd_default"])
        self.assertTrue(
            summary["latest_run_smart_query_replay_vec_only_match_increases_qmd_default_count"]
        )
        self.assertFalse(summary["latest_run_qmd_default_variant_seen_before_latest_run"])
        self.assertTrue(summary["latest_run_smart_query_default_variant_seen_before_latest_run"])
        self.assertFalse(summary["latest_run_default_pair_seen_before_latest_run"])
        self.assertFalse(summary["latest_run_qmd_replay_variant_seen_before_latest_run"])
        self.assertFalse(
            summary["latest_run_qmd_after_llm_cache_reset_variant_seen_before_latest_run"]
        )
        self.assertTrue(
            summary[
                "latest_run_smart_query_after_llm_cache_reset_variant_seen_before_latest_run"
            ]
        )
        self.assertFalse(summary["latest_run_smart_query_replay_variant_seen_before_latest_run"])
        self.assertFalse(
            summary["latest_run_smart_query_replay_lex_only_variant_seen_before_latest_run"]
        )
        self.assertTrue(
            summary["latest_run_smart_query_replay_vec_only_variant_seen_before_latest_run"]
        )
        self.assertEqual(
            summary["latest_run_classification"],
            "new_qmd_default_variant_against_existing_smart_query_default",
        )
        self.assertEqual(summary["latest_run_discussion_value"], "widens_qmd_branch_family")
        self.assertIn("latest_run_discussion_value=widens_qmd_branch_family", summary["summary"])
        self.assertIn("latest_run_smart_query_replay_match_increase=False", summary["summary"])

    def test_render_human_summary_includes_qmd_expansion_prelude_and_latest_run_witnesses(self) -> None:
        summary = MODULE.summarize_reports(
            [
                {
                    "bundle_label": "run-a",
                    "label": "broader standalone expand candidate-limit",
                    "qmd_order": ["epsilon.md", "alpha.md"],
                    "smart_query_order": ["epsilon.md", "beta.md"],
                    "qmd_replay_order": ["epsilon.md", "zeta.md"],
                    "smart_query_replay_order": ["beta.md", "epsilon.md"],
                    "smart_query_replay_lex_only_order": ["epsilon.md", "alpha.md"],
                    "smart_query_replay_vec_only_order": ["epsilon.md", "beta.md"],
                    "qmd_after_llm_cache_reset_order": ["zeta.md", "epsilon.md"],
                    "smart_query_after_llm_cache_reset_order": ["epsilon.md", "beta.md"],
                    "qmd_expansion_prelude": [
                        "expand: retrieval",
                        "lex: definition of retrieval in data",
                    ],
                    "smart_query_expansion_prelude": ["lex: definition of retrieval in data"],
                    "default_exact_match": False,
                },
                {
                    "bundle_label": "run-b",
                    "label": "broader standalone expand candidate-limit",
                    "qmd_order": ["epsilon.md", "beta.md"],
                    "smart_query_order": ["epsilon.md", "beta.md"],
                    "qmd_replay_order": ["epsilon.md", "beta.md"],
                    "smart_query_replay_order": ["zeta.md", "beta.md"],
                    "smart_query_replay_lex_only_order": ["zeta.md", "beta.md"],
                    "smart_query_replay_vec_only_order": ["epsilon.md", "beta.md"],
                    "qmd_after_llm_cache_reset_order": ["epsilon.md", "beta.md"],
                    "smart_query_after_llm_cache_reset_order": ["epsilon.md", "beta.md"],
                    "qmd_expansion_prelude": ["expand: retrieval", "lex: definition of retrieval"],
                    "smart_query_expansion_prelude": ["lex: definition of retrieval"],
                    "default_exact_match": True,
                },
            ]
        )

        rendered = MODULE.render_human_summary(summary)

        self.assertIn(
            'qmd default order variants: [["epsilon.md", "alpha.md"], ["epsilon.md", "beta.md"]]',
            rendered,
        )
        self.assertIn(
            'smart-query default order variants: [["epsilon.md", "beta.md"]]',
            rendered,
        )
        self.assertIn(
            'qmd default variant frequencies: [{"order": ["epsilon.md", "alpha.md"], "count": 1, "bundle_labels": ["run-a"], "default_exact_match_count": 0}, {"order": ["epsilon.md", "beta.md"], "count": 1, "bundle_labels": ["run-b"], "default_exact_match_count": 1}]',
            rendered,
        )
        self.assertIn(
            'smart-query default variant frequencies: [{"order": ["epsilon.md", "beta.md"], "count": 2, "bundle_labels": ["run-a", "run-b"], "default_exact_match_count": 1}]',
            rendered,
        )
        self.assertIn('qmd default document pool: epsilon.md,alpha.md,beta.md', rendered)
        self.assertIn('smart-query default document pool: epsilon.md,beta.md', rendered)
        self.assertIn('shared default document pool: epsilon.md,beta.md', rendered)
        self.assertIn(
            'qmd expansion prelude variants: [["expand: retrieval", "lex: definition of retrieval in data"], ["expand: retrieval", "lex: definition of retrieval"]]',
            rendered,
        )
        self.assertIn(
            'smart-query expansion prelude variants: [["lex: definition of retrieval in data"], ["lex: definition of retrieval"]]',
            rendered,
        )
        self.assertIn(
            'latest run qmd expansion prelude: ["expand: retrieval", "lex: definition of retrieval"]',
            rendered,
        )
        self.assertIn(
            'latest run smart-query expansion prelude: ["lex: definition of retrieval"]',
            rendered,
        )
        self.assertIn('latest run smart-query replay lex-only order: zeta.md,beta.md', rendered)
        self.assertIn('latest run smart-query replay vec-only order: epsilon.md,beta.md', rendered)
        self.assertIn('latest run qmd after-reset order: epsilon.md,beta.md', rendered)
        self.assertIn('latest run smart-query after-reset order: epsilon.md,beta.md', rendered)
        self.assertIn(
            'latest run default variants seen before: qmd_default=False, smart_query_default=True, default_pair=False',
            rendered,
        )
        self.assertIn(
            'latest run match-vs-qmd-default witnesses: qmd_replay=True / increases count=True, qmd_after_reset=True / increases count=True, smart_query_after_reset=True / increases count=True, smart_query_replay=False / increases count=False, smart_query_replay_lex_only=False / increases count=False, smart_query_replay_vec_only=True / increases count=True',
            rendered,
        )
        self.assertIn(
            'latest run replay/order variants seen before: qmd_replay=False, qmd_after_reset=False, smart_query_after_reset=True, smart_query_replay=False, smart_query_replay_lex_only=False, smart_query_replay_vec_only=True',
            rendered,
        )
        self.assertIn(
            'stable smart-query default reference order: epsilon.md,beta.md',
            rendered,
        )
        self.assertIn(
            'stable smart-query default reference pool: epsilon.md,beta.md',
            rendered,
        )
        self.assertIn(
            'qmd variants within stable smart-query default pool: False',
            rendered,
        )
        self.assertIn(
            'qmd variants same length as stable smart-query default: True',
            rendered,
        )
        self.assertIn(
            'qmd variant pool relations: [{"order": ["epsilon.md", "alpha.md"], "within_stable_reference_pool": false, "documents_outside_stable_reference_pool": ["alpha.md"]}, {"order": ["epsilon.md", "beta.md"], "within_stable_reference_pool": true, "documents_outside_stable_reference_pool": []}]',
            rendered,
        )

    def test_main_accepts_bundle_directories_and_writes_json(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            run_a = self.write_summary(
                root,
                "run-a",
                label="broader standalone expand no-rerank",
                qmd_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_prelude=["expand: retrieval", "lex: definition of retrieval"],
            )
            run_b = self.write_summary(
                root,
                "run-b",
                label="broader standalone expand no-rerank",
                qmd_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_replay_order=["zeta.md", "epsilon.md", "beta.md"],
                smart_query_replay_lex_only_order=["zeta.md", "beta.md", "epsilon.md"],
                smart_query_replay_vec_only_order=["zeta.md", "epsilon.md", "beta.md"],
                qmd_after_reset_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_prelude=["expand: retrieval", "lex: importance of retrieval"],
            )
            output_path = root / "summary-output.json"
            stdout = io.StringIO()

            with mock.patch(
                "sys.argv",
                [
                    str(MODULE_PATH),
                    str(run_a.parent),
                    str(run_b.parent),
                    "--json",
                    "--write-json",
                    str(output_path),
                ],
            ):
                with contextlib.redirect_stdout(stdout):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            rendered = json.loads(stdout.getvalue())
            self.assertEqual(
                rendered["status"],
                "qmd_order_changes_flip_direct_parity_against_stable_smart_query_order",
            )
            self.assertEqual(
                rendered["qmd_vs_stable_smart_query_default_relation"]["diagnosis"],
                "qmd_variants_rotate_within_stable_smart_query_default_pool",
            )
            self.assertEqual(
                rendered["runtime_retarget_posture"],
                "qmd_default_instability_keep_runtime_fixed",
            )
            self.assertFalse(rendered["runtime_retarget_justified"])
            self.assertIn(
                "stable smart-query-side mismatch family starts repeating",
                rendered["recommended_next_step"],
            )
            self.assertEqual(
                rendered["latest_run_effect"]["discussion_value"],
                "widens_qmd_branch_family",
            )
            self.assertEqual(rendered["latest_run_bundle_label"], "run-b")
            self.assertFalse(rendered["latest_run_default_exact_match"])
            self.assertTrue(rendered["latest_run_smart_query_replay_matches_qmd_default"])
            self.assertTrue(
                rendered["latest_run_smart_query_replay_match_increases_qmd_default_count"]
            )
            self.assertFalse(rendered["latest_run_smart_query_replay_lex_only_matches_qmd_default"])
            self.assertFalse(
                rendered[
                    "latest_run_smart_query_replay_lex_only_match_increases_qmd_default_count"
                ]
            )
            self.assertTrue(rendered["latest_run_smart_query_replay_vec_only_matches_qmd_default"])
            self.assertTrue(
                rendered[
                    "latest_run_smart_query_replay_vec_only_match_increases_qmd_default_count"
                ]
            )
            self.assertTrue(output_path.exists())
            written = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(written["status"], rendered["status"])
            self.assertEqual(
                written["smart_query_replay_matches_qmd_default_count"],
                2,
            )
            self.assertEqual(
                written["smart_query_replay_vec_only_order_variants"],
                [["epsilon.md", "beta.md", "zeta.md"], ["zeta.md", "epsilon.md", "beta.md"]],
            )
            self.assertEqual(
                [report["bundle_label"] for report in written["reports"]],
                ["run-a", "run-b"],
            )

    def test_main_accepts_saved_direct_variability_summary_json(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            run_a = self.write_summary(
                root,
                "run-a",
                label="broader standalone expand no-rerank",
                qmd_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_prelude=["expand: retrieval", "lex: definition of retrieval"],
            )
            run_b = self.write_summary(
                root,
                "run-b",
                label="broader standalone expand no-rerank",
                qmd_order=["epsilon.md", "alpha.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_prelude=["expand: retrieval", "lex: importance of retrieval"],
            )
            saved_summary_path = root / "saved-direct-variability-summary.json"
            saved_summary_path.write_text(
                json.dumps(
                    {
                        "status": "placeholder",
                        "reports": [
                            {"summary_json": str(run_b)},
                            {"summary_json": str(run_a)},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            stdout = io.StringIO()

            with mock.patch(
                "sys.argv",
                [
                    str(MODULE_PATH),
                    str(saved_summary_path),
                    "--json",
                ],
            ):
                with contextlib.redirect_stdout(stdout):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            rendered = json.loads(stdout.getvalue())
            self.assertEqual(rendered["report_ordering_strategy"], "input_order")
            self.assertEqual(
                [report["bundle_label"] for report in rendered["reports"]],
                ["run-b", "run-a"],
            )
            self.assertEqual(
                rendered["report_source_kinds"],
                ["saved_direct_variability_summary_report"],
            )
            self.assertEqual(
                rendered["report_source_kind_counts"],
                [
                    {
                        "report_source_kind": "saved_direct_variability_summary_report",
                        "count": 2,
                    }
                ],
            )
            self.assertEqual(rendered["saved_summary_input_count"], 1)
            self.assertEqual(
                rendered["saved_summary_inputs"],
                [str(saved_summary_path)],
            )
            self.assertEqual(
                rendered["status"],
                "qmd_order_changes_flip_direct_parity_against_stable_smart_query_order",
            )
            self.assertEqual(rendered["latest_run_bundle_label"], "run-a")
            self.assertEqual(
                rendered["latest_run_report_source_kind"],
                "saved_direct_variability_summary_report",
            )
            self.assertEqual(
                rendered["latest_run_source_summary_input"],
                str(saved_summary_path),
            )
            self.assertTrue(rendered["latest_run_default_exact_match"])

    def test_main_backfills_missing_optional_sequences_from_saved_summary_report_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            run_a = self.write_summary(
                root,
                "run-a",
                label="broader standalone expand no-rerank",
                qmd_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_prelude=["expand: retrieval", "lex: definition of retrieval"],
            )
            saved_summary_path = root / "saved-direct-variability-summary.json"
            saved_summary_path.write_text(
                json.dumps(
                    {
                        "status": "placeholder",
                        "reports": [
                            {
                                "summary_json": str(run_a),
                                "bundle_label": "run-a",
                                "label": "broader standalone expand no-rerank",
                                "qmd_order": ["epsilon.md", "beta.md", "zeta.md"],
                                "smart_query_order": ["epsilon.md", "beta.md", "zeta.md"],
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            stdout = io.StringIO()

            with mock.patch(
                "sys.argv",
                [
                    str(MODULE_PATH),
                    str(saved_summary_path),
                    "--json",
                ],
            ):
                with contextlib.redirect_stdout(stdout):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            rendered = json.loads(stdout.getvalue())
            self.assertEqual(rendered["input_report_count"], 1)
            self.assertEqual(rendered["duplicate_report_count"], 0)
            self.assertEqual(rendered["run_count"], 1)
            self.assertEqual(
                rendered["qmd_expansion_prelude_variants"],
                [["expand: retrieval", "lex: definition of retrieval"]],
            )
            self.assertEqual(rendered["smart_query_expansion_prelude_variants"], [[]])
            self.assertEqual(
                rendered["latest_run_qmd_expansion_prelude"],
                ["expand: retrieval", "lex: definition of retrieval"],
            )
            self.assertEqual(rendered["latest_run_smart_query_expansion_prelude"], [])

    def test_main_backfills_missing_candidate_limit_lex_and_vec_replay_sequences_from_saved_summary_report_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            run_a = self.write_summary(
                root,
                "run-a",
                label="broader standalone expand candidate-limit",
                qmd_order=["epsilon.md", "beta.md"],
                smart_query_order=["epsilon.md", "beta.md"],
                smart_query_replay_order=["beta.md", "epsilon.md"],
                smart_query_replay_lex_only_order=["beta.md", "zeta.md"],
                smart_query_replay_vec_only_order=["epsilon.md", "delta.md"],
                qmd_prelude=["expand: retrieval", "lex: definition of retrieval"],
                smart_query_prelude=["lex: definition of retrieval"],
            )
            saved_summary_path = root / "saved-direct-variability-summary.json"
            saved_summary_path.write_text(
                json.dumps(
                    {
                        "status": "placeholder",
                        "reports": [
                            {
                                "summary_json": str(run_a),
                                "bundle_label": "run-a",
                                "label": "broader standalone expand candidate-limit",
                                "qmd_order": ["epsilon.md", "beta.md"],
                                "smart_query_order": ["epsilon.md", "beta.md"],
                                "smart_query_replay_order": ["beta.md", "epsilon.md"],
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            stdout = io.StringIO()

            with mock.patch(
                "sys.argv",
                [
                    str(MODULE_PATH),
                    str(saved_summary_path),
                    "--json",
                ],
            ):
                with contextlib.redirect_stdout(stdout):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            rendered = json.loads(stdout.getvalue())
            self.assertEqual(
                rendered["smart_query_replay_lex_only_order_variants"],
                [["beta.md", "zeta.md"]],
            )
            self.assertEqual(
                rendered["smart_query_replay_vec_only_order_variants"],
                [["epsilon.md", "delta.md"]],
            )
            self.assertEqual(
                rendered["latest_run_smart_query_replay_lex_only_order"],
                ["beta.md", "zeta.md"],
            )
            self.assertEqual(
                rendered["latest_run_smart_query_replay_vec_only_order"],
                ["epsilon.md", "delta.md"],
            )

    def test_main_backfills_null_optional_sequences_from_saved_summary_report_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            run_a = self.write_summary(
                root,
                "run-a",
                label="broader standalone expand no-rerank",
                qmd_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_prelude=["expand: retrieval", "lex: definition of retrieval"],
            )
            saved_summary_path = root / "saved-direct-variability-summary.json"
            saved_summary_path.write_text(
                json.dumps(
                    {
                        "status": "placeholder",
                        "reports": [
                            {
                                "summary_json": str(run_a),
                                "bundle_label": "run-a",
                                "label": "broader standalone expand no-rerank",
                                "qmd_order": ["epsilon.md", "beta.md", "zeta.md"],
                                "smart_query_order": ["epsilon.md", "beta.md", "zeta.md"],
                                "qmd_expansion_prelude": None,
                                "smart_query_expansion_prelude": None,
                                "qmd_replay_order": None,
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            stdout = io.StringIO()

            with mock.patch(
                "sys.argv",
                [
                    str(MODULE_PATH),
                    str(saved_summary_path),
                    "--json",
                ],
            ):
                with contextlib.redirect_stdout(stdout):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            rendered = json.loads(stdout.getvalue())
            self.assertEqual(
                rendered["qmd_expansion_prelude_variants"],
                [["expand: retrieval", "lex: definition of retrieval"]],
            )
            self.assertEqual(rendered["smart_query_expansion_prelude_variants"], [[]])
            self.assertEqual(
                rendered["latest_run_qmd_replay_order"],
                ["epsilon.md", "beta.md", "zeta.md"],
            )

    def test_main_backfills_missing_primary_order_from_saved_summary_report_path(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            run_a = self.write_summary(
                root,
                "run-a",
                label="broader standalone expand no-rerank",
                qmd_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_prelude=["expand: retrieval", "lex: definition of retrieval"],
            )
            saved_summary_path = root / "saved-direct-variability-summary.json"
            saved_summary_path.write_text(
                json.dumps(
                    {
                        "status": "placeholder",
                        "reports": [
                            {
                                "summary_json": str(run_a),
                                "bundle_label": "run-a",
                                "label": "broader standalone expand no-rerank",
                                "qmd_order": ["epsilon.md", "beta.md", "zeta.md"],
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            stdout = io.StringIO()

            with mock.patch(
                "sys.argv",
                [
                    str(MODULE_PATH),
                    str(saved_summary_path),
                    "--json",
                ],
            ):
                with contextlib.redirect_stdout(stdout):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            rendered = json.loads(stdout.getvalue())
            self.assertEqual(rendered["latest_run_qmd_order"], ["epsilon.md", "beta.md", "zeta.md"])
            self.assertEqual(
                rendered["latest_run_smart_query_order"],
                ["epsilon.md", "beta.md", "zeta.md"],
            )
            self.assertTrue(rendered["latest_run_default_exact_match"])
            self.assertEqual(
                rendered["latest_run_qmd_expansion_prelude"],
                ["expand: retrieval", "lex: definition of retrieval"],
            )

    def test_main_reuses_embedded_saved_direct_variability_reports_without_summary_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            run_a = self.write_summary(
                root,
                "run-a",
                label="broader standalone expand no-rerank",
                qmd_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_prelude=["expand: retrieval", "lex: definition of retrieval"],
            )
            run_b = self.write_summary(
                root,
                "run-b",
                label="broader standalone expand no-rerank",
                qmd_order=["epsilon.md", "alpha.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_prelude=["expand: retrieval", "lex: importance of retrieval"],
            )
            report_b = MODULE.summarize_report(run_b)
            report_a = MODULE.summarize_report(run_a)
            report_b.pop("summary_json", None)
            report_a.pop("summary_json", None)
            saved_summary_path = root / "saved-direct-variability-summary.json"
            saved_summary_path.write_text(
                json.dumps(
                    {
                        "status": "placeholder",
                        "reports": [report_b, report_a],
                    }
                ),
                encoding="utf-8",
            )
            stdout = io.StringIO()

            with mock.patch(
                "sys.argv",
                [
                    str(MODULE_PATH),
                    str(saved_summary_path),
                    "--json",
                ],
            ):
                with contextlib.redirect_stdout(stdout):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            rendered = json.loads(stdout.getvalue())
            self.assertEqual(rendered["report_ordering_strategy"], "input_order")
            self.assertEqual(
                [report["bundle_label"] for report in rendered["reports"]],
                ["run-b", "run-a"],
            )
            self.assertEqual(rendered["latest_run_bundle_label"], "run-a")
            self.assertTrue(rendered["latest_run_default_exact_match"])

    def test_collect_reports_from_inputs_resolves_relative_saved_summary_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            bundle_root = root / "bundles"
            saved_root = root / "saved"
            run_a = self.write_summary(
                bundle_root,
                "run-a",
                label="broader standalone expand no-rerank",
                qmd_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_prelude=["expand: retrieval", "lex: definition of retrieval"],
            )
            run_b = self.write_summary(
                bundle_root,
                "run-b",
                label="broader standalone expand no-rerank",
                qmd_order=["epsilon.md", "alpha.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_prelude=["expand: retrieval", "lex: importance of retrieval"],
            )
            saved_root.mkdir(parents=True, exist_ok=True)
            saved_summary_path = saved_root / "saved-direct-variability-summary.json"
            saved_summary_path.write_text(
                json.dumps(
                    {
                        "status": "placeholder",
                        "reports": [
                            {"summary_json": str(pathlib.Path("..") / run_b.relative_to(root))},
                            {"summary_json": str(pathlib.Path("..") / run_a.relative_to(root))},
                        ],
                    }
                ),
                encoding="utf-8",
            )

            reports = MODULE.collect_reports_from_inputs([str(saved_summary_path)])

            self.assertEqual([report["bundle_label"] for report in reports], ["run-b", "run-a"])
            self.assertEqual(reports[0]["summary_json"], str(run_b.resolve(strict=False)))
            self.assertEqual(reports[1]["summary_json"], str(run_a.resolve(strict=False)))

    def test_main_saved_direct_variability_summary_json_reorders_numeric_bundle_labels(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            run_newer = self.write_summary(
                root,
                "1781763447022688990-1261739",
                label="broader standalone expand no-rerank",
                qmd_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_replay_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_replay_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_replay_lex_only_order=["zeta.md", "beta.md", "epsilon.md"],
                smart_query_replay_vec_only_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_after_reset_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_prelude=["expand: retrieval", "lex: definition of retrieval"],
            )
            run_older = self.write_summary(
                root,
                "1781763136585479729-1257362",
                label="broader standalone expand no-rerank",
                qmd_order=["epsilon.md", "alpha.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_replay_order=["epsilon.md", "alpha.md", "zeta.md"],
                smart_query_replay_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_replay_lex_only_order=["epsilon.md", "alpha.md", "zeta.md"],
                smart_query_replay_vec_only_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_after_reset_order=["epsilon.md", "alpha.md", "zeta.md"],
                qmd_prelude=["expand: retrieval", "lex: importance of retrieval"],
            )
            saved_summary_path = root / "saved-direct-variability-summary.json"
            saved_summary_path.write_text(
                json.dumps(
                    {
                        "status": "placeholder",
                        "reports": [
                            {"summary_json": str(run_newer)},
                            {"summary_json": str(run_older)},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            stdout = io.StringIO()

            with mock.patch(
                "sys.argv",
                [
                    str(MODULE_PATH),
                    str(saved_summary_path),
                    "--json",
                ],
            ):
                with contextlib.redirect_stdout(stdout):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            rendered = json.loads(stdout.getvalue())
            self.assertEqual(rendered["report_ordering_strategy"], "bundle_label_sequence_ascending")
            self.assertEqual(
                [report["bundle_label"] for report in rendered["reports"]],
                ["1781763136585479729-1257362", "1781763447022688990-1261739"],
            )
            self.assertEqual(
                rendered["latest_run_bundle_label"],
                "1781763447022688990-1261739",
            )
            self.assertTrue(rendered["latest_run_default_exact_match"])
            self.assertTrue(rendered["latest_run_qmd_replay_matches_qmd_default"])
            self.assertFalse(rendered["latest_run_qmd_replay_variant_seen_before_latest_run"])
            self.assertTrue(
                rendered["latest_run_qmd_after_llm_cache_reset_matches_qmd_default"]
            )
            self.assertFalse(
                rendered[
                    "latest_run_qmd_after_llm_cache_reset_variant_seen_before_latest_run"
                ]
            )
            self.assertTrue(rendered["latest_run_smart_query_replay_matches_qmd_default"])
            self.assertTrue(
                rendered["latest_run_smart_query_replay_variant_seen_before_latest_run"]
            )
            self.assertTrue(
                rendered["latest_run_smart_query_replay_match_increases_qmd_default_count"]
            )
            self.assertFalse(
                rendered["latest_run_smart_query_replay_lex_only_matches_qmd_default"]
            )
            self.assertFalse(
                rendered[
                    "latest_run_smart_query_replay_lex_only_variant_seen_before_latest_run"
                ]
            )
            self.assertFalse(
                rendered[
                    "latest_run_smart_query_replay_lex_only_match_increases_qmd_default_count"
                ]
            )
            self.assertTrue(
                rendered["latest_run_smart_query_replay_vec_only_matches_qmd_default"]
            )
            self.assertTrue(
                rendered[
                    "latest_run_smart_query_replay_vec_only_variant_seen_before_latest_run"
                ]
            )
            self.assertTrue(
                rendered[
                    "latest_run_smart_query_replay_vec_only_match_increases_qmd_default_count"
                ]
            )
            self.assertEqual(
                rendered["latest_run_discussion_value"],
                "widens_qmd_branch_family",
            )

    def test_main_saved_direct_variability_summary_renders_human_latest_run_witnesses(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            run_newer = self.write_summary(
                root,
                "1781763447022688990-1261739",
                label="broader standalone expand no-rerank",
                qmd_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_replay_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_replay_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_replay_lex_only_order=["zeta.md", "beta.md", "epsilon.md"],
                smart_query_replay_vec_only_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_after_reset_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_after_reset_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_prelude=["expand: retrieval", "lex: definition of retrieval"],
            )
            run_older = self.write_summary(
                root,
                "1781763136585479729-1257362",
                label="broader standalone expand no-rerank",
                qmd_order=["epsilon.md", "alpha.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_replay_order=["epsilon.md", "alpha.md", "zeta.md"],
                smart_query_replay_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_replay_lex_only_order=["epsilon.md", "alpha.md", "zeta.md"],
                smart_query_replay_vec_only_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_after_reset_order=["epsilon.md", "alpha.md", "zeta.md"],
                smart_query_after_reset_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_prelude=["expand: retrieval", "lex: importance of retrieval"],
            )
            embedded_newer = MODULE.summarize_report(run_newer)
            embedded_older = MODULE.summarize_report(run_older)
            saved_summary_path = root / "saved-direct-variability-summary.json"
            saved_summary_path.write_text(
                json.dumps(
                    {
                        "status": "placeholder",
                        "reports": [embedded_newer, embedded_older],
                    }
                ),
                encoding="utf-8",
            )
            stdout = io.StringIO()

            with mock.patch(
                "sys.argv",
                [
                    str(MODULE_PATH),
                    str(saved_summary_path),
                ],
            ):
                with contextlib.redirect_stdout(stdout):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            rendered = stdout.getvalue()
            self.assertIn("report ordering strategy: bundle_label_sequence_ascending", rendered)
            self.assertIn(
                "report sources: saved_direct_variability_summary_report=2",
                rendered,
            )
            self.assertIn(
                'qmd default order variants: [["epsilon.md", "alpha.md", "zeta.md"], ["epsilon.md", "beta.md", "zeta.md"]]',
                rendered,
            )
            self.assertIn(
                'smart-query default order variants: [["epsilon.md", "beta.md", "zeta.md"]]',
                rendered,
            )
            self.assertIn(
                'shared default document pool: epsilon.md,zeta.md,beta.md',
                rendered,
            )
            self.assertIn("saved summary inputs used: 1", rendered)
            self.assertIn(
                f"saved summary input paths: [\"{saved_summary_path}\"]",
                rendered,
            )
            self.assertIn("unique bundle labels: 2", rendered)
            self.assertIn(
                'bundle label counts: [{"bundle_label": "1781763136585479729-1257362", "count": 1}, {"bundle_label": "1781763447022688990-1261739", "count": 1}]',
                rendered,
            )
            self.assertNotIn("repeated bundle labels:", rendered)
            self.assertIn(
                "latest run bundle: 1781763447022688990-1261739 / match=True",
                rendered,
            )
            self.assertIn(
                f"latest run report source: saved_direct_variability_summary_report via {saved_summary_path} summary-json={run_newer.resolve(strict=False)}",
                rendered,
            )
            self.assertIn(
                f"- 1781763447022688990-1261739: source=saved_direct_variability_summary_report via {saved_summary_path} summary-json={run_newer.resolve(strict=False)} match=True qmd=epsilon.md,beta.md,zeta.md smart-query=epsilon.md,beta.md,zeta.md qmd-prelude=[\"expand: retrieval\", \"lex: definition of retrieval\"] smart-query-prelude=[]",
                rendered,
            )
            self.assertIn(
                "latest run qmd default order: epsilon.md,beta.md,zeta.md",
                rendered,
            )
            self.assertIn(
                "latest run qmd replay order: epsilon.md,beta.md,zeta.md",
                rendered,
            )
            self.assertIn(
                "latest run qmd after-reset order: epsilon.md,beta.md,zeta.md",
                rendered,
            )
            self.assertIn(
                "latest run smart-query replay order: epsilon.md,beta.md,zeta.md",
                rendered,
            )
            self.assertIn(
                "latest run smart-query replay lex-only order: zeta.md,beta.md,epsilon.md",
                rendered,
            )
            self.assertIn(
                "latest run smart-query replay vec-only order: epsilon.md,beta.md,zeta.md",
                rendered,
            )
            self.assertIn(
                "latest run smart-query after-reset order: epsilon.md,beta.md,zeta.md",
                rendered,
            )
            self.assertIn(
                "latest run match-vs-qmd-default witnesses: qmd_replay=True / increases count=True",
                rendered,
            )
            self.assertIn(
                "smart_query_after_reset=True / increases count=True",
                rendered,
            )
            self.assertIn(
                'latest run qmd expansion prelude: ["expand: retrieval", "lex: definition of retrieval"]',
                rendered,
            )
            self.assertIn(
                'stable smart-query default reference order: epsilon.md,beta.md,zeta.md',
                rendered,
            )
            self.assertIn(
                'qmd variant pool relations: [{"order": ["epsilon.md", "alpha.md", "zeta.md"], "within_stable_reference_pool": false, "documents_outside_stable_reference_pool": ["alpha.md"]}, {"order": ["epsilon.md", "beta.md", "zeta.md"], "within_stable_reference_pool": true, "documents_outside_stable_reference_pool": []}]',
                rendered,
            )

    def test_main_dedupes_overlapping_saved_summary_and_raw_bundle_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            run_a = self.write_summary(
                root,
                "run-a",
                label="broader standalone expand no-rerank",
                qmd_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_prelude=["expand: retrieval", "lex: definition of retrieval"],
            )
            saved_summary_path = root / "saved-direct-variability-summary.json"
            saved_summary_path.write_text(
                json.dumps(
                    {
                        "status": "placeholder",
                        "reports": [
                            {"summary_json": str(run_a)},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            stdout = io.StringIO()

            with mock.patch(
                "sys.argv",
                [
                    str(MODULE_PATH),
                    str(saved_summary_path),
                    str(run_a.parent),
                    "--json",
                ],
            ):
                with contextlib.redirect_stdout(stdout):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            rendered = json.loads(stdout.getvalue())
            self.assertEqual(rendered["input_report_count"], 2)
            self.assertEqual(rendered["duplicate_report_count"], 1)
            self.assertEqual(rendered["run_count"], 1)
            self.assertEqual(rendered["report_source_kinds"], ["bundle_summary_json"])
            self.assertEqual(
                rendered["report_source_kind_counts"],
                [{"report_source_kind": "bundle_summary_json", "count": 1}],
            )
            self.assertEqual(rendered["saved_summary_input_count"], 1)
            self.assertEqual(
                rendered["saved_summary_inputs"],
                [str(saved_summary_path)],
            )
            self.assertEqual(
                rendered["latest_run_source_summary_input"],
                str(saved_summary_path),
            )
            self.assertEqual(
                rendered["latest_run_source_summary_inputs"],
                [str(saved_summary_path)],
            )
            self.assertEqual(
                rendered["latest_run_summary_json"],
                str(run_a.resolve(strict=False)),
            )
            self.assertEqual(
                [report["bundle_label"] for report in rendered["reports"]],
                ["run-a"],
            )
            self.assertEqual(
                rendered["reports"][0]["report_source_kind"],
                "bundle_summary_json",
            )
            self.assertEqual(
                rendered["reports"][0]["source_summary_input"],
                str(saved_summary_path),
            )
            self.assertEqual(
                rendered["reports"][0]["source_summary_inputs"],
                [str(saved_summary_path)],
            )

    def test_main_deduped_raw_bundle_with_multiple_saved_summaries_keeps_first_input_as_primary_provenance(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            run_a = self.write_summary(
                root,
                "run-a",
                label="broader standalone expand no-rerank",
                qmd_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_prelude=["expand: retrieval", "lex: definition of retrieval"],
            )
            saved_summary_path_a = root / "saved-direct-variability-summary-a.json"
            saved_summary_path_a.write_text(
                json.dumps(
                    {
                        "status": "placeholder",
                        "reports": [
                            {"summary_json": str(run_a)},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            saved_summary_path_b = root / "saved-direct-variability-summary-b.json"
            saved_summary_path_b.write_text(
                json.dumps(
                    {
                        "status": "placeholder",
                        "reports": [
                            {"summary_json": str(run_a)},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            stdout = io.StringIO()

            with mock.patch(
                "sys.argv",
                [
                    str(MODULE_PATH),
                    str(saved_summary_path_a),
                    str(saved_summary_path_b),
                    str(run_a.parent),
                    "--json",
                ],
            ):
                with contextlib.redirect_stdout(stdout):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            rendered = json.loads(stdout.getvalue())
            self.assertEqual(rendered["input_report_count"], 3)
            self.assertEqual(rendered["duplicate_report_count"], 2)
            self.assertEqual(rendered["run_count"], 1)
            self.assertEqual(
                rendered["latest_run_source_summary_input"],
                str(saved_summary_path_a),
            )
            self.assertEqual(
                rendered["latest_run_source_summary_inputs"],
                [str(saved_summary_path_a), str(saved_summary_path_b)],
            )
            self.assertEqual(
                rendered["reports"][0]["report_source_kind"],
                "bundle_summary_json",
            )
            self.assertEqual(
                rendered["reports"][0]["source_summary_input"],
                str(saved_summary_path_a),
            )
            self.assertEqual(
                rendered["reports"][0]["source_summary_inputs"],
                [str(saved_summary_path_a), str(saved_summary_path_b)],
            )

    def test_main_dedupes_identical_saved_summary_inputs_but_keeps_all_summary_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            run_a = self.write_summary(
                root,
                "run-a",
                label="broader standalone expand no-rerank",
                qmd_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_prelude=["expand: retrieval", "lex: definition of retrieval"],
            )
            saved_summary_path_a = root / "saved-direct-variability-summary-a.json"
            saved_summary_path_a.write_text(
                json.dumps(
                    {
                        "status": "placeholder",
                        "reports": [
                            {"summary_json": str(run_a)},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            saved_summary_path_b = root / "saved-direct-variability-summary-b.json"
            saved_summary_path_b.write_text(
                json.dumps(
                    {
                        "status": "placeholder",
                        "reports": [
                            {"summary_json": str(run_a)},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            stdout = io.StringIO()

            with mock.patch(
                "sys.argv",
                [
                    str(MODULE_PATH),
                    str(saved_summary_path_a),
                    str(saved_summary_path_b),
                    "--json",
                ],
            ):
                with contextlib.redirect_stdout(stdout):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            rendered = json.loads(stdout.getvalue())
            self.assertEqual(rendered["input_report_count"], 2)
            self.assertEqual(rendered["duplicate_report_count"], 1)
            self.assertEqual(rendered["run_count"], 1)
            self.assertEqual(rendered["saved_summary_input_count"], 2)
            self.assertEqual(
                rendered["saved_summary_inputs"],
                [str(saved_summary_path_a), str(saved_summary_path_b)],
            )
            self.assertEqual(
                rendered["latest_run_source_summary_input"],
                str(saved_summary_path_a),
            )
            self.assertEqual(
                rendered["latest_run_source_summary_inputs"],
                [str(saved_summary_path_a), str(saved_summary_path_b)],
            )
            self.assertEqual(
                rendered["reports"][0]["source_summary_input"],
                str(saved_summary_path_a),
            )
            self.assertEqual(
                rendered["reports"][0]["source_summary_inputs"],
                [str(saved_summary_path_a), str(saved_summary_path_b)],
            )

    def test_main_dedupes_embedded_saved_summary_report_against_raw_bundle_input(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            run_a = self.write_summary(
                root,
                "run-a",
                label="broader standalone expand no-rerank",
                qmd_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_prelude=["expand: retrieval", "lex: definition of retrieval"],
            )
            embedded_report = MODULE.summarize_report(run_a)
            embedded_report.pop("summary_json", None)
            saved_summary_path = root / "saved-direct-variability-summary.json"
            saved_summary_path.write_text(
                json.dumps(
                    {
                        "status": "placeholder",
                        "reports": [embedded_report],
                    }
                ),
                encoding="utf-8",
            )
            stdout = io.StringIO()

            with mock.patch(
                "sys.argv",
                [
                    str(MODULE_PATH),
                    str(saved_summary_path),
                    str(run_a.parent),
                    "--json",
                ],
            ):
                with contextlib.redirect_stdout(stdout):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            rendered = json.loads(stdout.getvalue())
            self.assertEqual(rendered["input_report_count"], 2)
            self.assertEqual(rendered["duplicate_report_count"], 1)
            self.assertEqual(rendered["run_count"], 1)
            self.assertEqual(
                rendered["reports"][0]["report_source_kind"],
                "bundle_summary_json",
            )

    def test_main_keeps_distinct_reports_when_only_smart_query_expansion_prelude_differs(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            saved_summary_path = root / "saved-direct-variability-summary.json"
            saved_summary_path.write_text(
                json.dumps(
                    {
                        "status": "placeholder",
                        "reports": [
                            {
                                "bundle_label": "run-a",
                                "label": "broader standalone expand no-rerank",
                                "qmd_order": ["epsilon.md", "beta.md", "zeta.md"],
                                "smart_query_order": ["epsilon.md", "beta.md", "zeta.md"],
                                "qmd_replay_order": ["epsilon.md", "beta.md", "zeta.md"],
                                "smart_query_replay_order": ["epsilon.md", "beta.md", "zeta.md"],
                                "smart_query_replay_lex_only_order": ["epsilon.md", "beta.md", "zeta.md"],
                                "smart_query_replay_vec_only_order": ["epsilon.md", "beta.md", "zeta.md"],
                                "qmd_after_llm_cache_reset_order": ["epsilon.md", "beta.md", "zeta.md"],
                                "smart_query_after_llm_cache_reset_order": ["epsilon.md", "beta.md", "zeta.md"],
                                "qmd_expansion_prelude": ["expand: retrieval", "lex: definition of retrieval"],
                                "smart_query_expansion_prelude": [],
                            },
                            {
                                "bundle_label": "run-a",
                                "label": "broader standalone expand no-rerank",
                                "qmd_order": ["epsilon.md", "beta.md", "zeta.md"],
                                "smart_query_order": ["epsilon.md", "beta.md", "zeta.md"],
                                "qmd_replay_order": ["epsilon.md", "beta.md", "zeta.md"],
                                "smart_query_replay_order": ["epsilon.md", "beta.md", "zeta.md"],
                                "smart_query_replay_lex_only_order": ["epsilon.md", "beta.md", "zeta.md"],
                                "smart_query_replay_vec_only_order": ["epsilon.md", "beta.md", "zeta.md"],
                                "qmd_after_llm_cache_reset_order": ["epsilon.md", "beta.md", "zeta.md"],
                                "smart_query_after_llm_cache_reset_order": ["epsilon.md", "beta.md", "zeta.md"],
                                "qmd_expansion_prelude": ["expand: retrieval", "lex: definition of retrieval"],
                                "smart_query_expansion_prelude": ["lex: definition of retrieval"],
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            stdout = io.StringIO()

            with mock.patch(
                "sys.argv",
                [
                    str(MODULE_PATH),
                    str(saved_summary_path),
                    "--json",
                ],
            ):
                with contextlib.redirect_stdout(stdout):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            rendered = json.loads(stdout.getvalue())
            self.assertEqual(rendered["input_report_count"], 2)
            self.assertEqual(rendered["duplicate_report_count"], 0)
            self.assertEqual(rendered["run_count"], 2)
            self.assertEqual(
                rendered["smart_query_expansion_prelude_variants"],
                [[], ["lex: definition of retrieval"]],
            )

    def test_main_keeps_raw_bundle_distinct_when_saved_summary_only_differs_in_smart_query_expansion_prelude(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            run_a = self.write_summary(
                root,
                "run-a",
                label="broader standalone expand no-rerank",
                qmd_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_prelude=["expand: retrieval", "lex: definition of retrieval"],
            )
            embedded_report = MODULE.summarize_report(run_a)
            embedded_report.pop("summary_json", None)
            embedded_report["smart_query_expansion_prelude"] = ["lex: saved-summary-only witness"]
            saved_summary_path = root / "saved-direct-variability-summary.json"
            saved_summary_path.write_text(
                json.dumps(
                    {
                        "status": "placeholder",
                        "reports": [embedded_report],
                    }
                ),
                encoding="utf-8",
            )
            stdout = io.StringIO()

            with mock.patch(
                "sys.argv",
                [
                    str(MODULE_PATH),
                    str(saved_summary_path),
                    str(run_a.parent),
                    "--json",
                ],
            ):
                with contextlib.redirect_stdout(stdout):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            rendered = json.loads(stdout.getvalue())
            self.assertEqual(rendered["input_report_count"], 2)
            self.assertEqual(rendered["duplicate_report_count"], 0)
            self.assertEqual(rendered["run_count"], 2)
            self.assertEqual(
                rendered["report_source_kinds"],
                [
                    "bundle_summary_json",
                    "saved_direct_variability_summary_report",
                ],
            )
            self.assertEqual(
                rendered["report_source_kind_counts"],
                [
                    {"report_source_kind": "bundle_summary_json", "count": 1},
                    {
                        "report_source_kind": "saved_direct_variability_summary_report",
                        "count": 1,
                    },
                ],
            )
            self.assertEqual(rendered["saved_summary_input_count"], 1)
            self.assertEqual(
                rendered["smart_query_expansion_prelude_variants"],
                [["lex: saved-summary-only witness"], []],
            )
            self.assertEqual(rendered["unique_bundle_label_count"], 1)
            self.assertEqual(
                rendered["bundle_label_counts"],
                [{"bundle_label": "run-a", "count": 2}],
            )
            self.assertEqual(
                rendered["repeated_bundle_labels"],
                ["run-a"],
            )

    def test_main_deduped_raw_bundle_human_reread_keeps_saved_summary_input_provenance(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            run_a = self.write_summary(
                root,
                "run-a",
                label="broader standalone expand no-rerank",
                qmd_order=["epsilon.md", "beta.md", "zeta.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md"],
                qmd_prelude=["expand: retrieval", "lex: definition of retrieval"],
            )
            saved_summary_path = root / "saved-direct-variability-summary.json"
            saved_summary_path.write_text(
                json.dumps(
                    {
                        "status": "placeholder",
                        "reports": [
                            {"summary_json": str(run_a)},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            stdout = io.StringIO()

            with mock.patch(
                "sys.argv",
                [
                    str(MODULE_PATH),
                    str(saved_summary_path),
                    str(run_a.parent),
                ],
            ):
                with contextlib.redirect_stdout(stdout):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            rendered = stdout.getvalue()
            self.assertIn(
                f'latest run report source: bundle_summary_json summary-json={run_a.resolve(strict=False)} saved-summary-inputs=["{saved_summary_path}"]',
                rendered,
            )
            self.assertIn(
                f'- run-a: source=bundle_summary_json summary-json={run_a.resolve(strict=False)} saved-summary-inputs=["{saved_summary_path}"] '
                'match=True qmd=epsilon.md,beta.md,zeta.md '
                'smart-query=epsilon.md,beta.md,zeta.md '
                'qmd-prelude=["expand: retrieval", "lex: definition of retrieval"] '
                'smart-query-prelude=[]',
                rendered,
            )

    def test_main_mixed_saved_summary_and_raw_bundle_human_reread_keeps_source_and_prelude_distinct(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            run_a = self.write_summary(
                root,
                "1781799207840513192-1717003",
                label="broader standalone expand no-rerank",
                qmd_order=["epsilon.md", "beta.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                qmd_replay_order=["beta.md", "epsilon.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                smart_query_replay_order=["beta.md", "epsilon.md", "zeta.md", "delta.md", "gamma.md", "alpha.md"],
                smart_query_replay_lex_only_order=["beta.md", "epsilon.md", "zeta.md"],
                smart_query_replay_vec_only_order=["zeta.md", "epsilon.md", "beta.md", "delta.md", "gamma.md", "alpha.md"],
                qmd_after_reset_order=["epsilon.md", "beta.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                qmd_prelude=["expand: retrieval", "lex: definition of retrieval"],
                smart_query_prelude=[],
            )
            embedded_report = MODULE.summarize_report(run_a)
            embedded_report.pop("summary_json", None)
            embedded_report["smart_query_expansion_prelude"] = ["lex: saved-summary-only witness"]
            saved_summary_path = root / "saved-direct-variability-summary.json"
            saved_summary_path.write_text(
                json.dumps(
                    {
                        "status": "placeholder",
                        "reports": [embedded_report],
                    }
                ),
                encoding="utf-8",
            )
            stdout = io.StringIO()

            with mock.patch(
                "sys.argv",
                [
                    str(MODULE_PATH),
                    str(saved_summary_path),
                    str(run_a.parent),
                ],
            ):
                with contextlib.redirect_stdout(stdout):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            rendered = stdout.getvalue()
            self.assertIn(
                "report sources: bundle_summary_json=1, saved_direct_variability_summary_report=1",
                rendered,
            )
            self.assertIn(
                'smart-query expansion prelude variants: [["lex: saved-summary-only witness"], []]',
                rendered,
            )
            self.assertIn("unique bundle labels: 1", rendered)
            self.assertIn(
                'bundle label counts: [{"bundle_label": "1781799207840513192-1717003", "count": 2}]',
                rendered,
            )
            self.assertIn(
                'repeated bundle labels: ["1781799207840513192-1717003"]',
                rendered,
            )
            self.assertIn(
                f'- 1781799207840513192-1717003: source=saved_direct_variability_summary_report via {saved_summary_path} match=True qmd=epsilon.md,beta.md,zeta.md,alpha.md,delta.md,gamma.md smart-query=epsilon.md,beta.md,zeta.md,alpha.md,delta.md,gamma.md qmd-prelude=["expand: retrieval", "lex: definition of retrieval"] smart-query-prelude=["lex: saved-summary-only witness"]',
                rendered,
            )
            self.assertIn(
                f'- 1781799207840513192-1717003: source=bundle_summary_json summary-json={run_a.resolve(strict=False)} match=True qmd=epsilon.md,beta.md,zeta.md,alpha.md,delta.md,gamma.md smart-query=epsilon.md,beta.md,zeta.md,alpha.md,delta.md,gamma.md qmd-prelude=["expand: retrieval", "lex: definition of retrieval"] smart-query-prelude=[]',
                rendered,
            )

    def test_main_mixed_saved_summary_and_raw_bundle_human_reread_keeps_qmd_prelude_distinct(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            run_a = self.write_summary(
                root,
                "1781799207840513192-1717003",
                label="broader standalone expand no-rerank",
                qmd_order=["epsilon.md", "beta.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                qmd_replay_order=["beta.md", "epsilon.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                smart_query_replay_order=["beta.md", "epsilon.md", "zeta.md", "delta.md", "gamma.md", "alpha.md"],
                smart_query_replay_lex_only_order=["beta.md", "epsilon.md", "zeta.md"],
                smart_query_replay_vec_only_order=["zeta.md", "epsilon.md", "beta.md", "delta.md", "gamma.md", "alpha.md"],
                qmd_after_reset_order=["epsilon.md", "beta.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                qmd_prelude=["expand: retrieval", "lex: definition of retrieval"],
                smart_query_prelude=[],
            )
            embedded_report = MODULE.summarize_report(run_a)
            embedded_report.pop("summary_json", None)
            embedded_report["qmd_expansion_prelude"] = [
                "expand: retrieval",
                "lex: saved-summary-only witness",
            ]
            saved_summary_path = root / "saved-direct-variability-summary.json"
            saved_summary_path.write_text(
                json.dumps(
                    {
                        "status": "placeholder",
                        "reports": [embedded_report],
                    }
                ),
                encoding="utf-8",
            )
            stdout = io.StringIO()

            with mock.patch(
                "sys.argv",
                [
                    str(MODULE_PATH),
                    str(saved_summary_path),
                    str(run_a.parent),
                ],
            ):
                with contextlib.redirect_stdout(stdout):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            rendered = stdout.getvalue()
            self.assertIn(
                'qmd expansion prelude variants: [["expand: retrieval", "lex: saved-summary-only witness"], ["expand: retrieval", "lex: definition of retrieval"]]',
                rendered,
            )
            self.assertIn(
                f'- 1781799207840513192-1717003: source=saved_direct_variability_summary_report via {saved_summary_path} match=True qmd=epsilon.md,beta.md,zeta.md,alpha.md,delta.md,gamma.md smart-query=epsilon.md,beta.md,zeta.md,alpha.md,delta.md,gamma.md qmd-prelude=["expand: retrieval", "lex: saved-summary-only witness"] smart-query-prelude=[]',
                rendered,
            )
            self.assertIn(
                f'- 1781799207840513192-1717003: source=bundle_summary_json summary-json={run_a.resolve(strict=False)} match=True qmd=epsilon.md,beta.md,zeta.md,alpha.md,delta.md,gamma.md smart-query=epsilon.md,beta.md,zeta.md,alpha.md,delta.md,gamma.md qmd-prelude=["expand: retrieval", "lex: definition of retrieval"] smart-query-prelude=[]',
                rendered,
            )

    def test_main_mixed_saved_summary_and_raw_bundle_human_reread_keeps_replay_witnesses_distinct(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            run_a = self.write_summary(
                root,
                "1781799207840513192-1717003",
                label="broader standalone expand no-rerank",
                qmd_order=["epsilon.md", "beta.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                qmd_replay_order=["beta.md", "epsilon.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                smart_query_replay_order=["beta.md", "epsilon.md", "zeta.md", "delta.md", "gamma.md", "alpha.md"],
                smart_query_replay_lex_only_order=["beta.md", "epsilon.md", "zeta.md"],
                smart_query_replay_vec_only_order=["zeta.md", "epsilon.md", "beta.md", "delta.md", "gamma.md", "alpha.md"],
                qmd_after_reset_order=["epsilon.md", "beta.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                qmd_prelude=["expand: retrieval", "lex: definition of retrieval"],
                smart_query_prelude=[],
            )
            embedded_report = MODULE.summarize_report(run_a)
            embedded_report.pop("summary_json", None)
            embedded_report["qmd_replay_order"] = [
                "epsilon.md",
                "beta.md",
                "zeta.md",
                "alpha.md",
                "delta.md",
                "gamma.md",
            ]
            embedded_report["smart_query_replay_order"] = [
                "epsilon.md",
                "beta.md",
                "zeta.md",
                "alpha.md",
                "delta.md",
                "gamma.md",
            ]
            embedded_report["smart_query_replay_lex_only_order"] = [
                "epsilon.md",
                "beta.md",
                "zeta.md",
            ]
            embedded_report["smart_query_replay_vec_only_order"] = [
                "epsilon.md",
                "beta.md",
                "zeta.md",
                "alpha.md",
                "delta.md",
                "gamma.md",
            ]
            saved_summary_path = root / "saved-direct-variability-summary.json"
            saved_summary_path.write_text(
                json.dumps(
                    {
                        "status": "placeholder",
                        "reports": [embedded_report],
                    }
                ),
                encoding="utf-8",
            )
            stdout = io.StringIO()

            with mock.patch(
                "sys.argv",
                [
                    str(MODULE_PATH),
                    str(saved_summary_path),
                    str(run_a.parent),
                ],
            ):
                with contextlib.redirect_stdout(stdout):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            rendered = stdout.getvalue()
            self.assertIn(
                f'- 1781799207840513192-1717003: source=saved_direct_variability_summary_report via {saved_summary_path} match=True qmd=epsilon.md,beta.md,zeta.md,alpha.md,delta.md,gamma.md smart-query=epsilon.md,beta.md,zeta.md,alpha.md,delta.md,gamma.md qmd-prelude=["expand: retrieval", "lex: definition of retrieval"] smart-query-prelude=[] qmd-replay=epsilon.md,beta.md,zeta.md,alpha.md,delta.md,gamma.md smart-query-replay=epsilon.md,beta.md,zeta.md,alpha.md,delta.md,gamma.md smart-query-replay-lex-only=epsilon.md,beta.md,zeta.md smart-query-replay-vec-only=epsilon.md,beta.md,zeta.md,alpha.md,delta.md,gamma.md qmd-after-reset=epsilon.md,beta.md,zeta.md,alpha.md,delta.md,gamma.md smart-query-after-reset=beta.md,epsilon.md,zeta.md,delta.md,gamma.md,alpha.md',
                rendered,
            )
            self.assertIn(
                f'- 1781799207840513192-1717003: source=bundle_summary_json summary-json={run_a.resolve(strict=False)} match=True qmd=epsilon.md,beta.md,zeta.md,alpha.md,delta.md,gamma.md smart-query=epsilon.md,beta.md,zeta.md,alpha.md,delta.md,gamma.md qmd-prelude=["expand: retrieval", "lex: definition of retrieval"] smart-query-prelude=[] qmd-replay=beta.md,epsilon.md,zeta.md,alpha.md,delta.md,gamma.md smart-query-replay=beta.md,epsilon.md,zeta.md,delta.md,gamma.md,alpha.md smart-query-replay-lex-only=beta.md,epsilon.md,zeta.md smart-query-replay-vec-only=zeta.md,epsilon.md,beta.md,delta.md,gamma.md,alpha.md qmd-after-reset=epsilon.md,beta.md,zeta.md,alpha.md,delta.md,gamma.md smart-query-after-reset=beta.md,epsilon.md,zeta.md,delta.md,gamma.md,alpha.md',
                rendered,
            )

    def test_main_same_bundle_latest_run_root_fields_prefer_raw_bundle_authority(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            run_a = self.write_summary(
                root,
                "1781799207840513192-1717003",
                label="broader standalone expand no-rerank",
                qmd_order=["epsilon.md", "beta.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                qmd_replay_order=["beta.md", "epsilon.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                smart_query_replay_order=["beta.md", "epsilon.md", "zeta.md", "delta.md", "gamma.md", "alpha.md"],
                smart_query_replay_lex_only_order=["beta.md", "epsilon.md", "zeta.md"],
                smart_query_replay_vec_only_order=["zeta.md", "epsilon.md", "beta.md", "delta.md", "gamma.md", "alpha.md"],
                qmd_after_reset_order=["epsilon.md", "beta.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                qmd_prelude=["expand: retrieval", "lex: definition of retrieval"],
                smart_query_prelude=[],
            )
            embedded_report = MODULE.summarize_report(run_a)
            embedded_report.pop("summary_json", None)
            embedded_report["qmd_replay_order"] = [
                "epsilon.md",
                "beta.md",
                "zeta.md",
                "alpha.md",
                "delta.md",
                "gamma.md",
            ]
            embedded_report["smart_query_replay_order"] = [
                "epsilon.md",
                "beta.md",
                "zeta.md",
                "alpha.md",
                "delta.md",
                "gamma.md",
            ]
            saved_summary_path = root / "saved-direct-variability-summary.json"
            saved_summary_path.write_text(
                json.dumps(
                    {
                        "status": "placeholder",
                        "reports": [embedded_report],
                    }
                ),
                encoding="utf-8",
            )

            reports = MODULE.collect_reports_from_inputs(
                [
                    str(run_a.parent),
                    str(saved_summary_path),
                ]
            )
            summary = MODULE.summarize_reports(reports)

            self.assertEqual(
                [report["report_source_kind"] for report in summary["reports"]],
                [
                    MODULE.REPORT_SOURCE_KIND_SAVED_DIRECT_VARIABILITY_SUMMARY,
                    MODULE.REPORT_SOURCE_KIND_BUNDLE_SUMMARY_JSON,
                ],
            )
            self.assertEqual(
                summary["latest_run_report_source_kind"],
                MODULE.REPORT_SOURCE_KIND_BUNDLE_SUMMARY_JSON,
            )
            self.assertEqual(
                summary["latest_run_source_summary_input"],
                str(saved_summary_path),
            )
            self.assertEqual(
                summary["latest_run_source_summary_inputs"],
                [str(saved_summary_path)],
            )
            self.assertEqual(
                summary["latest_run_qmd_replay_order"],
                ["beta.md", "epsilon.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
            )
            self.assertEqual(
                summary["latest_run_smart_query_replay_order"],
                ["beta.md", "epsilon.md", "zeta.md", "delta.md", "gamma.md", "alpha.md"],
            )
            rendered = MODULE.render_human_summary(summary)
            self.assertIn(
                f'latest run report source: bundle_summary_json summary-json={run_a.resolve(strict=False)} saved-summary-inputs=["{saved_summary_path}"]',
                rendered,
            )

    def test_main_same_bundle_latest_run_root_fields_prefer_raw_bundle_authority_with_saved_summary_input_first(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            run_a = self.write_summary(
                root,
                "1781799207840513192-1717003",
                label="broader standalone expand no-rerank",
                qmd_order=["epsilon.md", "beta.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                smart_query_order=["epsilon.md", "beta.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                qmd_replay_order=["beta.md", "epsilon.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                smart_query_replay_order=["beta.md", "epsilon.md", "zeta.md", "delta.md", "gamma.md", "alpha.md"],
                smart_query_replay_lex_only_order=["beta.md", "epsilon.md", "zeta.md"],
                smart_query_replay_vec_only_order=["zeta.md", "epsilon.md", "beta.md", "delta.md", "gamma.md", "alpha.md"],
                qmd_after_reset_order=["epsilon.md", "beta.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
                qmd_prelude=["expand: retrieval", "lex: definition of retrieval"],
                smart_query_prelude=[],
            )
            embedded_report = MODULE.summarize_report(run_a)
            embedded_report.pop("summary_json", None)
            embedded_report["qmd_replay_order"] = [
                "epsilon.md",
                "beta.md",
                "zeta.md",
                "alpha.md",
                "delta.md",
                "gamma.md",
            ]
            embedded_report["smart_query_replay_order"] = [
                "epsilon.md",
                "beta.md",
                "zeta.md",
                "alpha.md",
                "delta.md",
                "gamma.md",
            ]
            saved_summary_path = root / "saved-direct-variability-summary.json"
            saved_summary_path.write_text(
                json.dumps(
                    {
                        "status": "placeholder",
                        "reports": [embedded_report],
                    }
                ),
                encoding="utf-8",
            )

            reports = MODULE.collect_reports_from_inputs(
                [
                    str(saved_summary_path),
                    str(run_a.parent),
                ]
            )
            summary = MODULE.summarize_reports(reports)

            self.assertEqual(
                [report["input_position"] for report in summary["reports"]],
                [1, 2],
            )
            self.assertEqual(
                [report["report_source_kind"] for report in summary["reports"]],
                [
                    MODULE.REPORT_SOURCE_KIND_SAVED_DIRECT_VARIABILITY_SUMMARY,
                    MODULE.REPORT_SOURCE_KIND_BUNDLE_SUMMARY_JSON,
                ],
            )
            self.assertEqual(
                summary["latest_run_report_source_kind"],
                MODULE.REPORT_SOURCE_KIND_BUNDLE_SUMMARY_JSON,
            )
            self.assertEqual(
                summary["latest_run_source_summary_input"],
                str(saved_summary_path),
            )
            self.assertEqual(
                summary["latest_run_source_summary_inputs"],
                [str(saved_summary_path)],
            )
            self.assertEqual(
                summary["latest_run_qmd_replay_order"],
                ["beta.md", "epsilon.md", "zeta.md", "alpha.md", "delta.md", "gamma.md"],
            )
            self.assertEqual(
                summary["latest_run_smart_query_replay_order"],
                ["beta.md", "epsilon.md", "zeta.md", "delta.md", "gamma.md", "alpha.md"],
            )
            rendered = MODULE.render_human_summary(summary)
            self.assertIn(
                f'latest run report source: bundle_summary_json summary-json={run_a.resolve(strict=False)} saved-summary-inputs=["{saved_summary_path}"]',
                rendered,
            )

    def test_expand_summary_inputs_rejects_saved_summary_without_report_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            saved_summary_path = root / "saved-direct-variability-summary.json"
            saved_summary_path.write_text(
                json.dumps({"status": "placeholder", "reports": [{}]}),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "did not include a summary_json path"):
                MODULE.expand_summary_inputs([str(saved_summary_path)])

    def test_summarize_reports_can_mark_stable_exact_match(self) -> None:
        reports = [
            {
                "bundle_label": "run-a",
                "label": "broader standalone expand default",
                "qmd_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_order": ["epsilon.md", "beta.md", "zeta.md"],
                "qmd_replay_order": ["beta.md", "epsilon.md", "zeta.md"],
                "smart_query_replay_order": ["beta.md", "epsilon.md", "zeta.md"],
                "qmd_after_llm_cache_reset_order": ["epsilon.md", "beta.md", "alpha.md"],
                "qmd_expansion_prelude": ["expand: retrieval", "lex: definition of retrieval"],
                "default_exact_match": True,
            },
            {
                "bundle_label": "run-b",
                "label": "broader standalone expand default",
                "qmd_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_order": ["epsilon.md", "beta.md", "zeta.md"],
                "qmd_replay_order": ["beta.md", "epsilon.md", "zeta.md"],
                "smart_query_replay_order": ["beta.md", "epsilon.md", "zeta.md"],
                "qmd_after_llm_cache_reset_order": ["epsilon.md", "beta.md", "alpha.md"],
                "qmd_expansion_prelude": ["expand: retrieval", "lex: definition of retrieval"],
                "default_exact_match": True,
            },
        ]

        summary = MODULE.summarize_reports(reports)

        self.assertEqual(summary["status"], "stable_exact_match_across_runs")
        self.assertEqual(summary["exact_match_count"], 2)
        self.assertEqual(summary["mismatch_count"], 0)
        self.assertEqual(
            summary["qmd_vs_stable_smart_query_default_relation"]["diagnosis"],
            "qmd_default_exact_matches_stable_smart_query_default",
        )
        self.assertEqual(
            summary["runtime_retarget_posture"],
            "stable_exact_match_no_runtime_change_needed",
        )
        self.assertFalse(summary["runtime_retarget_justified"])
        self.assertTrue(summary["safe_to_call_slice_stable"])
        self.assertIn("No runtime change is needed for this slice", summary["recommended_next_step"])

    def test_summarize_reports_orders_numeric_bundle_labels_before_latest_run_classification(self) -> None:
        reports = [
            {
                "bundle_label": "1781763447022688990-1261739",
                "label": "broader standalone expand no-rerank",
                "qmd_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_order": ["epsilon.md", "beta.md", "zeta.md"],
                "qmd_replay_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_replay_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_replay_lex_only_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_replay_vec_only_order": ["epsilon.md", "beta.md", "zeta.md"],
                "qmd_after_llm_cache_reset_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_after_llm_cache_reset_order": ["epsilon.md", "beta.md", "zeta.md"],
                "qmd_expansion_prelude": ["expand: retrieval"],
                "smart_query_expansion_prelude": [],
                "default_exact_match": True,
            },
            {
                "bundle_label": "1781763136585479729-1257362",
                "label": "broader standalone expand no-rerank",
                "qmd_order": ["epsilon.md", "alpha.md", "zeta.md"],
                "smart_query_order": ["epsilon.md", "beta.md", "zeta.md"],
                "qmd_replay_order": ["epsilon.md", "alpha.md", "zeta.md"],
                "smart_query_replay_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_replay_lex_only_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_replay_vec_only_order": ["epsilon.md", "beta.md", "zeta.md"],
                "qmd_after_llm_cache_reset_order": ["epsilon.md", "alpha.md", "zeta.md"],
                "smart_query_after_llm_cache_reset_order": ["epsilon.md", "beta.md", "zeta.md"],
                "qmd_expansion_prelude": ["expand: retrieval"],
                "smart_query_expansion_prelude": [],
                "default_exact_match": False,
            },
        ]

        summary = MODULE.summarize_reports(reports)

        self.assertEqual(summary["report_ordering_strategy"], "bundle_label_sequence_ascending")
        self.assertEqual(
            [report["bundle_label"] for report in summary["reports"]],
            ["1781763136585479729-1257362", "1781763447022688990-1261739"],
        )
        self.assertEqual(summary["reports"][0]["input_position"], 2)
        self.assertEqual(summary["reports"][1]["input_position"], 1)
        self.assertEqual(summary["reports"][0]["analysis_position"], 1)
        self.assertEqual(summary["reports"][1]["analysis_position"], 2)
        self.assertEqual(
            summary["latest_run_effect"],
            {
                "bundle_label": "1781763447022688990-1261739",
                "default_exact_match": True,
                "qmd_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_order": ["epsilon.md", "beta.md", "zeta.md"],
                "qmd_replay_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_replay_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_replay_lex_only_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_replay_vec_only_order": ["epsilon.md", "beta.md", "zeta.md"],
                "qmd_after_llm_cache_reset_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_after_llm_cache_reset_order": ["epsilon.md", "beta.md", "zeta.md"],
                "qmd_expansion_prelude": ["expand: retrieval"],
                "smart_query_expansion_prelude": [],
                "qmd_default_variant_seen_before_latest_run": False,
                "smart_query_default_variant_seen_before_latest_run": True,
                "default_pair_seen_before_latest_run": False,
                "qmd_replay_variant_seen_before_latest_run": False,
                "qmd_after_llm_cache_reset_variant_seen_before_latest_run": False,
                "smart_query_after_llm_cache_reset_variant_seen_before_latest_run": True,
                "smart_query_replay_variant_seen_before_latest_run": True,
                "smart_query_replay_lex_only_variant_seen_before_latest_run": True,
                "smart_query_replay_vec_only_variant_seen_before_latest_run": True,
                "qmd_replay_matches_qmd_default": True,
                "qmd_after_llm_cache_reset_matches_qmd_default": True,
                "smart_query_after_llm_cache_reset_matches_qmd_default": True,
                "smart_query_replay_matches_qmd_default": True,
                "smart_query_replay_lex_only_matches_qmd_default": True,
                "smart_query_replay_vec_only_matches_qmd_default": True,
                "qmd_replay_match_increases_qmd_default_count": True,
                "qmd_after_llm_cache_reset_match_increases_qmd_default_count": True,
                "smart_query_after_llm_cache_reset_match_increases_qmd_default_count": True,
                "smart_query_replay_match_increases_qmd_default_count": True,
                "smart_query_replay_lex_only_match_increases_qmd_default_count": True,
                "smart_query_replay_vec_only_match_increases_qmd_default_count": True,
                "classification": "new_qmd_default_variant_against_existing_smart_query_default",
                "discussion_value": "widens_qmd_branch_family",
            },
        )
        self.assertEqual(
            summary["latest_run_bundle_label"],
            "1781763447022688990-1261739",
        )
        self.assertTrue(summary["latest_run_default_exact_match"])

    def test_summarize_reports_orders_same_sequence_bundle_labels_by_numeric_suffix(self) -> None:
        reports = [
            {
                "bundle_label": "1781763447022688990-1261739",
                "label": "broader standalone expand no-rerank",
                "qmd_order": ["epsilon.md", "alpha.md", "zeta.md"],
                "smart_query_order": ["epsilon.md", "beta.md", "zeta.md"],
                "qmd_replay_order": ["epsilon.md", "alpha.md", "zeta.md"],
                "smart_query_replay_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_replay_lex_only_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_replay_vec_only_order": ["epsilon.md", "beta.md", "zeta.md"],
                "qmd_after_llm_cache_reset_order": ["epsilon.md", "alpha.md", "zeta.md"],
                "smart_query_after_llm_cache_reset_order": ["epsilon.md", "beta.md", "zeta.md"],
                "qmd_expansion_prelude": ["expand: retrieval"],
                "smart_query_expansion_prelude": [],
                "default_exact_match": False,
            },
            {
                "bundle_label": "1781763447022688990-1261740",
                "label": "broader standalone expand no-rerank",
                "qmd_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_order": ["epsilon.md", "beta.md", "zeta.md"],
                "qmd_replay_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_replay_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_replay_lex_only_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_replay_vec_only_order": ["epsilon.md", "beta.md", "zeta.md"],
                "qmd_after_llm_cache_reset_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_after_llm_cache_reset_order": ["epsilon.md", "beta.md", "zeta.md"],
                "qmd_expansion_prelude": ["expand: retrieval"],
                "smart_query_expansion_prelude": [],
                "default_exact_match": True,
            },
        ]

        summary = MODULE.summarize_reports(list(reversed(reports)))

        self.assertEqual(summary["report_ordering_strategy"], "bundle_label_sequence_ascending")
        self.assertEqual(
            [report["bundle_label"] for report in summary["reports"]],
            ["1781763447022688990-1261739", "1781763447022688990-1261740"],
        )
        self.assertEqual(summary["reports"][0]["input_position"], 2)
        self.assertEqual(summary["reports"][1]["input_position"], 1)
        self.assertEqual(summary["latest_run_bundle_label"], "1781763447022688990-1261740")
        self.assertTrue(summary["latest_run_default_exact_match"])
        self.assertEqual(
            summary["latest_run_effect"]["classification"],
            "new_qmd_default_variant_against_existing_smart_query_default",
        )
        self.assertEqual(
            summary["latest_run_effect"]["discussion_value"],
            "widens_qmd_branch_family",
        )

    def test_summarize_reports_marks_stable_mismatch_as_runtime_target(self) -> None:
        reports = [
            {
                "bundle_label": "run-a",
                "label": "broader standalone expand candidate-limit",
                "qmd_order": ["epsilon.md", "alpha.md"],
                "smart_query_order": ["epsilon.md", "beta.md"],
                "qmd_replay_order": ["epsilon.md", "alpha.md"],
                "smart_query_replay_order": ["epsilon.md", "beta.md"],
                "smart_query_replay_lex_only_order": ["epsilon.md", "beta.md"],
                "smart_query_replay_vec_only_order": ["epsilon.md", "beta.md"],
                "qmd_after_llm_cache_reset_order": ["epsilon.md", "alpha.md"],
                "qmd_expansion_prelude": ["expand: retrieval", "lex: definition of retrieval"],
                "default_exact_match": False,
            },
            {
                "bundle_label": "run-b",
                "label": "broader standalone expand candidate-limit",
                "qmd_order": ["epsilon.md", "alpha.md"],
                "smart_query_order": ["epsilon.md", "beta.md"],
                "qmd_replay_order": ["epsilon.md", "alpha.md"],
                "smart_query_replay_order": ["epsilon.md", "beta.md"],
                "smart_query_replay_lex_only_order": ["epsilon.md", "beta.md"],
                "smart_query_replay_vec_only_order": ["epsilon.md", "beta.md"],
                "qmd_after_llm_cache_reset_order": ["epsilon.md", "alpha.md"],
                "qmd_expansion_prelude": ["expand: retrieval", "lex: definition of retrieval"],
                "default_exact_match": False,
            },
        ]

        summary = MODULE.summarize_reports(reports)

        self.assertEqual(summary["status"], "stable_same_mismatch_across_runs")
        self.assertEqual(summary["runtime_retarget_posture"], "stable_mismatch_investigate_runtime")
        self.assertTrue(summary["runtime_retarget_justified"])
        self.assertFalse(summary["safe_to_call_slice_stable"])
        self.assertIn("Investigate the stable same-mismatch slice", summary["recommended_next_step"])
        self.assertEqual(
            summary["latest_run_effect"]["classification"],
            "repeated_existing_mismatch_pair",
        )
        self.assertEqual(summary["latest_run_effect"]["qmd_order"], ["epsilon.md", "alpha.md"])
        self.assertEqual(summary["latest_run_effect"]["smart_query_order"], ["epsilon.md", "beta.md"])
        self.assertEqual(
            summary["latest_run_effect"]["discussion_value"],
            "repeats_existing_mismatch_branch",
        )
        self.assertEqual(summary["latest_run_classification"], "repeated_existing_mismatch_pair")
        self.assertEqual(summary["latest_run_discussion_value"], "repeats_existing_mismatch_branch")


if __name__ == "__main__":
    unittest.main()
