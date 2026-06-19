from __future__ import annotations

import io
import json
import pathlib
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

SCRIPT_DIR = pathlib.Path(__file__).resolve().parents[1] / "scripts"
import sys

sys.path.insert(0, str(SCRIPT_DIR))
import rebuild_query_expand_broader_family_reports as rebuild_reports


class RebuildQueryExpandBroaderFamilyReportsTests(unittest.TestCase):
    def test_create_split_root_overlay_replaces_only_requested_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            split_root = root / "split-root"
            split_root.mkdir()
            original_anchor = split_root / "anchor-123"
            sibling_bundle = split_root / "sibling-456"
            original_anchor.mkdir()
            sibling_bundle.mkdir()
            refreshed_anchor = root / "rerun" / "anchor-123"
            refreshed_anchor.mkdir(parents=True)
            overlay_root = root / "overlay"

            effective_overlay = rebuild_reports.create_split_root_overlay(
                split_root,
                refreshed_anchor,
                overlay_root,
            )

            replaced_link = effective_overlay / "anchor-123"
            sibling_link = effective_overlay / "sibling-456"
            self.assertTrue(replaced_link.is_symlink())
            self.assertEqual(replaced_link.resolve(), refreshed_anchor.resolve())
            self.assertTrue(sibling_link.is_symlink())
            self.assertEqual(sibling_link.resolve(), sibling_bundle.resolve())

    def test_main_carries_prior_family_direct_variability_metadata_into_rebuilt_reports_and_stdout(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            maintained_report_dir = root / "maintained"
            maintained_report_dir.mkdir()
            split_root = root / "split-root"
            split_root.mkdir()
            anchor_bundle = split_root / "anchor-123"
            anchor_bundle.mkdir()
            prior_family_report_json = root / "prior-family.json"
            prior_family_report_json.write_text(
                json.dumps(
                    {
                        "direct_variability_status": "qmd_default_instability_keep_runtime_fixed",
                        "direct_variability_inputs_source": "prior_family_report.direct_variability_summary_json",
                        "direct_variability_summary_json": "/tmp/direct-summary.json",
                        "direct_variability_command": [
                            "python3",
                            "scripts/summarize_query_expand_direct_variability.py",
                            "/tmp/direct-summary.json",
                            "--json",
                        ],
                        "direct_variability_report_source_kinds": ["saved_summary_json"],
                        "direct_variability_report_source_kind_counts": {"saved_summary_json": 1},
                        "direct_variability_saved_summary_inputs": [
                            "/tmp/direct-summary.json",
                            "/tmp/direct-summary-older.json",
                        ],
                        "direct_variability_saved_summary_input_count": 2,
                        "direct_variability_unique_bundle_label_count": 1,
                        "direct_variability_bundle_label_counts": [
                            {
                                "bundle_label": "1781777424671231421-1438148",
                                "count": 2,
                            }
                        ],
                        "direct_variability_repeated_bundle_labels": [
                            "1781777424671231421-1438148"
                        ],
                        "direct_variability_latest_run_report_source_kind": "saved_summary_json",
                        "direct_variability_latest_run_source_summary_input": "/tmp/direct-summary.json",
                        "direct_variability_latest_run_source_summary_inputs": [
                            "/tmp/direct-summary.json",
                            "/tmp/direct-summary-older.json",
                        ],
                        "direct_variability_run_count": 9,
                        "direct_variability_qmd_default_order_relation": "changed",
                        "direct_variability_smart_query_default_order_relation": "stable",
                        "direct_variability_exact_match_count": 3,
                        "direct_variability_mismatch_count": 6,
                        "direct_variability_qmd_default_order_variants": [
                            ["epsilon.md", "beta.md"],
                            ["zeta.md", "epsilon.md"],
                        ],
                        "direct_variability_smart_query_default_order_variants": [
                            ["epsilon.md", "beta.md"],
                        ],
                        "direct_variability_qmd_default_order_variant_frequencies": [
                            {"order": ["epsilon.md", "beta.md"], "count": 3},
                            {"order": ["zeta.md", "epsilon.md"], "count": 1},
                        ],
                        "direct_variability_smart_query_default_order_variant_frequencies": [
                            {"order": ["epsilon.md", "beta.md"], "count": 9},
                        ],
                        "direct_variability_qmd_replay_order_variants": [["beta.md", "epsilon.md"]],
                        "direct_variability_smart_query_replay_order_variants": [["epsilon.md", "beta.md"]],
                        "direct_variability_smart_query_replay_lex_only_order_variants": [["epsilon.md", "beta.md"]],
                        "direct_variability_smart_query_replay_vec_only_order_variants": [["epsilon.md", "beta.md"]],
                        "direct_variability_qmd_after_llm_cache_reset_order_variants": [["zeta.md", "epsilon.md"]],
                        "direct_variability_smart_query_after_llm_cache_reset_order_variants": [["epsilon.md", "beta.md"]],
                        "direct_variability_qmd_expansion_prelude_variants": [["expand", "broader"]],
                        "direct_variability_smart_query_expansion_prelude_variants": [["lex", "broader"]],
                        "direct_variability_qmd_default_document_pool": ["beta.md", "epsilon.md", "zeta.md"],
                        "direct_variability_smart_query_default_document_pool": ["beta.md", "epsilon.md"],
                        "direct_variability_shared_default_document_pool": ["beta.md", "epsilon.md"],
                        "direct_variability_qmd_replay_matches_qmd_default_count": 3,
                        "direct_variability_qmd_after_llm_cache_reset_matches_qmd_default_count": 4,
                        "direct_variability_smart_query_after_llm_cache_reset_matches_qmd_default_count": 0,
                        "direct_variability_smart_query_replay_matches_qmd_default_count": 0,
                        "direct_variability_smart_query_replay_lex_only_matches_qmd_default_count": 1,
                        "direct_variability_smart_query_replay_vec_only_matches_qmd_default_count": 1,
                        "direct_variability_runtime_retarget_posture": "qmd_default_instability_keep_runtime_fixed",
                        "direct_variability_runtime_retarget_justified": False,
                        "direct_variability_safe_to_call_slice_stable": False,
                        "direct_variability_stable_pool_diagnosis": "qmd_variants_escape_stable_smart_query_default_pool",
                        "direct_variability_report_ordering_strategy": "bundle_label_sequence_ascending",
                        "direct_variability_latest_run_bundle_label": "1781777424671231421-1438148",
                        "direct_variability_latest_run_default_exact_match": False,
                        "direct_variability_latest_run_qmd_order": ["zeta.md", "epsilon.md"],
                        "direct_variability_latest_run_smart_query_order": ["epsilon.md", "beta.md"],
                        "direct_variability_latest_run_qmd_replay_order": ["beta.md", "epsilon.md"],
                        "direct_variability_latest_run_smart_query_replay_order": ["epsilon.md", "beta.md"],
                        "direct_variability_latest_run_smart_query_replay_lex_only_order": ["epsilon.md", "beta.md"],
                        "direct_variability_latest_run_smart_query_replay_vec_only_order": ["epsilon.md", "beta.md"],
                        "direct_variability_latest_run_qmd_after_llm_cache_reset_order": ["zeta.md", "epsilon.md"],
                        "direct_variability_latest_run_smart_query_after_llm_cache_reset_order": ["epsilon.md", "beta.md"],
                        "direct_variability_latest_run_qmd_expansion_prelude": ["expand", "broader"],
                        "direct_variability_latest_run_smart_query_expansion_prelude": ["lex", "broader"],
                        "direct_variability_latest_run_qmd_default_variant_seen_before_latest_run": True,
                        "direct_variability_latest_run_smart_query_default_variant_seen_before_latest_run": True,
                        "direct_variability_latest_run_default_pair_seen_before_latest_run": True,
                        "direct_variability_latest_run_qmd_replay_matches_qmd_default": False,
                        "direct_variability_latest_run_qmd_after_llm_cache_reset_matches_qmd_default": True,
                        "direct_variability_latest_run_smart_query_after_llm_cache_reset_matches_qmd_default": False,
                        "direct_variability_latest_run_smart_query_replay_matches_qmd_default": False,
                        "direct_variability_latest_run_smart_query_replay_lex_only_matches_qmd_default": False,
                        "direct_variability_latest_run_smart_query_replay_vec_only_matches_qmd_default": False,
                        "direct_variability_latest_run_qmd_replay_variant_seen_before_latest_run": True,
                        "direct_variability_latest_run_qmd_after_llm_cache_reset_variant_seen_before_latest_run": True,
                        "direct_variability_latest_run_smart_query_after_llm_cache_reset_variant_seen_before_latest_run": True,
                        "direct_variability_latest_run_smart_query_replay_variant_seen_before_latest_run": True,
                        "direct_variability_latest_run_smart_query_replay_lex_only_variant_seen_before_latest_run": True,
                        "direct_variability_latest_run_smart_query_replay_vec_only_variant_seen_before_latest_run": True,
                        "direct_variability_latest_run_qmd_replay_match_increases_qmd_default_count": False,
                        "direct_variability_latest_run_qmd_after_llm_cache_reset_match_increases_qmd_default_count": True,
                        "direct_variability_latest_run_smart_query_after_llm_cache_reset_match_increases_qmd_default_count": False,
                        "direct_variability_latest_run_smart_query_replay_match_increases_qmd_default_count": False,
                        "direct_variability_latest_run_smart_query_replay_lex_only_match_increases_qmd_default_count": False,
                        "direct_variability_latest_run_smart_query_replay_vec_only_match_increases_qmd_default_count": False,
                        "direct_variability_latest_run_classification": "qmd_only_new_default_variant",
                        "direct_variability_latest_run_discussion_value": "widens_qmd_branch_family",
                        "direct_variability_recommended_next_step": "Keep runtime fixed; reuse this summary first and only rerun if a genuinely new qmd branch shape appears.",
                        "direct_variability_summary_text": "qmd default widened while smart-query default stayed fixed",
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            output_prefix = root / "artifacts" / "sq-refresh"

            def fake_run_command(argv: list[str]) -> None:
                write_json_target = pathlib.Path(argv[argv.index("--write-json") + 1])
                write_json_target.parent.mkdir(parents=True, exist_ok=True)
                write_json_target.write_text(json.dumps({"status": "ok"}) + "\n", encoding="utf-8")

            argv = [
                "rebuild",
                anchor_bundle.name,
                str(prior_family_report_json),
                str(output_prefix),
                "--maintained-report-dir",
                str(maintained_report_dir),
                "--split-root",
                str(split_root),
            ]

            stdout = io.StringIO()
            with mock.patch.object(rebuild_reports, "run_command", side_effect=fake_run_command):
                with mock.patch.object(rebuild_reports.sys, "argv", argv):
                    with redirect_stdout(stdout):
                        exit_code = rebuild_reports.main()

            self.assertEqual(exit_code, 0)
            for report_path in rebuild_reports.build_output_paths(output_prefix):
                report = json.loads(report_path.read_text(encoding="utf-8"))
                self.assertEqual(report["status"], "ok")
                self.assertEqual(
                    report["direct_variability_inputs_source"],
                    "prior_family_report.direct_variability_summary_json",
                )
                self.assertEqual(
                    report["direct_variability_summary_json"],
                    "/tmp/direct-summary.json",
                )
                self.assertEqual(
                    report["direct_variability_command"],
                    [
                        "python3",
                        "scripts/summarize_query_expand_direct_variability.py",
                        "/tmp/direct-summary.json",
                        "--json",
                    ],
                )
                self.assertEqual(
                    report["direct_variability_report_source_kinds"],
                    ["saved_summary_json"],
                )
                self.assertEqual(
                    report["direct_variability_report_source_kind_counts"],
                    {"saved_summary_json": 1},
                )
                self.assertEqual(
                    report["direct_variability_saved_summary_inputs"],
                    ["/tmp/direct-summary.json", "/tmp/direct-summary-older.json"],
                )
                self.assertEqual(report["direct_variability_saved_summary_input_count"], 2)
                self.assertEqual(report["direct_variability_unique_bundle_label_count"], 1)
                self.assertEqual(
                    report["direct_variability_bundle_label_counts"],
                    [{"bundle_label": "1781777424671231421-1438148", "count": 2}],
                )
                self.assertEqual(
                    report["direct_variability_repeated_bundle_labels"],
                    ["1781777424671231421-1438148"],
                )
                self.assertEqual(
                    report["direct_variability_latest_run_report_source_kind"],
                    "saved_summary_json",
                )
                self.assertEqual(
                    report["direct_variability_latest_run_source_summary_input"],
                    "/tmp/direct-summary.json",
                )
                self.assertEqual(
                    report["direct_variability_latest_run_source_summary_inputs"],
                    ["/tmp/direct-summary.json", "/tmp/direct-summary-older.json"],
                )
                self.assertEqual(
                    report["direct_variability_status"],
                    "qmd_default_instability_keep_runtime_fixed",
                )
                self.assertEqual(report["direct_variability_run_count"], 9)
                self.assertEqual(
                    report["direct_variability_qmd_default_order_relation"],
                    "changed",
                )
                self.assertEqual(
                    report["direct_variability_smart_query_default_order_relation"],
                    "stable",
                )
                self.assertEqual(report["direct_variability_exact_match_count"], 3)
                self.assertEqual(report["direct_variability_mismatch_count"], 6)
                self.assertEqual(
                    report["direct_variability_qmd_default_document_pool"],
                    ["beta.md", "epsilon.md", "zeta.md"],
                )
                self.assertEqual(
                    report["direct_variability_shared_default_document_pool"],
                    ["beta.md", "epsilon.md"],
                )
                self.assertEqual(
                    report["direct_variability_runtime_retarget_posture"],
                    "qmd_default_instability_keep_runtime_fixed",
                )
                self.assertFalse(report["direct_variability_runtime_retarget_justified"])
                self.assertFalse(report["direct_variability_safe_to_call_slice_stable"])
                self.assertEqual(
                    report["direct_variability_stable_pool_diagnosis"],
                    "qmd_variants_escape_stable_smart_query_default_pool",
                )
                self.assertEqual(
                    report["direct_variability_report_ordering_strategy"],
                    "bundle_label_sequence_ascending",
                )
                self.assertEqual(
                    report["direct_variability_latest_run_bundle_label"],
                    "1781777424671231421-1438148",
                )
                self.assertFalse(report["direct_variability_latest_run_default_exact_match"])
                self.assertEqual(
                    report["direct_variability_latest_run_qmd_order"],
                    ["zeta.md", "epsilon.md"],
                )
                self.assertEqual(
                    report["direct_variability_latest_run_smart_query_order"],
                    ["epsilon.md", "beta.md"],
                )
                self.assertEqual(
                    report["direct_variability_smart_query_expansion_prelude_variants"],
                    [["lex", "broader"]],
                )
                self.assertEqual(
                    report["direct_variability_latest_run_smart_query_expansion_prelude"],
                    ["lex", "broader"],
                )
                self.assertTrue(
                    report["direct_variability_latest_run_default_pair_seen_before_latest_run"]
                )
                self.assertEqual(
                    report["direct_variability_latest_run_classification"],
                    "qmd_only_new_default_variant",
                )
                self.assertTrue(
                    report[
                        "direct_variability_latest_run_qmd_default_variant_seen_before_latest_run"
                    ]
                )
                self.assertTrue(
                    report[
                        "direct_variability_latest_run_smart_query_default_variant_seen_before_latest_run"
                    ]
                )
                self.assertTrue(
                    report[
                        "direct_variability_latest_run_qmd_replay_variant_seen_before_latest_run"
                    ]
                )
                self.assertTrue(
                    report[
                        "direct_variability_latest_run_qmd_after_llm_cache_reset_variant_seen_before_latest_run"
                    ]
                )
                self.assertTrue(
                    report[
                        "direct_variability_latest_run_smart_query_after_llm_cache_reset_variant_seen_before_latest_run"
                    ]
                )
                self.assertTrue(
                    report[
                        "direct_variability_latest_run_smart_query_replay_variant_seen_before_latest_run"
                    ]
                )
                self.assertTrue(
                    report[
                        "direct_variability_latest_run_smart_query_replay_lex_only_variant_seen_before_latest_run"
                    ]
                )
                self.assertTrue(
                    report[
                        "direct_variability_latest_run_smart_query_replay_vec_only_variant_seen_before_latest_run"
                    ]
                )
                self.assertEqual(
                    report["direct_variability_latest_run_discussion_value"],
                    "widens_qmd_branch_family",
                )

            stdout_text = stdout.getvalue()
            self.assertIn(
                "direct_variability_inputs_source=prior_family_report.direct_variability_summary_json",
                stdout_text,
            )
            self.assertIn(
                "direct_variability_summary_json=/tmp/direct-summary.json",
                stdout_text,
            )
            self.assertIn(
                'direct_variability_command=["python3", "scripts/summarize_query_expand_direct_variability.py", "/tmp/direct-summary.json", "--json"]',
                stdout_text,
            )
            self.assertIn(
                "direct_variability_report_source_kinds=saved_summary_json",
                stdout_text,
            )
            self.assertIn(
                'direct_variability_report_source_kind_counts={"saved_summary_json": 1}',
                stdout_text,
            )
            self.assertIn(
                "direct_variability_saved_summary_input_count=2",
                stdout_text,
            )
            self.assertIn(
                'direct_variability_saved_summary_inputs=["/tmp/direct-summary.json", "/tmp/direct-summary-older.json"]',
                stdout_text,
            )
            self.assertIn(
                "direct_variability_unique_bundle_label_count=1",
                stdout_text,
            )
            self.assertIn(
                'direct_variability_bundle_label_counts=[{"bundle_label": "1781777424671231421-1438148", "count": 2}]',
                stdout_text,
            )
            self.assertIn(
                'direct_variability_repeated_bundle_labels=["1781777424671231421-1438148"]',
                stdout_text,
            )
            self.assertIn(
                'direct_variability_latest_run_report_source=saved_summary_json via /tmp/direct-summary.json saved-summary-inputs=["/tmp/direct-summary.json", "/tmp/direct-summary-older.json"]',
                stdout_text,
            )
            self.assertIn(
                "direct_variability_status=qmd_default_instability_keep_runtime_fixed",
                stdout_text,
            )
            self.assertIn(
                "direct_variability_run_count=9",
                stdout_text,
            )
            self.assertIn(
                "direct_variability_qmd_default_order_relation=changed",
                stdout_text,
            )
            self.assertIn(
                "direct_variability_smart_query_default_order_relation=stable",
                stdout_text,
            )
            self.assertIn(
                "direct_variability_exact_match_count=3",
                stdout_text,
            )
            self.assertIn(
                "direct_variability_mismatch_count=6",
                stdout_text,
            )
            self.assertIn(
                'direct_variability_qmd_default_order_variant_frequencies=[{"order": ["epsilon.md", "beta.md"], "count": 3}, {"order": ["zeta.md", "epsilon.md"], "count": 1}]',
                stdout_text,
            )
            self.assertIn(
                "direct_variability_qmd_default_document_pool=beta.md,epsilon.md,zeta.md",
                stdout_text,
            )
            self.assertIn(
                "direct_variability_runtime_retarget_posture=qmd_default_instability_keep_runtime_fixed",
                stdout_text,
            )
            self.assertIn(
                "direct_variability_runtime_retarget_justified=False",
                stdout_text,
            )
            self.assertIn(
                "direct_variability_safe_to_call_slice_stable=False",
                stdout_text,
            )
            self.assertIn(
                "direct_variability_stable_pool_diagnosis=qmd_variants_escape_stable_smart_query_default_pool",
                stdout_text,
            )
            self.assertIn(
                "direct_variability_report_ordering_strategy=bundle_label_sequence_ascending",
                stdout_text,
            )
            self.assertIn(
                "direct_variability_latest_run_bundle_label=1781777424671231421-1438148",
                stdout_text,
            )
            self.assertIn(
                "direct_variability_latest_run_default_exact_match=False",
                stdout_text,
            )
            self.assertIn(
                "direct_variability_latest_run_qmd_order=zeta.md,epsilon.md",
                stdout_text,
            )
            self.assertIn(
                "direct_variability_latest_run_smart_query_order=epsilon.md,beta.md",
                stdout_text,
            )
            self.assertIn(
                'direct_variability_smart_query_expansion_prelude_variants=[["lex", "broader"]]',
                stdout_text,
            )
            self.assertIn(
                'direct_variability_latest_run_smart_query_expansion_prelude=["lex", "broader"]',
                stdout_text,
            )
            self.assertIn(
                "direct_variability_latest_run_default_pair_seen_before_latest_run=True",
                stdout_text,
            )
            self.assertIn(
                "direct_variability_latest_run_qmd_default_variant_seen_before_latest_run=True",
                stdout_text,
            )
            self.assertIn(
                "direct_variability_latest_run_smart_query_default_variant_seen_before_latest_run=True",
                stdout_text,
            )
            self.assertIn(
                "direct_variability_latest_run_qmd_replay_variant_seen_before_latest_run=True",
                stdout_text,
            )
            self.assertIn(
                "direct_variability_latest_run_qmd_after_llm_cache_reset_variant_seen_before_latest_run=True",
                stdout_text,
            )
            self.assertIn(
                "direct_variability_latest_run_smart_query_after_llm_cache_reset_variant_seen_before_latest_run=True",
                stdout_text,
            )
            self.assertIn(
                "direct_variability_latest_run_smart_query_replay_variant_seen_before_latest_run=True",
                stdout_text,
            )
            self.assertIn(
                "direct_variability_latest_run_smart_query_replay_lex_only_variant_seen_before_latest_run=True",
                stdout_text,
            )
            self.assertIn(
                "direct_variability_latest_run_smart_query_replay_vec_only_variant_seen_before_latest_run=True",
                stdout_text,
            )
            self.assertIn(
                "direct_variability_latest_run_classification=qmd_only_new_default_variant",
                stdout_text,
            )
            self.assertIn(
                "direct_variability_latest_run_discussion_value=widens_qmd_branch_family",
                stdout_text,
            )
            self.assertIn(
                "direct_variability_recommended_next_step=Keep runtime fixed; reuse this summary first and only rerun if a genuinely new qmd branch shape appears.",
                stdout_text,
            )
            self.assertIn(
                "direct_variability_summary_text=qmd default widened while smart-query default stayed fixed",
                stdout_text,
            )

    def test_main_refreshes_archived_anchor_bundle_before_rebuilding_family_reports(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            maintained_report_dir = root / "maintained"
            maintained_report_dir.mkdir()
            split_root = root / "split-root"
            split_root.mkdir()
            anchor_bundle = split_root / "anchor-123"
            sibling_bundle = split_root / "sibling-456"
            anchor_bundle.mkdir()
            sibling_bundle.mkdir()
            prior_family_report_json = root / "prior-family.json"
            prior_family_report_json.write_text("{}\n", encoding="utf-8")
            rerun_helper = root / "rerun-helper.py"
            rerun_helper.write_text("# stub\n", encoding="utf-8")
            smart_query_bin = root / "smart-query"
            smart_query_bin.write_text("#!/bin/sh\n", encoding="utf-8")
            smart_query_bin.chmod(0o755)
            output_prefix = root / "artifacts" / "sq-refresh"
            refreshed_bundle_dir, overlay_split_root = rebuild_reports.build_archived_refresh_paths(
                output_prefix,
                anchor_bundle.name,
            )
            compare_script = SCRIPT_DIR / "compare_query_expand_broader_artifacts.py"

            commands: list[list[str]] = []

            def fake_run_command(argv: list[str]) -> None:
                commands.append(list(argv))
                if argv[1] == str(rerun_helper.resolve()):
                    refreshed_bundle_dir.mkdir(parents=True, exist_ok=True)
                    return
                write_json_target = pathlib.Path(argv[argv.index("--write-json") + 1])
                write_json_target.parent.mkdir(parents=True, exist_ok=True)
                write_json_target.write_text(json.dumps({"status": "ok"}) + "\n", encoding="utf-8")

            argv = [
                "rebuild",
                anchor_bundle.name,
                str(prior_family_report_json),
                str(output_prefix),
                "--maintained-report-dir",
                str(maintained_report_dir),
                "--split-root",
                str(split_root),
                "--selection-mode",
                "prefer-command-capture-compatible",
                "--refresh-archived-anchor-bundle",
                "--rerun-archived-helper",
                str(rerun_helper),
                "--smart-query-bin",
                str(smart_query_bin),
            ]

            with mock.patch.object(rebuild_reports, "run_command", side_effect=fake_run_command):
                with mock.patch.object(rebuild_reports.sys, "argv", argv):
                    exit_code = rebuild_reports.main()

            self.assertEqual(exit_code, 0)
            self.assertEqual(len(commands), 4)
            self.assertEqual(
                commands[0],
                [
                    rebuild_reports.sys.executable,
                    str(rerun_helper.resolve()),
                    str(anchor_bundle.resolve()),
                    "--output-bundle-dir",
                    str(refreshed_bundle_dir),
                    "--smart-query-bin",
                    str(smart_query_bin.resolve()),
                    "--force",
                ],
            )
            self.assertTrue((overlay_split_root / anchor_bundle.name).is_symlink())
            self.assertEqual(
                (overlay_split_root / anchor_bundle.name).resolve(),
                refreshed_bundle_dir.resolve(),
            )
            self.assertEqual(
                commands[1],
                [
                    rebuild_reports.sys.executable,
                    str(compare_script),
                    "--json",
                    "--write-json",
                    str(output_prefix.parent / "sq-refresh-pair.json"),
                    str(maintained_report_dir.resolve()),
                    str(refreshed_bundle_dir.resolve()),
                ],
            )
            self.assertEqual(commands[2][-1], str(overlay_split_root.resolve()))
            self.assertEqual(commands[3][-1], str(overlay_split_root.resolve()))

            expected_metadata = {
                "archived_anchor_bundle_refresh_requested": True,
                "archived_anchor_bundle_refresh_source_bundle_dir": str(anchor_bundle.resolve()),
                "archived_anchor_bundle_refresh_output_bundle_dir": str(refreshed_bundle_dir.resolve()),
                "archived_anchor_bundle_refresh_overlay_split_root": str(overlay_split_root.resolve()),
                "archived_anchor_bundle_refresh_command": commands[0],
            }
            for report_path in rebuild_reports.build_output_paths(output_prefix):
                report = json.loads(report_path.read_text(encoding="utf-8"))
                self.assertEqual(report["status"], "ok")
                self.assertEqual(
                    {key: report[key] for key in expected_metadata},
                    expected_metadata,
                )


if __name__ == "__main__":
    unittest.main()
