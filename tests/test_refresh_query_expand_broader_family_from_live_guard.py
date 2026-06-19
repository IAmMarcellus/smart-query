import contextlib
import datetime
import importlib.util
import io
import json
import os
import pathlib
import subprocess
import tempfile
import unittest
from unittest import mock


MODULE_PATH = (
    pathlib.Path(__file__).resolve().parents[1]
    / "scripts"
    / "refresh_query_expand_broader_family_from_live_guard.py"
)
SPEC = importlib.util.spec_from_file_location(
    "refresh_query_expand_broader_family_from_live_guard", MODULE_PATH
)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


def write_stub_rebuilt_reports(output_prefix: pathlib.Path) -> None:
    for path in MODULE.build_report_paths(output_prefix):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('{"seed": true}\n', encoding="utf-8")


def write_rebuilt_reports_with_evidence_claims(output_prefix: pathlib.Path, bundle_label: str) -> None:
    pair_json, family_json, reread_json = MODULE.build_report_paths(output_prefix)
    split_bundle_dir = f"/tmp/query-expand-side-by-side/{bundle_label}"

    pair_json.parent.mkdir(parents=True, exist_ok=True)
    pair_json.write_text(
        json.dumps(
            {
                "split_bundle_dir": split_bundle_dir,
                "split": {
                    "order": ["epsilon.md", "beta.md", "zeta.md"],
                    "smart_query_order": ["epsilon.md", "beta.md", "zeta.md"],
                    "smart_query_replay_order": ["beta.md", "epsilon.md", "zeta.md"],
                    "replay_order": ["beta.md", "epsilon.md", "zeta.md"],
                    "order_vs_smart_query_first_divergence": "none",
                    "order_vs_replay_first_divergence": "#1: epsilon.md != beta.md",
                    "replay_vs_smart_query_replay_first_divergence": "none",
                    "query_document_source": "qmd-output-revealed-typed-query",
                    "query_document_signature": ["vec:release audit", "lex:release audit"],
                    "expansion_signature": [
                        "expand:broader-notes+hyde=release audit",
                        "expand:release audit",
                    ],
                },
                "cache_reset": {
                    "split": {
                        "reset_order": ["epsilon.md", "beta.md", "zeta.md"],
                    }
                },
                "qmd_source_inspection": {
                    "dist_root": "/tmp/qmd-dist",
                },
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    family_payload = {
        "selected_bundle_count": 553,
        "compatibility_target_contract_continuity": {
            "status": "carried_forward_with_accepted_bundle_count_drift",
            "summary": "family continuity summary",
            "next_action": "family next action",
            "changed_bucket_keys": ["default_order", "after_reset_order"],
            "metadata_only_changed_bucket_keys": ["default_order", "after_reset_order"],
            "explicit_bundle_count_contract_decision": {
                "active": True,
                "accepted_by_policy": False,
                "bucket_keys": [
                    "default_order",
                    "replay_order",
                    "after_reset_order",
                    "query_two",
                    "later_query_drift",
                ],
                "bundle_count_drift_lines": [
                    "default_order=default order (bundle count: 304 -> 315)",
                    "replay_order=replay order (bundle count: 210 -> 218)",
                    "after_reset_order=after-reset order (bundle count: 287 -> 302)",
                    "query_two=query-#2 (bundle count: 234 -> 238)",
                    "later_query_drift=later-query drift (bundle count: 54 -> 56)",
                ],
                "pending_explicit_review_bucket_keys": [
                    "default_order",
                    "replay_order",
                    "after_reset_order",
                    "query_two",
                    "later_query_drift",
                ],
                "pending_explicit_review_bucket_labels": [
                    "default order",
                    "replay order",
                    "after-reset order",
                    "query-#2",
                    "later-query drift",
                ],
                "pending_explicit_review_bundle_count_drift_lines": [
                    "default_order=default order (bundle count: 304 -> 315)",
                    "replay_order=replay order (bundle count: 210 -> 218)",
                    "after_reset_order=after-reset order (bundle count: 287 -> 302)",
                    "query_two=query-#2 (bundle count: 234 -> 238)",
                    "later_query_drift=later-query drift (bundle count: 54 -> 56)",
                ],
            },
        },
        "compatibility_target_freeze_gate": {
            "status": "ready_to_freeze",
            "summary": "family freeze summary",
            "next_action": "family freeze next action",
            "runtime_only_blocking_bucket_keys": ["replay_order", "query_two", "later_query_drift"],
        },
        "freeze_vs_runtime_decision": {
            "status": "freeze_narrower_target_runtime_blocked",
            "summary": "family runtime summary",
            "next_action": "family runtime next action",
            "runtime_only_blocking_bucket_keys": ["replay_order", "query_two", "later_query_drift"],
            "runtime_blocking_changed_bucket_keys": ["default_order", "after_reset_order"],
        },
        "runtime_retarget_gate": {
            "status": "blocked_by_branch_fanout",
            "blocking_bucket_keys": [
                "default_order",
                "replay_order",
                "after_reset_order",
                "query_two",
                "later_query_drift",
            ],
        },
        "newest_emitted_split_bundle": {
            "status": "locally_green_newest_bundle_keeps_older_red_anchor_active",
            "summary": "newest emitted bundle stays green while an older red anchor remains active",
            "active_latest_local_red_anchor_bundle_label": "1777551016467431498-36416",
            "active_latest_local_red_anchor_reopened_local_bucket_keys": [
                "default_order",
                "replay_order",
            ],
            "active_latest_local_red_anchor_reopened_local_bucket_labels": [
                "default order",
                "replay order",
            ],
            "active_latest_local_red_anchor_reopened_local_review_lines": [
                "default_order=default order (#1: zeta.md != epsilon.md)",
                "replay_order=replay order (#2: epsilon.md != beta.md)",
            ],
            "reopened_local_bucket_keys": ["replay_order"],
            "reopened_local_bucket_labels": ["replay order"],
            "reopened_local_review_lines": [
                "replay_order=replay order (#2: epsilon.md != beta.md)",
            ],
            "local_qmd_internal_bucket_keys": ["after_reset_order"],
            "local_qmd_internal_bucket_labels": ["after-reset order"],
            "local_qmd_internal_review_lines": [
                "after_reset_order=qmd after-reset vs replay (#1: epsilon.md != beta.md)",
            ],
            "local_qmd_default_order": ["epsilon.md", "beta.md", "zeta.md"],
            "local_qmd_replay_order": ["beta.md", "epsilon.md", "zeta.md"],
            "local_qmd_after_reset_order": ["epsilon.md", "beta.md", "zeta.md"],
            "local_smart_query_default_order": ["epsilon.md", "beta.md", "zeta.md"],
            "local_smart_query_replay_order": ["beta.md", "epsilon.md", "zeta.md"],
            "local_smart_query_replay_lex_only_order": [],
            "local_smart_query_replay_vec_only_order": [],
            "local_qmd_order_summary": "default=epsilon.md, beta.md, zeta.md; replay=beta.md, epsilon.md, zeta.md; after-reset=epsilon.md, beta.md, zeta.md",
            "local_smart_query_order_summary": "default=epsilon.md, beta.md, zeta.md; replay=beta.md, epsilon.md, zeta.md",
            "local_replay_exact_match": True,
            "local_replay_alignment_status": "exact_match",
            "local_replay_alignment_summary": "smart-query replay already exact-matches qmd replay on this anchor",
            "local_replay_lex_only_exact_match": False,
            "local_replay_vec_only_exact_match": False,
            "local_replay_lex_only_divergence": "",
            "local_replay_vec_only_divergence": "",
            "local_shape_summary": "default matches smart-query; replay matches smart-query replay; after-reset matches smart-query default",
            "local_qmd_internal_shape_summary": "qmd replay diverges from qmd default; qmd after-reset matches qmd default",
            "query_document_source": "qmd-output-revealed-typed-query",
            "query_document_signature": ["vec:release audit", "lex:release audit"],
            "expansion_signature": [
                "expand:broader-notes+hyde=release audit",
                "expand:release audit",
            ],
            "query_shape_summary": "source=qmd-output-revealed-typed-query; query_signature=vec:release audit | lex:release audit; expansion_signature=expand:broader-notes+hyde=release audit | expand:release audit",
            "authority_note": "do not treat a greener newest emitted sibling as a runtime-retarget signal when the active latest local red anchor still lives on an older comparable bundle",
        },
        "newest_emitted_split_bundle_transition": {
            "status": "newer_bundle_relation_changed",
            "summary": "newest emitted split bundle advanced 1777551016467431498-36415 -> 1777551016467431498-36417 and changed relation to the active latest local red anchor",
            "previous_bundle_label": "1777551016467431498-36415",
            "current_bundle_label": "1777551016467431498-36417",
            "previous_relation_status": "locally_red_newest_bundle_is_active_red_anchor",
            "current_relation_status": "locally_green_newest_bundle_keeps_older_red_anchor_active",
            "previous_relation_summary": "newest emitted bundle 1777551016467431498-36415 was itself the active latest local red anchor on default order and replay order",
            "current_relation_summary": "newest emitted bundle 1777551016467431498-36417 is locally green on smart-query default/replay, so the active latest local red anchor stays on older sibling 1777551016467431498-36416 reopening default order and replay order",
            "previous_reopened_local_bucket_keys": ["default_order", "replay_order"],
            "previous_reopened_local_bucket_labels": ["default order", "replay order"],
            "previous_reopened_local_review_lines": [
                "default_order=default order (#1: zeta.md != epsilon.md)",
                "replay_order=replay order (#2: epsilon.md != beta.md)",
            ],
            "previous_local_qmd_internal_bucket_keys": ["default_order", "replay_order"],
            "previous_local_qmd_internal_bucket_labels": ["default order", "replay order"],
            "previous_local_qmd_internal_review_lines": [
                "default_order=qmd default vs replay (#1: zeta.md != beta.md)",
                "replay_order=qmd replay vs default (#2: epsilon.md != beta.md)",
            ],
            "current_reopened_local_bucket_keys": ["replay_order"],
            "current_reopened_local_bucket_labels": ["replay order"],
            "current_reopened_local_review_lines": [
                "replay_order=replay order (#2: epsilon.md != beta.md)",
            ],
            "current_local_qmd_internal_bucket_keys": ["after_reset_order"],
            "current_local_qmd_internal_bucket_labels": ["after-reset order"],
            "current_local_qmd_internal_review_lines": [
                "after_reset_order=qmd after-reset vs replay (#1: epsilon.md != beta.md)",
            ],
            "previous_active_latest_local_red_anchor_bundle_label": "1777551016467431498-36415",
            "current_active_latest_local_red_anchor_bundle_label": "1777551016467431498-36416",
            "previous_active_latest_local_red_anchor_reopened_local_bucket_keys": [
                "default_order",
                "replay_order",
            ],
            "previous_active_latest_local_red_anchor_reopened_local_bucket_labels": [
                "default order",
                "replay order",
            ],
            "previous_active_latest_local_red_anchor_reopened_local_review_lines": [
                "default_order=default order (#1: zeta.md != epsilon.md)",
                "replay_order=replay order (#2: epsilon.md != beta.md)",
            ],
            "current_active_latest_local_red_anchor_reopened_local_bucket_keys": [
                "default_order",
                "replay_order",
            ],
            "current_active_latest_local_red_anchor_reopened_local_bucket_labels": [
                "default order",
                "replay order",
            ],
            "current_active_latest_local_red_anchor_reopened_local_review_lines": [
                "default_order=default order (#1: zeta.md != epsilon.md)",
                "replay_order=replay order (#2: epsilon.md != beta.md)",
            ],
            "active_latest_local_red_anchor_transition_status": "active_red_anchor_changed",
            "active_latest_local_red_anchor_transition_summary": "active latest local red anchor moved 1777551016467431498-36415 -> 1777551016467431498-36416",
            "latest_local_anchor_bucket_role_transition_summary": "local reopened seams no longer present: default order",
            "local_qmd_internal_bucket_role_transition_summary": "newly qmd-internal-only seams: after-reset order",
        },
        "prior_family_report_reference": {
            "status": "comparable_family_refresh",
            "summary": "family uses the active comparable refresh",
        },
    }
    family_json.write_text(json.dumps(family_payload, indent=2) + "\n", encoding="utf-8")

    reread_payload = dict(family_payload)
    reread_payload.update(
        {
            "selected_bundle_source": "prior-family-report",
            "compatibility_target_contract_continuity": {
                "status": "carried_forward_exactly",
                "summary": "reread continuity summary",
                "next_action": "reread next action",
            },
            "prior_family_report_reference": {
                "status": "frozen_subset_reread",
                "summary": "reread reuses the frozen selected bundle subset",
            },
            "compatibility_target_freeze_gate": {
                "status": "ready_to_freeze",
                "summary": "reread freeze summary",
                "next_action": "reread freeze next action",
                "runtime_only_blocking_bucket_keys": [
                    "default_order",
                    "replay_order",
                    "after_reset_order",
                    "query_two",
                    "later_query_drift",
                ],
            },
            "freeze_vs_runtime_decision": {
                "status": "freeze_narrower_target_runtime_blocked",
                "summary": "reread runtime summary",
                "next_action": "reread runtime next action",
                "runtime_only_blocking_bucket_keys": [
                    "default_order",
                    "replay_order",
                    "after_reset_order",
                    "query_two",
                    "later_query_drift",
                ],
                "runtime_blocking_changed_bucket_keys": [],
            },
        }
    )
    reread_json.write_text(json.dumps(reread_payload, indent=2) + "\n", encoding="utf-8")


def write_rebuilt_reports_with_active_replay_sensitivity_seam(
    output_prefix: pathlib.Path,
    bundle_label: str,
) -> None:
    write_rebuilt_reports_with_evidence_claims(output_prefix, bundle_label)
    pair_json, _, _ = MODULE.build_report_paths(output_prefix)
    pair_payload = json.loads(pair_json.read_text(encoding="utf-8"))
    pair_payload["split"].update(
        {
            "replay_order": ["epsilon.md", "beta.md", "zeta.md"],
            "smart_query_replay_order": ["beta.md", "epsilon.md", "zeta.md"],
            "smart_query_replay_lex_only_order": ["beta.md", "epsilon.md", "zeta.md"],
            "smart_query_replay_vec_only_order": ["beta.md", "epsilon.md", "zeta.md"],
            "replay_vs_smart_query_replay_first_divergence": "#1: epsilon.md != beta.md",
            "replay_vs_smart_query_replay_lex_only_first_divergence": "#1: epsilon.md != beta.md",
            "replay_vs_smart_query_replay_vec_only_first_divergence": "#1: epsilon.md != beta.md",
            "revealed_typed_query_signature": [
                "lex:definition+retrieval",
                "vec:definition+importance+retrieval",
            ],
        }
    )
    pair_json.write_text(json.dumps(pair_payload, indent=2) + "\n", encoding="utf-8")


def write_frozen_replay_sensitivity_pair_report(path: pathlib.Path) -> None:
    path.write_text(
        json.dumps(
            {
                "split_bundle_dir": "/tmp/query-expand-side-by-side/1777543646516152741-4033114",
                "split": {
                    "query_document_source": "qmd-state-typed-plan",
                    "query_document_signature": [
                        "lex:definition+retrieval",
                        "vec:definition+importance+retrieval",
                        "hyde:definition+importance+retrieval+speculative",
                    ],
                    "revealed_typed_query_signature": [
                        "lex:definition+retrieval",
                        "vec:definition+importance+retrieval",
                    ],
                },
                "local_qmd_replay_order": ["beta.md", "epsilon.md", "zeta.md"],
                "local_smart_query_replay_order": ["beta.md", "epsilon.md", "zeta.md"],
                "local_smart_query_replay_lex_only_order": ["beta.md", "epsilon.md", "zeta.md"],
                "local_smart_query_replay_vec_only_order": ["beta.md", "epsilon.md", "zeta.md"],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def write_direct_variability_summary(
    root: pathlib.Path,
    bundle_label: str,
    *,
    label: str,
    qmd_order: list[str],
    smart_query_order: list[str],
) -> pathlib.Path:
    bundle_dir = root / bundle_label
    bundle_dir.mkdir(parents=True, exist_ok=True)
    summary_path = bundle_dir / "summary.json"
    summary_path.write_text(
        json.dumps(
            {
                "label": label,
                "qmd_order": [f"qmd://fixture/{name}" for name in qmd_order],
                "smart_query_order": [f"qmd://fixture/{name}" for name in smart_query_order],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return summary_path


class BackfillDirectVariabilityPayloadMetadataTests(unittest.TestCase):
    def test_merges_latest_bundle_saved_summary_inputs_across_same_bundle_reports(self) -> None:
        payload = {
            "latest_run_bundle_label": "run-a",
            "latest_run_source_summary_input": None,
            "latest_run_source_summary_inputs": [],
            "reports": [
                {
                    "bundle_label": "run-a",
                    "report_source_kind": "saved_direct_variability_summary_report",
                    "source_summary_input": "/tmp/saved-a.json",
                    "source_summary_inputs": ["/tmp/saved-a.json"],
                },
                {
                    "bundle_label": "run-a",
                    "report_source_kind": "bundle_summary_json",
                    "summary_json": "/tmp/run-a/summary.json",
                    "source_summary_input": "/tmp/saved-b.json",
                    "source_summary_inputs": ["/tmp/saved-b.json"],
                },
            ],
        }

        backfilled = MODULE.backfill_direct_variability_payload_metadata(payload)

        self.assertEqual(
            backfilled["latest_run_source_summary_input"],
            "/tmp/saved-a.json",
        )
        self.assertEqual(
            backfilled["latest_run_source_summary_inputs"],
            ["/tmp/saved-a.json", "/tmp/saved-b.json"],
        )
        self.assertEqual(
            backfilled["latest_run_report_source_kind"],
            "bundle_summary_json",
        )

    def test_backfills_empty_derived_metadata_arrays_from_reports(self) -> None:
        payload = {
            "report_source_kinds": [],
            "report_source_kind_counts": [],
            "saved_summary_inputs": [],
            "saved_summary_input_count": 0,
            "unique_bundle_label_count": 0,
            "bundle_label_counts": [],
            "repeated_bundle_labels": [],
            "latest_run_bundle_label": "run-b",
            "reports": [
                {
                    "bundle_label": "run-a",
                    "report_source_kind": "saved_direct_variability_summary_report",
                    "source_summary_input": "/tmp/saved-a.json",
                    "source_summary_inputs": ["/tmp/saved-a.json"],
                },
                {
                    "bundle_label": "run-b",
                    "report_source_kind": "bundle_summary_json",
                    "summary_json": "/tmp/run-b/summary.json",
                    "source_summary_input": "/tmp/saved-b.json",
                    "source_summary_inputs": ["/tmp/saved-b.json"],
                },
                {
                    "bundle_label": "run-b",
                    "report_source_kind": "bundle_summary_json",
                    "summary_json": "/tmp/run-b-second/summary.json",
                },
            ],
        }

        backfilled = MODULE.backfill_direct_variability_payload_metadata(payload)

        self.assertEqual(
            backfilled["report_source_kinds"],
            ["saved_direct_variability_summary_report", "bundle_summary_json"],
        )
        self.assertEqual(
            backfilled["report_source_kind_counts"],
            [
                {
                    "report_source_kind": "saved_direct_variability_summary_report",
                    "count": 1,
                },
                {"report_source_kind": "bundle_summary_json", "count": 2},
            ],
        )
        self.assertEqual(
            backfilled["saved_summary_inputs"],
            ["/tmp/saved-a.json", "/tmp/saved-b.json"],
        )
        self.assertEqual(backfilled["saved_summary_input_count"], 2)
        self.assertEqual(backfilled["unique_bundle_label_count"], 2)
        self.assertEqual(
            backfilled["bundle_label_counts"],
            [
                {"bundle_label": "run-a", "count": 1},
                {"bundle_label": "run-b", "count": 2},
            ],
        )
        self.assertEqual(backfilled["repeated_bundle_labels"], ["run-b"])

    def test_backfills_latest_run_source_summary_input_from_inferred_inputs_when_missing(self) -> None:
        payload = {
            "latest_run_bundle_label": "run-a",
            "reports": [
                {
                    "bundle_label": "run-a",
                    "report_source_kind": "bundle_summary_json",
                    "summary_json": "/tmp/run-a/summary.json",
                    "source_summary_inputs": ["/tmp/saved-a.json", "/tmp/saved-b.json"],
                }
            ],
        }

        backfilled = MODULE.backfill_direct_variability_payload_metadata(payload)

        self.assertEqual(
            backfilled["latest_run_source_summary_input"],
            "/tmp/saved-a.json",
        )
        self.assertEqual(
            backfilled["latest_run_source_summary_inputs"],
            ["/tmp/saved-a.json", "/tmp/saved-b.json"],
        )

    def test_backfills_blank_latest_run_provenance_fields_from_reports(self) -> None:
        payload = {
            "latest_run_bundle_label": "run-b",
            "latest_run_report_source_kind": "   ",
            "latest_run_source_summary_input": "   ",
            "latest_run_source_summary_inputs": ["   ", "/tmp/saved-b.json", ""],
            "reports": [
                {
                    "bundle_label": "run-a",
                    "report_source_kind": "saved_direct_variability_summary_report",
                    "source_summary_input": "/tmp/saved-a.json",
                    "source_summary_inputs": ["/tmp/saved-a.json"],
                },
                {
                    "bundle_label": "run-b",
                    "report_source_kind": "bundle_summary_json",
                    "summary_json": "/tmp/run-b/summary.json",
                    "source_summary_input": "/tmp/saved-b.json",
                    "source_summary_inputs": ["   ", "/tmp/saved-b.json"],
                },
            ],
        }

        backfilled = MODULE.backfill_direct_variability_payload_metadata(payload)

        self.assertEqual(
            backfilled["latest_run_report_source_kind"],
            "bundle_summary_json",
        )
        self.assertEqual(
            backfilled["latest_run_source_summary_input"],
            "/tmp/saved-b.json",
        )
        self.assertEqual(
            backfilled["latest_run_source_summary_inputs"],
            ["/tmp/saved-b.json"],
        )

    def test_backfills_blank_latest_run_metadata_fields_from_latest_run_effect(self) -> None:
        payload = {
            "latest_run_bundle_label": "   ",
            "latest_run_default_exact_match": None,
            "latest_run_qmd_order": [],
            "latest_run_smart_query_order": [],
            "latest_run_qmd_expansion_prelude": [],
            "latest_run_smart_query_replay_matches_qmd_default": None,
            "latest_run_classification": "   ",
            "latest_run_discussion_value": "   ",
            "latest_run_effect": {
                "bundle_label": "run-b",
                "default_exact_match": True,
                "qmd_order": ["epsilon.md", "beta.md"],
                "smart_query_order": ["epsilon.md", "beta.md"],
                "qmd_expansion_prelude": ["expand: retrieval"],
                "smart_query_replay_matches_qmd_default": False,
                "classification": "new_qmd_default_variant_against_existing_smart_query_default",
                "discussion_value": "widens_qmd_branch_family",
            },
            "reports": [
                {
                    "bundle_label": "run-a",
                    "report_source_kind": "saved_direct_variability_summary_report",
                },
                {
                    "bundle_label": "run-b",
                    "report_source_kind": "bundle_summary_json",
                },
            ],
        }

        backfilled = MODULE.backfill_direct_variability_payload_metadata(payload)

        self.assertEqual(backfilled["latest_run_bundle_label"], "run-b")
        self.assertTrue(backfilled["latest_run_default_exact_match"])
        self.assertEqual(backfilled["latest_run_qmd_order"], ["epsilon.md", "beta.md"])
        self.assertEqual(backfilled["latest_run_smart_query_order"], ["epsilon.md", "beta.md"])
        self.assertEqual(
            backfilled["latest_run_qmd_expansion_prelude"],
            ["expand: retrieval"],
        )
        self.assertFalse(backfilled["latest_run_smart_query_replay_matches_qmd_default"])
        self.assertEqual(
            backfilled["latest_run_classification"],
            "new_qmd_default_variant_against_existing_smart_query_default",
        )
        self.assertEqual(
            backfilled["latest_run_discussion_value"],
            "widens_qmd_branch_family",
        )


class ExtractBundleLabelTests(unittest.TestCase):
    def test_extracts_latest_bundle_label_from_stdout_or_stderr(self) -> None:
        stdout = "replay-aware artifact bundle: /tmp/query-expand-side-by-side/111-old\n"
        stderr = "replay-aware artifact bundle: /tmp/query-expand-side-by-side/222-new\n"

        self.assertEqual(MODULE.extract_bundle_label(stdout, stderr), "222-new")
        self.assertEqual(
            MODULE.extract_bundle_path(stdout, stderr),
            "/tmp/query-expand-side-by-side/222-new",
        )

    def test_extract_live_guard_test_name_reads_exact_test_from_command(self) -> None:
        self.assertEqual(
            MODULE.extract_live_guard_test_name(
                MODULE.build_live_guard_command(
                    "query_expand_document_broader_query_shaped_corpus_candidate_limit_matches_live_qmd_order"
                )
            ),
            "query_expand_document_broader_query_shaped_corpus_candidate_limit_matches_live_qmd_order",
        )
        self.assertIsNone(MODULE.extract_live_guard_test_name(["cargo", "test"]))


class SummaryHelperTests(unittest.TestCase):
    def test_summarize_bucket_role_transition_reports_unchanged_qmd_internal_seams(self) -> None:
        self.assertEqual(
            MODULE.summarize_bucket_role_transition(
                ["after-reset order"],
                ["after-reset order"],
                unchanged_prefix="qmd-internal-only seams unchanged",
                empty_summary="no qmd-internal-only seams before or after",
                shared_prefix="still qmd-internal-only",
                removed_prefix="no longer qmd-internal-only",
                added_prefix="newly qmd-internal-only seams",
            ),
            "qmd-internal-only seams unchanged: after-reset order",
        )

    def test_summarize_bucket_role_transition_reports_added_and_removed_qmd_internal_seams(self) -> None:
        self.assertEqual(
            MODULE.summarize_bucket_role_transition(
                ["default order", "replay order"],
                ["replay order", "after-reset order"],
                unchanged_prefix="qmd-internal-only seams unchanged",
                empty_summary="no qmd-internal-only seams before or after",
                shared_prefix="still qmd-internal-only",
                removed_prefix="no longer qmd-internal-only",
                added_prefix="newly qmd-internal-only seams",
            ),
            "still qmd-internal-only: replay order; no longer qmd-internal-only: default order; newly qmd-internal-only seams: after-reset order",
        )

    def test_derive_active_latest_local_red_anchor_relation_distinguishes_newest_vs_older_anchor(self) -> None:
        self.assertEqual(
            MODULE.derive_active_latest_local_red_anchor_relation(
                {"bundle_label": "1777551016467431498-36417"},
                {
                    "newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label": "1777551016467431498-36416"
                },
            ),
            {
                "status": "older_than_newest_local_bundle",
                "summary": "active latest local red anchor remains on older bundle 1777551016467431498-36416 while newest local bundle is 1777551016467431498-36417",
            },
        )
        self.assertEqual(
            MODULE.derive_active_latest_local_red_anchor_relation(
                {"bundle_label": "1777551016467431498-36417"},
                {
                    "newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label": "1777551016467431498-36417"
                },
            ),
            {
                "status": "newest_local_bundle",
                "summary": "active latest local red anchor is still the newest local bundle 1777551016467431498-36417",
            },
        )

    def test_derive_newest_emitted_split_bundle_vs_active_red_anchor_claim_prefers_transition_relation_status(self) -> None:
        self.assertEqual(
            MODULE.derive_newest_emitted_split_bundle_vs_active_red_anchor_claim(
                {
                    "newest_emitted_split_bundle_status": "locally_red_newest_bundle_is_active_red_anchor",
                    "newest_emitted_split_bundle_transition_current_relation_status": "locally_green_newest_bundle_keeps_older_red_anchor_active",
                    "newest_emitted_split_bundle_transition_current_bundle_label": "1777551016467431498-36417",
                    "newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label": "1777551016467431498-36416",
                }
            ),
            {
                "status": "locally_green_newest_bundle_keeps_older_red_anchor_active",
                "bundle_label": "1777551016467431498-36417",
                "active_latest_local_red_anchor_bundle_label": "1777551016467431498-36416",
            },
        )

    def test_summarize_latest_local_anchor_freeze_vs_runtime_relation_includes_qmd_internal(self) -> None:
        self.assertEqual(
            MODULE.summarize_latest_local_anchor_freeze_vs_runtime_relation(
                {
                    "local_open_bucket_keys": ["default_order"],
                    "local_default_alignment_status": "diverged",
                    "local_replay_alignment_status": "exact_match",
                    "qmd_default_replay_relation_status": "collapsed",
                    "local_qmd_internal_bucket_keys": ["after_reset_order"],
                    "after_reset_row_relation": "matches_smart_query_default_only",
                    "after_reset_qmd_row_relation": "matches_qmd_default_only",
                    "query_document_source": "qmd-state-typed-plan",
                    "query_document_signature": ["vec:release audit", "lex:release audit"],
                    "expansion_signature": ["expand:release audit"],
                },
                {
                    "runtime_only_blocking_bucket_keys": [
                        "default_order",
                        "replay_order",
                        "after_reset_order",
                    ],
                    "status": "freeze_candidate_runtime_blocked",
                },
            ),
            "latest_local_open=default_order; latest_local_default_alignment=diverged; latest_local_replay_alignment=exact_match; latest_local_qmd_default_replay=collapsed; latest_local_qmd_internal=after_reset_order; latest_local_after_reset_smart_query=matches_smart_query_default_only; latest_local_after_reset_qmd=matches_qmd_default_only; latest_local_query_shape=[source=qmd-state-typed-plan; query_signature=vec:release audit | lex:release audit; expansion_signature=expand:release audit]; family_runtime_only=default_order, replay_order, after_reset_order; family_status=freeze_candidate_runtime_blocked",
        )

    def test_summarize_latest_local_anchor_freeze_vs_runtime_relation_includes_active_red_anchor_when_present(self) -> None:
        self.assertEqual(
            MODULE.summarize_latest_local_anchor_freeze_vs_runtime_relation(
                {
                    "bundle_label": "1777551016467431498-36417",
                    "local_open_bucket_keys": [],
                    "local_default_alignment_status": "exact_match",
                    "local_replay_alignment_status": "exact_match",
                    "qmd_default_replay_relation_status": "diverged",
                    "local_qmd_internal_bucket_keys": ["replay_order"],
                    "after_reset_row_relation": "matches_smart_query_default_only",
                    "after_reset_qmd_row_relation": "matches_qmd_default_only",
                    "query_document_source": "qmd-output-revealed-typed-query",
                    "query_document_signature": ["vec:release audit", "lex:release audit"],
                    "expansion_signature": ["expand:release audit"],
                },
                {
                    "runtime_only_blocking_bucket_keys": [
                        "replay_order",
                        "query_two",
                        "later_query_drift",
                    ],
                    "status": "freeze_narrower_target_runtime_blocked",
                    "newest_emitted_split_bundle_transition_current_bundle_label": "1777551016467431498-36417",
                    "newest_emitted_split_bundle_transition_current_relation_status": "locally_green_newest_bundle_keeps_older_red_anchor_active",
                    "newest_emitted_split_bundle_reopened_local_bucket_keys": [],
                    "newest_emitted_split_bundle_local_qmd_internal_bucket_keys": [],
                    "newest_emitted_split_bundle_local_qmd_default_order": [
                        "epsilon.md",
                        "beta.md",
                        "zeta.md",
                    ],
                    "newest_emitted_split_bundle_local_qmd_replay_order": [
                        "beta.md",
                        "epsilon.md",
                        "zeta.md",
                    ],
                    "newest_emitted_split_bundle_local_qmd_after_reset_order": [
                        "epsilon.md",
                        "beta.md",
                        "zeta.md",
                    ],
                    "newest_emitted_split_bundle_local_smart_query_default_order": [
                        "epsilon.md",
                        "beta.md",
                        "zeta.md",
                    ],
                    "newest_emitted_split_bundle_local_smart_query_replay_order": [
                        "beta.md",
                        "epsilon.md",
                        "zeta.md",
                    ],
                    "newest_emitted_split_bundle_query_document_source": "qmd-output-revealed-typed-query",
                    "newest_emitted_split_bundle_query_document_signature": [
                        "vec:release audit",
                        "lex:release audit",
                    ],
                    "newest_emitted_split_bundle_expansion_signature": [
                        "expand:release audit"
                    ],
                    "newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label": "1777551016467431498-36416",
                    "newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys": [
                        "default_order",
                        "replay_order",
                    ],
                    "newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_summary": "active latest local red anchor moved 1777551016467431498-36415 -> 1777551016467431498-36416",
                },
            ),
            "latest_local_open=none; latest_local_default_alignment=exact_match; latest_local_replay_alignment=exact_match; latest_local_qmd_default_replay=diverged; latest_local_qmd_internal=replay_order; latest_local_after_reset_smart_query=matches_smart_query_default_only; latest_local_after_reset_qmd=matches_qmd_default_only; latest_local_query_shape=[source=qmd-output-revealed-typed-query; query_signature=vec:release audit | lex:release audit; expansion_signature=expand:release audit]; family_runtime_only=replay_order, query_two, later_query_drift; family_status=freeze_narrower_target_runtime_blocked; newest_emitted_vs_active_red_anchor=bundle 1777551016467431498-36417: relation=locally_green_newest_bundle_keeps_older_red_anchor_active; reopened_local=none; qmd_internal=none; qmd_default_replay=diverged; default_alignment=exact_match; replay_alignment=exact_match; after_reset_smart_query=matches_smart_query_default_only; after_reset_qmd=matches_qmd_default_only; query_source=qmd-output-revealed-typed-query; query_shape=[source=qmd-output-revealed-typed-query; query_signature=vec:release audit | lex:release audit; expansion_signature=expand:release audit]; active_red_anchor=1777551016467431498-36416; active_latest_local_red_anchor=bundle 1777551016467431498-36416: relation=older_than_newest_local_bundle; reopened_local=default_order, replay_order; transition=active latest local red anchor moved 1777551016467431498-36415 -> 1777551016467431498-36416",
        )

    def test_summarize_latest_local_anchor_freeze_vs_runtime_relation_keeps_after_reset_claim_when_newest_bundle_stays_active_red_anchor(self) -> None:
        self.assertEqual(
            MODULE.summarize_latest_local_anchor_freeze_vs_runtime_relation(
                {
                    "bundle_label": "1778746372565236370-2581939",
                    "local_open_bucket_keys": ["default_order", "replay_order"],
                    "local_default_alignment_status": "diverged",
                    "local_replay_alignment_status": "diverged",
                    "qmd_default_replay_relation_status": "collapsed",
                    "local_qmd_internal_bucket_keys": ["after_reset_order"],
                    "after_reset_row_relation": "matches_smart_query_default_only",
                    "after_reset_qmd_row_relation": "matches_qmd_default_only",
                    "query_document_source": "qmd-state-typed-plan",
                    "query_document_signature": ["vec:release audit", "lex:release audit"],
                    "expansion_signature": ["expand:release audit"],
                },
                {
                    "runtime_only_blocking_bucket_keys": [
                        "default_order",
                        "replay_order",
                        "after_reset_order",
                        "query_two",
                        "later_query_drift",
                    ],
                    "status": "freeze_candidate_runtime_blocked",
                    "newest_emitted_split_bundle_transition_current_bundle_label": "1778746372565236370-2581939",
                    "newest_emitted_split_bundle_transition_current_relation_status": "locally_red_newest_bundle_is_active_red_anchor",
                    "newest_emitted_split_bundle_reopened_local_bucket_keys": [
                        "default_order",
                        "replay_order",
                    ],
                    "newest_emitted_split_bundle_local_qmd_internal_bucket_keys": [
                        "after_reset_order"
                    ],
                    "newest_emitted_split_bundle_local_qmd_default_order": [
                        "epsilon.md",
                        "alpha.md",
                        "beta.md",
                    ],
                    "newest_emitted_split_bundle_local_qmd_replay_order": [
                        "epsilon.md",
                        "alpha.md",
                        "beta.md",
                    ],
                    "newest_emitted_split_bundle_local_qmd_after_reset_order": [
                        "epsilon.md",
                        "beta.md",
                        "alpha.md",
                    ],
                    "newest_emitted_split_bundle_local_smart_query_default_order": [
                        "epsilon.md",
                        "beta.md",
                        "alpha.md",
                    ],
                    "newest_emitted_split_bundle_local_smart_query_replay_order": [
                        "beta.md",
                        "epsilon.md",
                        "alpha.md",
                    ],
                    "newest_emitted_split_bundle_query_document_source": "qmd-state-typed-plan",
                    "newest_emitted_split_bundle_query_document_signature": [
                        "vec:release audit",
                        "lex:release audit",
                    ],
                    "newest_emitted_split_bundle_expansion_signature": [
                        "expand:release audit"
                    ],
                    "newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label": "1778746372565236370-2581939",
                    "newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys": [
                        "default_order",
                        "replay_order",
                    ],
                    "newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_summary": "active latest local red anchor stayed on bundle 1778746372565236370-2581939",
                },
            ),
            "latest_local_open=default_order, replay_order; latest_local_default_alignment=diverged; latest_local_replay_alignment=diverged; latest_local_qmd_default_replay=collapsed; latest_local_qmd_internal=after_reset_order; latest_local_after_reset_smart_query=matches_smart_query_default_only; latest_local_after_reset_qmd=matches_qmd_default_only; latest_local_query_shape=[source=qmd-state-typed-plan; query_signature=vec:release audit | lex:release audit; expansion_signature=expand:release audit]; family_runtime_only=default_order, replay_order, after_reset_order, query_two, later_query_drift; family_status=freeze_candidate_runtime_blocked; newest_emitted_vs_active_red_anchor=bundle 1778746372565236370-2581939: relation=locally_red_newest_bundle_is_active_red_anchor; reopened_local=default_order, replay_order; qmd_internal=after_reset_order; qmd_default_replay=collapsed; default_alignment=diverged; replay_alignment=diverged; after_reset_smart_query=matches_smart_query_default_only; after_reset_qmd=matches_neither_qmd_row; query_source=qmd-state-typed-plan; query_shape=[source=qmd-state-typed-plan; query_signature=vec:release audit | lex:release audit; expansion_signature=expand:release audit]; active_latest_local_red_anchor=bundle 1778746372565236370-2581939: relation=newest_local_bundle; reopened_local=default_order, replay_order; transition=active latest local red anchor stayed on bundle 1778746372565236370-2581939",
        )

    def test_build_evidence_claims_backfills_newest_emitted_query_shape_from_matching_pair(self) -> None:
        pair_report = {
            "split_bundle_dir": "/tmp/query-expand-side-by-side/1778764248514492911-3054966",
            "split": {
                "order": ["zeta.md", "epsilon.md", "beta.md"],
                "replay_order": ["zeta.md", "epsilon.md", "beta.md"],
                "order_vs_smart_query_first_divergence": "#1: zeta.md != epsilon.md",
                "replay_vs_smart_query_replay_first_divergence": "#2: epsilon.md != beta.md",
                "order_vs_replay_first_divergence": "none",
                "smart_query_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_replay_order": ["zeta.md", "beta.md", "epsilon.md"],
                "query_document_source": "qmd-state-typed-plan",
                "query_document_signature": ["lex:definition+retrieval", "vec:definition+retrieval+data"],
                "expansion_signature": ["expand:retrieval", "hyde:retrieval+speculative"],
            },
            "cache_reset": {
                "split": {
                    "reset_order": ["epsilon.md", "beta.md", "zeta.md"],
                }
            },
        }
        family_report = {
            "newest_emitted_split_bundle": {
                "status": "locally_red_newest_bundle_is_active_red_anchor",
                "summary": "newest emitted bundle is the active red anchor",
                "active_latest_local_red_anchor_bundle_label": "1778764248514492911-3054966",
                "reopened_local_bucket_keys": ["default_order", "replay_order"],
                "local_qmd_internal_bucket_keys": ["after_reset_order"],
                "local_qmd_default_order": ["zeta.md", "epsilon.md", "beta.md"],
                "local_qmd_replay_order": ["zeta.md", "epsilon.md", "beta.md"],
                "local_qmd_after_reset_order": ["alpha.md", "delta.md", "gamma.md"],
                "local_smart_query_default_order": ["epsilon.md", "beta.md", "zeta.md"],
                "local_smart_query_replay_order": ["zeta.md", "beta.md", "epsilon.md"],
            },
            "newest_emitted_split_bundle_transition": {
                "current_bundle_label": "1778764248514492911-3054966",
                "current_relation_status": "locally_red_newest_bundle_is_active_red_anchor",
            },
        }

        claims = MODULE.build_evidence_claims(
            pair_report,
            family_report,
            family_report,
        )

        authoritative_family = claims["authoritative_family"]
        self.assertEqual(
            authoritative_family["newest_emitted_split_bundle_query_document_source"],
            "qmd-state-typed-plan",
        )
        self.assertEqual(
            authoritative_family["newest_emitted_split_bundle_query_document_signature"],
            ["lex:definition+retrieval", "vec:definition+retrieval+data"],
        )
        self.assertEqual(
            authoritative_family["newest_emitted_split_bundle_expansion_signature"],
            ["expand:retrieval", "hyde:retrieval+speculative"],
        )
        self.assertEqual(
            authoritative_family["newest_emitted_split_bundle_query_shape_summary"],
            "source=qmd-state-typed-plan; query_signature=lex:definition+retrieval | vec:definition+retrieval+data; expansion_signature=expand:retrieval | hyde:retrieval+speculative",
        )
        self.assertEqual(
            MODULE.summarize_newest_emitted_split_bundle_vs_active_red_anchor(
                authoritative_family,
            ),
            "bundle 1778764248514492911-3054966: relation=locally_red_newest_bundle_is_active_red_anchor; reopened_local=default_order, replay_order; qmd_internal=after_reset_order; qmd_default_replay=collapsed; default_alignment=diverged; replay_alignment=diverged; after_reset_smart_query=matches_neither_smart_query_row; after_reset_qmd=matches_neither_qmd_row; query_source=qmd-state-typed-plan; query_shape=[source=qmd-state-typed-plan; query_signature=lex:definition+retrieval | vec:definition+retrieval+data; expansion_signature=expand:retrieval | hyde:retrieval+speculative]",
        )

    def test_build_evidence_claims_backfills_newest_emitted_replay_dependent_claims_from_matching_pair(self) -> None:
        pair_report = {
            "split_bundle_dir": "/tmp/query-expand-side-by-side/1778764248514492911-3054966",
            "split": {
                "order": ["zeta.md", "epsilon.md", "beta.md"],
                "replay_order": ["zeta.md", "epsilon.md", "beta.md"],
                "order_vs_smart_query_first_divergence": "#1: zeta.md != epsilon.md",
                "replay_vs_smart_query_replay_first_divergence": "#2: epsilon.md != beta.md",
                "order_vs_replay_first_divergence": "none",
                "smart_query_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_replay_order": ["zeta.md", "beta.md", "epsilon.md"],
                "query_document_source": "qmd-state-typed-plan",
                "query_document_signature": ["lex:definition+retrieval", "vec:definition+retrieval+data"],
                "expansion_signature": ["expand:retrieval", "hyde:retrieval+speculative"],
            },
            "cache_reset": {
                "split": {
                    "reset_order": ["alpha.md", "delta.md", "gamma.md"],
                }
            },
        }
        family_report = {
            "newest_emitted_split_bundle": {
                "status": "locally_red_newest_bundle_is_active_red_anchor",
                "summary": "newest emitted bundle is the active red anchor",
                "active_latest_local_red_anchor_bundle_label": "1778764248514492911-3054966",
                "reopened_local_bucket_keys": ["default_order", "replay_order"],
                "local_qmd_default_order": ["zeta.md", "epsilon.md", "beta.md"],
                "local_qmd_after_reset_order": ["alpha.md", "delta.md", "gamma.md"],
                "local_smart_query_default_order": ["epsilon.md", "beta.md", "zeta.md"],
                "local_smart_query_replay_order": ["zeta.md", "beta.md", "epsilon.md"],
            },
            "newest_emitted_split_bundle_transition": {
                "current_bundle_label": "1778764248514492911-3054966",
                "current_relation_status": "locally_red_newest_bundle_is_active_red_anchor",
            },
        }

        claims = MODULE.build_evidence_claims(
            pair_report,
            family_report,
            family_report,
        )

        authoritative_family = claims["authoritative_family"]
        matching_current_code_reread = claims["matching_current_code_reread"]

        for claim in (authoritative_family, matching_current_code_reread):
            self.assertEqual(
                claim["newest_emitted_split_bundle_local_replay_alignment_status"],
                "diverged",
            )
            self.assertEqual(
                claim["newest_emitted_split_bundle_qmd_default_replay_relation_status"],
                "collapsed",
            )
            self.assertEqual(
                claim["newest_emitted_split_bundle_after_reset_qmd_row_relation"],
                "matches_neither_qmd_row",
            )
            self.assertEqual(
                claim["newest_emitted_split_bundle_after_reset_matching_qmd_rows"],
                [],
            )
            self.assertEqual(
                claim["newest_emitted_split_bundle_local_qmd_internal_bucket_keys"],
                ["after_reset_order"],
            )
            self.assertEqual(
                claim["newest_emitted_split_bundle_local_qmd_internal_shape_summary"],
                "qmd replay matches qmd default; qmd after-reset matches neither qmd row",
            )

        self.assertEqual(
            MODULE.summarize_newest_emitted_split_bundle_vs_active_red_anchor(
                authoritative_family,
            ),
            "bundle 1778764248514492911-3054966: relation=locally_red_newest_bundle_is_active_red_anchor; reopened_local=default_order, replay_order; qmd_internal=after_reset_order; qmd_default_replay=collapsed; default_alignment=diverged; replay_alignment=diverged; after_reset_smart_query=matches_neither_smart_query_row; after_reset_qmd=matches_neither_qmd_row; query_source=qmd-state-typed-plan; query_shape=[source=qmd-state-typed-plan; query_signature=lex:definition+retrieval | vec:definition+retrieval+data; expansion_signature=expand:retrieval | hyde:retrieval+speculative]",
        )

    def test_build_evidence_claims_backfills_missing_newest_emitted_local_order_rows_from_matching_pair(self) -> None:
        pair_report = {
            "split_bundle_dir": "/tmp/query-expand-side-by-side/1778782140572859882-3528450",
            "split": {
                "order": ["epsilon.md", "beta.md", "zeta.md"],
                "replay_order": ["beta.md", "epsilon.md", "zeta.md"],
                "order_vs_smart_query_first_divergence": "none",
                "replay_vs_smart_query_replay_first_divergence": "#1: epsilon.md != beta.md",
                "order_vs_replay_first_divergence": "#1: epsilon.md != beta.md",
                "smart_query_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_replay_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_replay_lex_only_order": ["beta.md", "epsilon.md", "zeta.md"],
                "smart_query_replay_vec_only_order": ["epsilon.md", "beta.md", "zeta.md"],
                "query_document_source": "qmd-state-typed-plan",
                "query_document_signature": ["vec:release audit", "lex:release audit"],
                "expansion_signature": [
                    "expand:broader-notes+hyde=release audit",
                    "expand:release audit",
                ],
            },
            "cache_reset": {
                "split": {
                    "reset_order": ["epsilon.md", "beta.md", "zeta.md"],
                }
            },
        }
        family_report = {
            "newest_emitted_split_bundle": {
                "status": "locally_red_newest_bundle_is_active_red_anchor",
                "summary": "newest emitted bundle is the active red anchor",
                "active_latest_local_red_anchor_bundle_label": "1778782140572859882-3528450",
                "reopened_local_bucket_keys": ["replay_order"],
                "local_qmd_internal_bucket_keys": ["replay_order"],
                "local_qmd_internal_bucket_labels": ["replay order"],
            },
            "newest_emitted_split_bundle_transition": {
                "current_bundle_label": "1778782140572859882-3528450",
                "current_relation_status": "locally_red_newest_bundle_is_active_red_anchor",
            },
        }

        claims = MODULE.build_evidence_claims(
            pair_report,
            family_report,
            family_report,
        )

        authoritative_family = claims["authoritative_family"]
        matching_current_code_reread = claims["matching_current_code_reread"]

        for claim in (authoritative_family, matching_current_code_reread):
            self.assertEqual(
                claim["newest_emitted_split_bundle_local_qmd_order_summary"],
                "default=epsilon.md, beta.md, zeta.md; replay=beta.md, epsilon.md, zeta.md; after-reset=epsilon.md, beta.md, zeta.md",
            )
            self.assertEqual(
                claim["newest_emitted_split_bundle_local_smart_query_order_summary"],
                "default=epsilon.md, beta.md, zeta.md; replay=epsilon.md, beta.md, zeta.md",
            )

        self.assertEqual(
            authoritative_family["newest_emitted_split_bundle_local_qmd_default_order"],
            ["epsilon.md", "beta.md", "zeta.md"],
        )
        self.assertEqual(
            authoritative_family["newest_emitted_split_bundle_local_qmd_replay_order"],
            ["beta.md", "epsilon.md", "zeta.md"],
        )
        self.assertEqual(
            authoritative_family["newest_emitted_split_bundle_local_qmd_after_reset_order"],
            ["epsilon.md", "beta.md", "zeta.md"],
        )
        self.assertEqual(
            authoritative_family["newest_emitted_split_bundle_default_order_first_divergence"],
            "none",
        )
        self.assertEqual(
            authoritative_family["newest_emitted_split_bundle_replay_order_first_divergence"],
            "#1: beta.md != epsilon.md",
        )
        self.assertEqual(
            authoritative_family[
                "newest_emitted_split_bundle_order_vs_replay_first_divergence"
            ],
            "#1: epsilon.md != beta.md",
        )
        self.assertEqual(
            authoritative_family[
                "newest_emitted_split_bundle_after_reset_order_first_divergence"
            ],
            "none",
        )
        self.assertEqual(
            authoritative_family["newest_emitted_split_bundle_local_smart_query_default_order"],
            ["epsilon.md", "beta.md", "zeta.md"],
        )
        self.assertEqual(
            authoritative_family["newest_emitted_split_bundle_local_smart_query_replay_order"],
            ["epsilon.md", "beta.md", "zeta.md"],
        )
        self.assertEqual(
            authoritative_family[
                "newest_emitted_split_bundle_local_smart_query_replay_lex_only_order"
            ],
            ["beta.md", "epsilon.md", "zeta.md"],
        )
        self.assertEqual(
            authoritative_family[
                "newest_emitted_split_bundle_local_smart_query_replay_vec_only_order"
            ],
            ["epsilon.md", "beta.md", "zeta.md"],
        )
        self.assertTrue(
            authoritative_family["newest_emitted_split_bundle_local_replay_lex_only_exact_match"]
        )
        self.assertFalse(
            authoritative_family["newest_emitted_split_bundle_local_replay_vec_only_exact_match"]
        )
        self.assertEqual(
            authoritative_family["newest_emitted_split_bundle_local_replay_lex_only_divergence"],
            "none",
        )
        self.assertEqual(
            authoritative_family["newest_emitted_split_bundle_local_replay_vec_only_divergence"],
            "#1: beta.md != epsilon.md",
        )
        self.assertEqual(
            authoritative_family["newest_emitted_split_bundle_local_default_alignment_status"],
            "exact_match",
        )
        self.assertEqual(
            authoritative_family["newest_emitted_split_bundle_local_replay_alignment_status"],
            "diverged",
        )
        self.assertEqual(
            authoritative_family["newest_emitted_split_bundle_qmd_default_replay_relation_status"],
            "diverged",
        )
        self.assertEqual(
            authoritative_family["newest_emitted_split_bundle_after_reset_row_relation"],
            "matches_smart_query_default_and_replay",
        )
        self.assertEqual(
            authoritative_family["newest_emitted_split_bundle_after_reset_qmd_row_relation"],
            "matches_qmd_default_only",
        )
        self.assertEqual(
            MODULE.summarize_newest_emitted_split_bundle_vs_active_red_anchor(
                authoritative_family,
            ),
            "bundle 1778782140572859882-3528450: relation=locally_red_newest_bundle_is_active_red_anchor; reopened_local=replay_order; qmd_internal=replay_order; qmd_default_replay=diverged; default_alignment=exact_match; replay_alignment=diverged; after_reset_smart_query=matches_smart_query_default_and_replay; after_reset_qmd=matches_qmd_default_only; query_source=qmd-state-typed-plan; query_shape=[source=qmd-state-typed-plan; query_signature=vec:release audit | lex:release audit; expansion_signature=expand:broader-notes+hyde=release audit | expand:release audit]",
        )

    def test_build_evidence_claims_backfills_missing_newest_emitted_reopened_local_aliases_from_matching_pair(self) -> None:
        pair_report = {
            "split_bundle_dir": "/tmp/query-expand-side-by-side/1778782140572859882-3528450",
            "split": {
                "order": ["epsilon.md", "beta.md", "zeta.md"],
                "replay_order": ["beta.md", "epsilon.md", "zeta.md"],
                "order_vs_smart_query_first_divergence": "none",
                "replay_vs_smart_query_replay_first_divergence": "#1: epsilon.md != beta.md",
                "order_vs_replay_first_divergence": "#1: epsilon.md != beta.md",
                "smart_query_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_replay_order": ["epsilon.md", "beta.md", "zeta.md"],
                "query_document_source": "qmd-state-typed-plan",
                "query_document_signature": ["vec:release audit", "lex:release audit"],
                "expansion_signature": ["expand:release audit"],
            },
            "cache_reset": {
                "split": {
                    "reset_order": ["epsilon.md", "beta.md", "zeta.md"],
                }
            },
        }
        family_report = {
            "newest_emitted_split_bundle": {
                "status": "locally_red_newest_bundle_is_active_red_anchor",
                "summary": "newest emitted bundle is the active red anchor",
                "active_latest_local_red_anchor_bundle_label": "1778782140572859882-3528450",
            },
            "newest_emitted_split_bundle_transition": {
                "current_bundle_label": "1778782140572859882-3528450",
                "current_relation_status": "locally_red_newest_bundle_is_active_red_anchor",
            },
        }

        claims = MODULE.build_evidence_claims(
            pair_report,
            family_report,
            family_report,
        )

        newest_local_pair = claims["newest_local_pair"]
        authoritative_family = claims["authoritative_family"]
        matching_current_code_reread = claims["matching_current_code_reread"]

        for claim in (authoritative_family, matching_current_code_reread):
            self.assertEqual(
                claim["newest_emitted_split_bundle_reopened_local_bucket_keys"],
                ["replay_order"],
            )
            self.assertEqual(
                claim["newest_emitted_split_bundle_reopened_local_bucket_labels"],
                ["replay order"],
            )
            self.assertEqual(
                claim[
                    "newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys"
                ],
                ["replay_order"],
            )
            self.assertEqual(
                claim[
                    "newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_labels"
                ],
                ["replay order"],
            )
            self.assertEqual(
                claim["newest_emitted_split_bundle_reopened_local_review_lines"],
                ["replay_order=replay order (#1: epsilon.md != beta.md)"],
            )
            self.assertEqual(
                claim[
                    "newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_review_lines"
                ],
                ["replay_order=replay order (#1: epsilon.md != beta.md)"],
            )
            self.assertEqual(
                claim["newest_emitted_split_bundle_local_qmd_internal_review_lines"],
                ["replay_order=qmd replay vs default (#1: epsilon.md != beta.md)"],
            )

        self.assertEqual(
            MODULE.summarize_newest_emitted_split_bundle_vs_active_red_anchor(
                authoritative_family,
            ),
            "bundle 1778782140572859882-3528450: relation=locally_red_newest_bundle_is_active_red_anchor; reopened_local=replay_order; qmd_internal=replay_order; qmd_default_replay=diverged; default_alignment=exact_match; replay_alignment=diverged; after_reset_smart_query=matches_smart_query_default_and_replay; after_reset_qmd=matches_qmd_default_only; query_source=qmd-state-typed-plan; query_shape=[source=qmd-state-typed-plan; query_signature=vec:release audit | lex:release audit; expansion_signature=expand:release audit]",
        )
        self.assertEqual(
            MODULE.summarize_active_latest_local_red_anchor(
                newest_local_pair,
                authoritative_family,
            ),
            "bundle 1778782140572859882-3528450: relation=newest_local_bundle; reopened_local=replay_order",
        )

    def test_build_evidence_claims_records_active_vs_frozen_replay_sensitivity(self) -> None:
        active_pair_report = {
            "split_bundle_dir": "/tmp/query-expand-side-by-side/1780078678729209623-3959418",
            "split": {
                "order": ["epsilon.md", "beta.md", "zeta.md"],
                "replay_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_order": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_replay_order": ["beta.md", "epsilon.md", "zeta.md"],
                "smart_query_replay_lex_only_order": ["beta.md", "epsilon.md", "zeta.md"],
                "smart_query_replay_vec_only_order": ["beta.md", "epsilon.md", "zeta.md"],
                "query_document_source": "qmd-state-typed-plan",
                "query_document_signature": [
                    "lex:definition+retrieval",
                    "vec:definition+importance+retrieval",
                    "hyde:retrieval+data+speculative",
                ],
                "revealed_typed_query_signature": [
                    "lex:definition+retrieval",
                    "vec:definition+importance+retrieval",
                ],
            },
            "cache_reset": {
                "split": {
                    "reset_order": ["epsilon.md", "beta.md", "zeta.md"],
                }
            },
        }
        family_report = {
            "newest_emitted_split_bundle": {
                "active_latest_local_red_anchor_bundle_label": "1780078678729209623-3959418",
            },
            "newest_emitted_split_bundle_transition": {
                "current_bundle_label": "1780078678729209623-3959418",
                "current_relation_status": "locally_red_newest_bundle_is_active_red_anchor",
            },
        }
        frozen_pair_report = {
            "split_bundle_dir": "/tmp/query-expand-side-by-side/1777543646516152741-4033114",
            "split": {
                "query_document_source": "qmd-state-typed-plan",
                "query_document_signature": [
                    "lex:definition+retrieval",
                    "vec:definition+importance+retrieval",
                    "hyde:definition+importance+retrieval+speculative",
                ],
                "revealed_typed_query_signature": [
                    "lex:definition+retrieval",
                    "vec:definition+importance+retrieval",
                ],
            },
            "local_qmd_replay_order": ["beta.md", "epsilon.md", "zeta.md"],
            "local_smart_query_replay_order": ["beta.md", "epsilon.md", "zeta.md"],
            "local_smart_query_replay_lex_only_order": ["beta.md", "epsilon.md", "zeta.md"],
            "local_smart_query_replay_vec_only_order": ["beta.md", "epsilon.md", "zeta.md"],
        }

        claims = MODULE.build_evidence_claims(
            active_pair_report,
            family_report,
            family_report,
            frozen_pair_report=frozen_pair_report,
        )

        sensitivity = claims["active_vs_frozen_replay_sensitivity"]
        self.assertEqual(
            sensitivity["status"],
            "qmd_changes_top_three_while_smart_query_branches_stay_fixed",
        )
        self.assertEqual(sensitivity["qmd_replay_relation"], "changed")
        self.assertEqual(sensitivity["smart_query_replay_relation"], "same")
        self.assertEqual(
            sensitivity["active"]["qmd_replay_top_three"],
            ["epsilon.md", "beta.md", "zeta.md"],
        )
        self.assertEqual(
            sensitivity["frozen"]["qmd_replay_top_three"],
            ["beta.md", "epsilon.md", "zeta.md"],
        )
        self.assertIn("smart-query replay/full=same", sensitivity["summary"])

    def test_derive_bundle_count_contract_review_marks_pending_explicit_review(self) -> None:
        self.assertEqual(
            MODULE.derive_bundle_count_contract_review(
                {
                    "active": True,
                    "accepted_by_policy": False,
                    "bucket_keys": ["default_order", "query_two"],
                    "bundle_count_drift_lines": [
                        "default_order=default order (bundle count: 304 -> 315)",
                        "query_two=query-#2 (bundle count: 234 -> 238)",
                    ],
                    "pending_explicit_review_bucket_keys": ["default_order", "query_two"],
                    "pending_explicit_review_bucket_labels": ["default order", "query-#2"],
                    "pending_explicit_review_bundle_count_drift_lines": [
                        "default_order=default order (bundle count: 304 -> 315)",
                        "query_two=query-#2 (bundle count: 234 -> 238)",
                    ],
                }
            ),
            {
                "active": True,
                "accepted_by_policy": False,
                "status": "pending_explicit_review",
                "summary": "pending_explicit_review=default_order, query_two",
                "bundle_count_drift_lines": [
                    "default_order=default order (bundle count: 304 -> 315)",
                    "query_two=query-#2 (bundle count: 234 -> 238)",
                ],
                "pending_explicit_review_bucket_keys": ["default_order", "query_two"],
                "pending_explicit_review_bucket_labels": ["default order", "query-#2"],
                "pending_explicit_review_bundle_count_drift_lines": [
                    "default_order=default order (bundle count: 304 -> 315)",
                    "query_two=query-#2 (bundle count: 234 -> 238)",
                ],
            },
        )


class DerivedClaimTests(unittest.TestCase):
    def test_derive_after_reset_row_relation_distinguishes_default_replay_and_neither(self) -> None:
        self.assertEqual(
            MODULE.derive_after_reset_row_relation(
                ["epsilon.md", "beta.md", "zeta.md"],
                ["epsilon.md", "beta.md", "zeta.md"],
                ["beta.md", "epsilon.md", "zeta.md"],
            ),
            {
                "status": "matches_smart_query_default_only",
                "matching_smart_query_rows": ["smart_query_default"],
                "after_reset_vs_smart_query_default_first_divergence": "none",
                "after_reset_vs_smart_query_replay_first_divergence": "#1: epsilon.md != beta.md",
            },
        )
        self.assertEqual(
            MODULE.derive_after_reset_row_relation(
                ["beta.md", "epsilon.md", "zeta.md"],
                ["epsilon.md", "beta.md", "zeta.md"],
                ["beta.md", "epsilon.md", "zeta.md"],
            )["status"],
            "matches_smart_query_replay_only",
        )
        self.assertEqual(
            MODULE.derive_after_reset_row_relation(
                ["beta.md", "zeta.md"],
                ["epsilon.md", "beta.md"],
                ["zeta.md", "epsilon.md"],
            )["status"],
            "matches_neither_smart_query_row",
        )

    def test_derive_two_row_relation_distinguishes_qmd_default_replay_and_neither(self) -> None:
        self.assertEqual(
            MODULE.derive_two_row_relation(
                ["epsilon.md", "beta.md", "zeta.md"],
                ["epsilon.md", "beta.md", "zeta.md"],
                ["beta.md", "epsilon.md", "zeta.md"],
                default_row_key="qmd_default",
                replay_row_key="qmd_replay",
                status_prefix="qmd",
                divergence_prefix="after_reset_vs_qmd",
            ),
            {
                "status": "matches_qmd_default_only",
                "matching_qmd_rows": ["qmd_default"],
                "after_reset_vs_qmd_default_first_divergence": "none",
                "after_reset_vs_qmd_replay_first_divergence": "#1: epsilon.md != beta.md",
            },
        )
        self.assertEqual(
            MODULE.derive_two_row_relation(
                ["beta.md", "epsilon.md", "zeta.md"],
                ["epsilon.md", "beta.md", "zeta.md"],
                ["beta.md", "epsilon.md", "zeta.md"],
                default_row_key="qmd_default",
                replay_row_key="qmd_replay",
                status_prefix="qmd",
                divergence_prefix="after_reset_vs_qmd",
            )["status"],
            "matches_qmd_replay_only",
        )
        self.assertEqual(
            MODULE.derive_two_row_relation(
                ["beta.md", "zeta.md"],
                ["epsilon.md", "beta.md"],
                ["zeta.md", "epsilon.md"],
                default_row_key="qmd_default",
                replay_row_key="qmd_replay",
                status_prefix="qmd",
                divergence_prefix="after_reset_vs_qmd",
            )["status"],
            "matches_neither_qmd_row",
        )

    def test_derive_newest_local_pair_claim_marks_replay_only_reopen(self) -> None:
        claim = MODULE.derive_newest_local_pair_claim(
            {
                "split": {
                    "order": ["epsilon.md", "beta.md", "zeta.md"],
                    "replay_order": ["beta.md", "epsilon.md", "zeta.md"],
                    "order_vs_smart_query_first_divergence": "none",
                    "replay_vs_smart_query_replay_first_divergence": "#1: epsilon.md != beta.md",
                    "smart_query_order": ["epsilon.md", "beta.md", "zeta.md"],
                    "smart_query_replay_order": ["beta.md", "epsilon.md", "zeta.md"],
                },
                "cache_reset": {
                    "split": {
                        "reset_order": ["epsilon.md", "beta.md", "zeta.md"],
                    }
                },
                "split_bundle_dir": "/tmp/query-expand-side-by-side/1778544605085359624-1432715",
            }
        )

        self.assertEqual(claim["status"], "not_green_on_replay")
        self.assertEqual(claim["local_open_bucket_keys"], ["replay_order"])
        self.assertEqual(claim["local_closed_bucket_keys"], ["default_order", "after_reset_order"])
        self.assertTrue(claim["local_default_exact_match"])
        self.assertEqual(claim["local_default_alignment_status"], "exact_match")
        self.assertEqual(
            claim["local_default_alignment_summary"],
            "smart-query default already exact-matches qmd default on this sibling",
        )
        self.assertFalse(claim["local_replay_exact_match"])
        self.assertEqual(claim["local_replay_alignment_status"], "diverged")
        self.assertEqual(
            claim["local_replay_alignment_summary"],
            "smart-query replay still diverges from qmd replay (#1: epsilon.md != beta.md)",
        )
        self.assertEqual(claim["after_reset_row_relation"], "matches_smart_query_default_only")
        self.assertEqual(
            claim["after_reset_row_relation_summary"],
            "after-reset matches smart-query default only",
        )
        self.assertEqual(
            claim["after_reset_matching_smart_query_rows"],
            ["smart_query_default"],
        )
        self.assertEqual(claim["after_reset_vs_smart_query_default_first_divergence"], "none")
        self.assertEqual(
            claim["after_reset_vs_smart_query_replay_first_divergence"],
            "#1: epsilon.md != beta.md",
        )
        self.assertEqual(claim["after_reset_qmd_row_relation"], "matches_qmd_default_only")
        self.assertEqual(
            claim["after_reset_qmd_row_relation_summary"],
            "qmd after-reset matches qmd default only",
        )
        self.assertEqual(claim["after_reset_matching_qmd_rows"], ["qmd_default"])
        self.assertEqual(claim["after_reset_vs_qmd_default_first_divergence"], "none")
        self.assertEqual(
            claim["after_reset_vs_qmd_replay_first_divergence"],
            "#1: epsilon.md != beta.md",
        )
        self.assertEqual(
            claim["local_qmd_internal_bucket_keys"],
            ["replay_order"],
        )
        self.assertEqual(
            claim["local_qmd_internal_bucket_labels"],
            ["replay order"],
        )
        self.assertEqual(
            claim["local_qmd_internal_shape_summary"],
            "qmd replay diverges from qmd default (#1: epsilon.md != beta.md); qmd after-reset matches qmd default only",
        )
        self.assertEqual(claim["bundle_label"], "1778544605085359624-1432715")

    def test_derive_newest_local_pair_claim_marks_default_and_after_reset_reopen_with_replay_exact(self) -> None:
        claim = MODULE.derive_newest_local_pair_claim(
            {
                "split": {
                    "order": ["zeta.md", "epsilon.md", "beta.md"],
                    "replay_order": ["beta.md", "epsilon.md", "zeta.md"],
                    "order_vs_smart_query_first_divergence": "#1: zeta.md != epsilon.md",
                    "replay_vs_smart_query_replay_first_divergence": "none",
                    "order_vs_replay_first_divergence": "#1: zeta.md != beta.md",
                    "smart_query_order": ["epsilon.md", "beta.md", "zeta.md"],
                    "smart_query_replay_order": ["beta.md", "epsilon.md", "zeta.md"],
                    "query_document_source": "qmd-state-typed-plan",
                    "query_document_signature": ["vec:release audit", "lex:release audit"],
                    "expansion_signature": [
                        "expand:broader-notes+hyde=release audit",
                        "expand:release audit",
                    ],
                },
                "cache_reset": {
                    "split": {
                        "reset_order": ["alpha.md", "delta.md", "gamma.md"],
                    }
                },
            }
        )

        self.assertEqual(claim["status"], "not_green_on_default_and_after_reset")
        self.assertEqual(claim["local_open_bucket_keys"], ["default_order", "after_reset_order"])
        self.assertEqual(claim["local_closed_bucket_keys"], ["replay_order"])
        self.assertFalse(claim["local_default_exact_match"])
        self.assertEqual(claim["local_default_alignment_status"], "diverged")
        self.assertEqual(
            claim["local_default_alignment_summary"],
            "smart-query default still diverges from qmd default (#1: zeta.md != epsilon.md)",
        )
        self.assertTrue(claim["local_replay_exact_match"])
        self.assertEqual(claim["local_replay_alignment_status"], "exact_match")
        self.assertEqual(
            claim["local_replay_alignment_summary"],
            "smart-query replay already exact-matches qmd replay on this sibling",
        )
        self.assertEqual(
            claim["local_qmd_internal_bucket_keys"],
            ["replay_order", "after_reset_order"],
        )
        self.assertEqual(
            claim["local_qmd_internal_shape_summary"],
            "qmd replay diverges from qmd default (#1: zeta.md != beta.md); qmd after-reset matches neither qmd row",
        )
        self.assertEqual(
            claim["after_reset_row_relation_summary"],
            "after-reset matches neither smart-query row",
        )
        self.assertEqual(
            claim["after_reset_qmd_row_relation_summary"],
            "qmd after-reset matches neither qmd row",
        )
        self.assertEqual(claim["query_document_source"], "qmd-state-typed-plan")
        self.assertEqual(
            claim["query_document_signature"],
            ["vec:release audit", "lex:release audit"],
        )
        self.assertEqual(
            claim["expansion_signature"],
            [
                "expand:broader-notes+hyde=release audit",
                "expand:release audit",
            ],
        )
        self.assertEqual(
            claim["query_shape_summary"],
            "source=qmd-state-typed-plan; query_signature=vec:release audit | lex:release audit; expansion_signature=expand:broader-notes+hyde=release audit | expand:release audit",
        )

    def test_derive_newest_local_pair_claim_marks_default_and_replay_reopen(self) -> None:
        claim = MODULE.derive_newest_local_pair_claim(
            {
                "split": {
                    "order": ["beta.md", "epsilon.md", "zeta.md"],
                    "replay_order": ["epsilon.md", "beta.md", "zeta.md"],
                    "order_vs_smart_query_first_divergence": "#1: beta.md != epsilon.md",
                    "replay_vs_smart_query_replay_first_divergence": "#1: epsilon.md != beta.md",
                    "smart_query_order": ["epsilon.md", "beta.md", "zeta.md"],
                    "smart_query_replay_order": ["beta.md", "epsilon.md", "zeta.md"],
                },
                "cache_reset": {
                    "split": {
                        "reset_order": ["epsilon.md", "beta.md", "zeta.md"],
                    }
                },
            }
        )

        self.assertEqual(claim["status"], "not_green_on_default_and_replay")
        self.assertEqual(claim["local_open_bucket_keys"], ["default_order", "replay_order"])
        self.assertEqual(claim["local_closed_bucket_keys"], ["after_reset_order"])
        self.assertEqual(
            claim["local_qmd_internal_bucket_keys"],
            ["replay_order", "after_reset_order"],
        )
        self.assertEqual(
            claim["local_qmd_internal_shape_summary"],
            "qmd replay diverges from qmd default (#1: beta.md != epsilon.md); qmd after-reset matches qmd replay only",
        )

    def test_derive_newest_local_pair_claim_marks_default_replay_and_after_reset_reopen(self) -> None:
        claim = MODULE.derive_newest_local_pair_claim(
            {
                "split": {
                    "order": ["beta.md", "epsilon.md", "zeta.md"],
                    "replay_order": ["epsilon.md", "beta.md", "zeta.md"],
                    "order_vs_smart_query_first_divergence": "#1: beta.md != epsilon.md",
                    "replay_vs_smart_query_replay_first_divergence": "#1: epsilon.md != beta.md",
                    "smart_query_order": ["epsilon.md", "beta.md", "zeta.md"],
                    "smart_query_replay_order": ["beta.md", "epsilon.md", "zeta.md"],
                },
                "cache_reset": {
                    "split": {
                        "reset_order": ["zeta.md", "epsilon.md", "beta.md"],
                    }
                },
            }
        )

        self.assertEqual(claim["status"], "not_green_on_default_and_replay_and_after_reset")
        self.assertEqual(
            claim["local_open_bucket_keys"],
            ["default_order", "replay_order", "after_reset_order"],
        )
        self.assertEqual(claim["local_closed_bucket_keys"], [])
        self.assertEqual(
            claim["local_qmd_internal_bucket_keys"],
            ["replay_order", "after_reset_order"],
        )
        self.assertEqual(
            claim["local_qmd_internal_shape_summary"],
            "qmd replay diverges from qmd default (#1: beta.md != epsilon.md); qmd after-reset matches neither qmd row",
        )

    def test_derive_current_code_honesty_delta_marks_broader_current_code_runtime_only_blockers(self) -> None:
        claim = MODULE.derive_current_code_honesty_delta(
            {
                "carried_drift_bucket_keys": ["default_order", "replay_order", "after_reset_order"],
                "runtime_only_blocking_bucket_keys": ["query_two", "later_query_drift"],
            },
            {
                "runtime_only_blocking_bucket_keys": [
                    "default_order",
                    "replay_order",
                    "after_reset_order",
                    "query_two",
                    "later_query_drift",
                ],
            },
        )

        self.assertEqual(
            claim["status"],
            "current_code_reread_broader_runtime_only_blockers",
        )
        self.assertEqual(
            claim["shared_runtime_only_blocking_bucket_keys"],
            ["query_two", "later_query_drift"],
        )
        self.assertEqual(
            claim["current_code_only_runtime_only_blocking_bucket_keys"],
            ["default_order", "replay_order", "after_reset_order"],
        )
        self.assertEqual(
            claim["authoritative_carried_but_current_code_runtime_only_bucket_keys"],
            ["default_order", "replay_order", "after_reset_order"],
        )

    def test_derive_current_code_honesty_delta_marks_authoritative_carried_overlap_when_runtime_only_sets_match(self) -> None:
        claim = MODULE.derive_current_code_honesty_delta(
            {
                "carried_drift_bucket_keys": [
                    "default_order",
                    "replay_order",
                    "after_reset_order",
                    "query_two",
                    "later_query_drift",
                ],
                "runtime_only_blocking_bucket_keys": [
                    "default_order",
                    "replay_order",
                    "after_reset_order",
                    "query_two",
                    "later_query_drift",
                ],
            },
            {
                "runtime_only_blocking_bucket_keys": [
                    "default_order",
                    "replay_order",
                    "after_reset_order",
                    "query_two",
                    "later_query_drift",
                ],
            },
        )

        self.assertEqual(
            claim["status"],
            "current_code_reread_matches_authoritative_runtime_only_blockers_with_authoritative_carried_overlap",
        )
        self.assertEqual(
            claim["shared_runtime_only_blocking_bucket_keys"],
            ["default_order", "replay_order", "after_reset_order", "query_two", "later_query_drift"],
        )
        self.assertEqual(claim["current_code_only_runtime_only_blocking_bucket_keys"], [])
        self.assertEqual(claim["authoritative_only_runtime_only_blocking_bucket_keys"], [])
        self.assertEqual(
            claim["authoritative_carried_but_current_code_runtime_only_bucket_keys"],
            ["default_order", "replay_order", "after_reset_order", "query_two", "later_query_drift"],
        )


class ResolveHelperTests(unittest.TestCase):
    def test_resolve_test_name_prefers_explicit_then_prior_field_then_prior_command_then_default(self) -> None:
        explicit_test_name = "query_expand_document_broader_query_shaped_corpus_no_rerank_matches_live_qmd_order_and_scores"
        prior_test_name = "query_expand_document_broader_query_shaped_corpus_candidate_limit_matches_live_qmd_order"

        self.assertEqual(
            MODULE.resolve_test_name(
                explicit_test_name,
                prior_family_report={
                    "live_guard_test_name": prior_test_name,
                    "live_guard_command": MODULE.build_live_guard_command(MODULE.DEFAULT_TEST_NAME),
                },
            ),
            (explicit_test_name, "explicit"),
        )
        self.assertEqual(
            MODULE.resolve_test_name(
                None,
                prior_family_report={"live_guard_test_name": prior_test_name},
            ),
            (prior_test_name, "prior_family_report.live_guard_test_name"),
        )
        self.assertEqual(
            MODULE.resolve_test_name(
                None,
                prior_family_report={
                    "live_guard_command": MODULE.build_live_guard_command(prior_test_name),
                },
            ),
            (prior_test_name, "prior_family_report.live_guard_command"),
        )
        self.assertEqual(
            MODULE.resolve_test_name(None, prior_family_report={}),
            (MODULE.DEFAULT_TEST_NAME, "default"),
        )

    def test_resolve_selection_mode_prefers_prior_requested_mode_then_selection_mode_then_default(self) -> None:
        self.assertEqual(
            MODULE.resolve_selection_mode(
                None,
                prior_family_report={"requested_selection_mode": "prefer-command-capture-compatible"},
            ),
            (
                "prefer-command-capture-compatible",
                "prior_family_report.requested_selection_mode",
            ),
        )
        self.assertEqual(
            MODULE.resolve_selection_mode(
                None,
                prior_family_report={"selection_mode": "required-layout"},
            ),
            ("required-layout", "prior_family_report.selection_mode"),
        )
        self.assertEqual(
            MODULE.resolve_selection_mode(None, prior_family_report={}),
            (MODULE.DEFAULT_SELECTION_MODE, "default"),
        )

    def test_resolve_maintained_report_dir_reuses_existing_prior_family_path(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            maintained_report_dir = pathlib.Path(temp_dir) / "maintained"
            maintained_report_dir.mkdir()

            self.assertEqual(
                MODULE.resolve_maintained_report_dir(
                    None,
                    prior_family_report={"maintained_report_dir": str(maintained_report_dir)},
                ),
                (maintained_report_dir.resolve(), "prior_family_report.maintained_report_dir"),
            )

    def test_resolve_split_root_reuses_common_parent_from_prior_selected_bundle_dirs(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            split_root = pathlib.Path(temp_dir) / "split-root"
            bundle_a = split_root / "111"
            bundle_b = split_root / "222"
            bundle_a.mkdir(parents=True)
            bundle_b.mkdir(parents=True)

            self.assertEqual(
                MODULE.resolve_split_root(
                    None,
                    prior_family_report={
                        "selected_bundle_dirs": [str(bundle_a), str(bundle_b)],
                    },
                ),
                (split_root.resolve(), "prior_family_report.selected_bundle_dirs_common_parent"),
            )

    def test_resolve_qmd_dist_root_reuses_existing_prior_family_path(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            qmd_dist_root = pathlib.Path(temp_dir) / "qmd-dist"
            qmd_dist_root.mkdir()

            self.assertEqual(
                MODULE.resolve_qmd_dist_root(
                    None,
                    prior_family_report={"qmd_dist_root": str(qmd_dist_root)},
                ),
                (qmd_dist_root.resolve(), "prior_family_report.qmd_dist_root"),
            )

    def test_resolve_qmd_dist_root_uses_env_qmd_dist_root_when_prior_family_has_no_path(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            qmd_dist_root = pathlib.Path(temp_dir) / "qmd-dist"
            qmd_dist_root.mkdir()
            (qmd_dist_root / "store.js").write_text("// stub\n", encoding="utf-8")
            (qmd_dist_root / "llm.js").write_text("// stub\n", encoding="utf-8")

            with mock.patch.dict(os.environ, {"QMD_DIST_ROOT": str(qmd_dist_root)}, clear=False):
                self.assertEqual(
                    MODULE.resolve_qmd_dist_root(
                        None,
                        prior_family_report={},
                    ),
                    (qmd_dist_root.resolve(), "env:QMD_DIST_ROOT"),
                )

    def test_resolve_maintained_report_dir_raises_when_prior_family_path_is_missing(self) -> None:
        missing_root = pathlib.Path("/tmp/nonexistent-maintained-report-dir-for-refresh-helper")
        with self.assertRaisesRegex(FileNotFoundError, "prior family report recorded maintained_report_dir"):
            MODULE.resolve_maintained_report_dir(
                None,
                prior_family_report={"maintained_report_dir": str(missing_root)},
            )

    def test_resolve_qmd_dist_root_raises_when_prior_family_path_is_missing(self) -> None:
        missing_root = pathlib.Path("/tmp/nonexistent-qmd-dist-root-for-refresh-helper")
        with self.assertRaisesRegex(FileNotFoundError, "prior family report recorded qmd_dist_root"):
            MODULE.resolve_qmd_dist_root(
                None,
                prior_family_report={"qmd_dist_root": str(missing_root)},
            )

    def test_build_missing_prior_family_report_message_includes_recorded_rebuild_command(self) -> None:
        missing_prior = pathlib.Path("/tmp/sq-20260513T0433Z-candidate-limit-live-refresh-family.json")
        with tempfile.TemporaryDirectory() as temp_dir:
            docs_path = pathlib.Path(temp_dir) / "STATUS.md"
            docs_path.write_text(
                "- Rebuild with `python3 scripts/rebuild_query_expand_broader_family_reports.py "
                "1778646876245304719-4143695 /tmp/sq-20260513T0345Z-candidate-limit-live-refresh-family.json "
                "/tmp/sq-20260513T0433Z-candidate-limit-live-refresh --maintained-report-dir "
                "target/probe-artifacts/query-expand-broader/20260424T065009Z-67964 --split-root "
                "target/probe-artifacts/query-expand-side-by-side --selection-mode "
                "require-command-capture-compatible`\n",
                encoding="utf-8",
            )

            message = MODULE.build_missing_prior_family_report_message(missing_prior)
            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", (docs_path,)):
                message = MODULE.build_missing_prior_family_report_message(missing_prior)

        self.assertIn(str(missing_prior), message)
        self.assertIn("recorded recovery command(s)", message)
        self.assertIn("scripts/rebuild_query_expand_broader_family_reports.py", message)
        self.assertIn("/tmp/sq-20260513T0433Z-candidate-limit-live-refresh", message)

    def test_build_missing_prior_family_report_message_includes_nested_recovery_chain(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            missing_prior = root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
            nested_missing_prior = root / "sq-20260513T0345Z-candidate-limit-live-refresh-family.json"
            docs_path = root / "STATUS.md"
            docs_path.write_text(
                "- Rebuild with `python3 scripts/rebuild_query_expand_broader_family_reports.py "
                f"1778646876245304719-4143695 {nested_missing_prior} "
                f"{root / 'sq-20260513T0433Z-candidate-limit-live-refresh'} --selection-mode require-command-capture-compatible`\n"
                "- Refresh with `python3 -m py_compile scripts/refresh_query_expand_broader_family_from_live_guard.py "
                "tests/test_refresh_query_expand_broader_family_from_live_guard.py && python3 "
                "scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{root / 'sq-20260513T0205Z-candidate-limit-live-refresh-family.json'} "
                f"{root / 'sq-20260513T0345Z-candidate-limit-live-refresh'} --selection-mode require-command-capture-compatible`\n",
                encoding="utf-8",
            )

            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", (docs_path,)):
                message = MODULE.build_missing_prior_family_report_message(missing_prior)

        self.assertIn(str(missing_prior), message)
        self.assertIn("recorded recovery chain still depends on additional missing prior family report(s)", message)
        self.assertIn(str(nested_missing_prior), message)
        self.assertIn("scripts/refresh_query_expand_broader_family_from_live_guard.py", message)

    def test_build_missing_prior_family_report_message_includes_inferred_local_rebuild_command(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            split_root = root / "split-root"
            split_root.mkdir()
            candidate_bundle = split_root / "1778598292296957676-2861978"
            candidate_bundle.mkdir()
            candidate_mtime = datetime.datetime(2026, 5, 12, 15, 4, tzinfo=datetime.timezone.utc).timestamp()
            os.utime(candidate_bundle, (candidate_mtime, candidate_mtime))

            missing_prior = root / "sq-20260512T1451Z-candidate-limit-live-refresh-family.json"
            docs_path = root / "STATUS.md"
            docs_path.write_text(
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{root / 'sq-20260512T1319Z-candidate-limit-live-refresh-bundle-summary-family.json'} "
                f"{root / 'sq-20260512T1439Z-candidate-limit-live-refresh'} --selection-mode require-command-capture-compatible`\n"
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{missing_prior} {root / 'sq-20260512T1616Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n",
                encoding="utf-8",
            )

            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", (docs_path,)):
                with mock.patch.object(MODULE, "DEFAULT_SPLIT_ROOT", split_root):
                    message = MODULE.build_missing_prior_family_report_message(missing_prior)

        self.assertIn("inferred local rebuild command(s)", message)
        self.assertIn("1778598292296957676-2861978", message)
        self.assertIn(str(root / "sq-20260512T1439Z-candidate-limit-live-refresh-family.json"), message)
        self.assertIn(str(root / "sq-20260512T1451Z-candidate-limit-live-refresh"), message)

    def test_build_missing_prior_family_report_message_infers_local_rebuild_commands_for_same_timestamp_bundle_summary_gap(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            split_root = root / "split-root"
            split_root.mkdir()
            for name, hour, minute in (
                ("1778588998094267579-2616989", 12, 29),
                ("1778592173364283311-2700815", 13, 22),
            ):
                candidate_bundle = split_root / name
                candidate_bundle.mkdir()
                candidate_mtime = datetime.datetime(2026, 5, 12, hour, minute, tzinfo=datetime.timezone.utc).timestamp()
                os.utime(candidate_bundle, (candidate_mtime, candidate_mtime))

            missing_prior = root / "sq-20260512T1319Z-candidate-limit-live-refresh-family.json"
            docs_path = root / "STATUS.md"
            docs_path.write_text(
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{root / 'sq-20260512T0945Z-candidate-limit-live-refresh-family.json'} "
                f"{root / 'sq-20260512T1145Z-candidate-limit-live-refresh'} --selection-mode require-command-capture-compatible`\n"
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{root / 'sq-20260512T1145Z-candidate-limit-live-refresh-family.json'} "
                f"{root / 'sq-20260512T1319Z-candidate-limit-live-refresh-bundle-summary'} --selection-mode require-command-capture-compatible`\n"
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{root / 'sq-20260512T1319Z-candidate-limit-live-refresh-bundle-summary-family.json'} "
                f"{root / 'sq-20260512T1439Z-candidate-limit-live-refresh'} --selection-mode require-command-capture-compatible`\n",
                encoding="utf-8",
            )

            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", (docs_path,)):
                with mock.patch.object(MODULE, "DEFAULT_SPLIT_ROOT", split_root):
                    message = MODULE.build_missing_prior_family_report_message(missing_prior)

        self.assertIn("inferred local rebuild command(s)", message)
        self.assertIn("1778592173364283311-2700815", message)
        self.assertIn(str(root / "sq-20260512T1145Z-candidate-limit-live-refresh-family.json"), message)

    def test_build_missing_prior_family_recovery_plan_orders_steps_from_earliest_dependency(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            existing_prior = root / "sq-20260513T0205Z-candidate-limit-live-refresh-family.json"
            existing_prior.write_text("{}\n", encoding="utf-8")
            nested_missing_prior = root / "sq-20260513T0345Z-candidate-limit-live-refresh-family.json"
            missing_prior = root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
            docs_path = root / "STATUS.md"
            docs_path.write_text(
                "- Rebuild with `python3 scripts/rebuild_query_expand_broader_family_reports.py "
                f"1778646876245304719-4143695 {nested_missing_prior} "
                f"{root / 'sq-20260513T0433Z-candidate-limit-live-refresh'} --selection-mode require-command-capture-compatible`\n"
                "- Refresh with `python3 -m py_compile scripts/refresh_query_expand_broader_family_from_live_guard.py "
                "tests/test_refresh_query_expand_broader_family_from_live_guard.py && python3 "
                "scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{existing_prior} {root / 'sq-20260513T0345Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n",
                encoding="utf-8",
            )

            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", (docs_path,)):
                plan = MODULE.build_missing_prior_family_recovery_plan(missing_prior)

        self.assertEqual(
            [step["target_family_report_json"] for step in plan],
            [
                str(nested_missing_prior.resolve()),
                str(missing_prior.resolve()),
            ],
        )
        self.assertIn(
            "python3 -m py_compile scripts/refresh_query_expand_broader_family_from_live_guard.py",
            plan[0]["command"],
        )
        self.assertIn(
            "scripts/rebuild_query_expand_broader_family_reports.py",
            plan[1]["command"],
        )

    def test_build_missing_prior_family_recovery_plan_raises_for_unrecorded_root_dependency(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            missing_prior = root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
            nested_missing_prior = root / "sq-20260513T0345Z-candidate-limit-live-refresh-family.json"
            docs_path = root / "STATUS.md"
            docs_path.write_text(
                "- Rebuild with `python3 scripts/rebuild_query_expand_broader_family_reports.py "
                f"1778646876245304719-4143695 {nested_missing_prior} "
                f"{root / 'sq-20260513T0433Z-candidate-limit-live-refresh'} --selection-mode require-command-capture-compatible`\n",
                encoding="utf-8",
            )

            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", (docs_path,)):
                with self.assertRaisesRegex(FileNotFoundError, str(nested_missing_prior.resolve())):
                    MODULE.build_missing_prior_family_recovery_plan(missing_prior)

    def test_build_missing_prior_family_recovery_plan_uses_single_inferred_local_rebuild_step(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            split_root = root / "split-root"
            split_root.mkdir()
            candidate_bundle = split_root / "1778598292296957676-2861978"
            candidate_bundle.mkdir()
            candidate_mtime = datetime.datetime(2026, 5, 12, 15, 4, tzinfo=datetime.timezone.utc).timestamp()
            os.utime(candidate_bundle, (candidate_mtime, candidate_mtime))

            existing_prior = root / "sq-20260512T1319Z-candidate-limit-live-refresh-bundle-summary-family.json"
            existing_prior.write_text("{}\n", encoding="utf-8")
            missing_1439 = root / "sq-20260512T1439Z-candidate-limit-live-refresh-family.json"
            missing_1451 = root / "sq-20260512T1451Z-candidate-limit-live-refresh-family.json"
            missing_1616 = root / "sq-20260512T1616Z-candidate-limit-live-refresh-family.json"
            docs_path = root / "STATUS.md"
            docs_path.write_text(
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{existing_prior} {root / 'sq-20260512T1439Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n"
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{missing_1451} {root / 'sq-20260512T1616Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n",
                encoding="utf-8",
            )

            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", (docs_path,)):
                with mock.patch.object(MODULE, "DEFAULT_SPLIT_ROOT", split_root):
                    plan = MODULE.build_missing_prior_family_recovery_plan(missing_1616)

        self.assertEqual(
            [step["target_family_report_json"] for step in plan],
            [
                str(missing_1439.resolve()),
                str(missing_1451.resolve()),
                str(missing_1616.resolve()),
            ],
        )
        self.assertEqual(plan[1]["source"], "inferred_local_split_bundle")
        self.assertIn("1778598292296957676-2861978", plan[1]["command"])

    def test_build_missing_prior_family_recovery_plan_raises_for_ambiguous_inferred_local_root(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            split_root = root / "split-root"
            split_root.mkdir()
            for name, minute in (("1778598000000000000-1111111", 2), ("1778598292296957676-2861978", 4)):
                candidate_bundle = split_root / name
                candidate_bundle.mkdir()
                candidate_mtime = datetime.datetime(2026, 5, 12, 15, minute, tzinfo=datetime.timezone.utc).timestamp()
                os.utime(candidate_bundle, (candidate_mtime, candidate_mtime))

            missing_prior = root / "sq-20260512T1451Z-candidate-limit-live-refresh-family.json"
            docs_path = root / "STATUS.md"
            docs_path.write_text(
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{root / 'sq-20260512T1319Z-candidate-limit-live-refresh-bundle-summary-family.json'} "
                f"{root / 'sq-20260512T1439Z-candidate-limit-live-refresh'} --selection-mode require-command-capture-compatible`\n"
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{missing_prior} {root / 'sq-20260512T1616Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n",
                encoding="utf-8",
            )

            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", (docs_path,)):
                with mock.patch.object(MODULE, "DEFAULT_SPLIT_ROOT", split_root):
                    with self.assertRaisesRegex(FileNotFoundError, "inferred local rebuild command"):
                        MODULE.build_missing_prior_family_recovery_plan(missing_prior)

    def test_build_missing_prior_family_recovery_plan_reports_deeper_ambiguous_blocker_beyond_max_depth(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            split_root = root / "split-root"
            split_root.mkdir()
            for name, minute in (("1778598000000000000-1111111", 2), ("1778598292296957676-2861978", 4)):
                candidate_bundle = split_root / name
                candidate_bundle.mkdir()
                candidate_mtime = datetime.datetime(2026, 5, 12, 15, minute, tzinfo=datetime.timezone.utc).timestamp()
                os.utime(candidate_bundle, (candidate_mtime, candidate_mtime))

            missing_prior = root / "sq-20260512T1451Z-candidate-limit-live-refresh-family.json"
            missing_later = root / "sq-20260512T1616Z-candidate-limit-live-refresh-family.json"
            docs_path = root / "STATUS.md"
            docs_path.write_text(
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{root / 'sq-20260512T1319Z-candidate-limit-live-refresh-bundle-summary-family.json'} "
                f"{root / 'sq-20260512T1439Z-candidate-limit-live-refresh'} --selection-mode require-command-capture-compatible`\n"
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{missing_prior} {root / 'sq-20260512T1616Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n",
                encoding="utf-8",
            )

            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", (docs_path,)):
                with mock.patch.object(MODULE, "DEFAULT_SPLIT_ROOT", split_root):
                    with self.assertRaisesRegex(FileNotFoundError, "configured max depth") as exc:
                        MODULE.build_missing_prior_family_recovery_plan(missing_later, max_depth=1)

        self.assertIn(str(missing_prior.resolve()), str(exc.exception))
        self.assertIn("--restore-missing-prior-family-chain-max-depth 2", str(exc.exception))

    def test_build_missing_prior_family_recovery_plan_reports_required_depth_for_existing_root_beyond_max_depth(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            existing_prior = root / "sq-20260512T1319Z-candidate-limit-live-refresh-bundle-summary-family.json"
            existing_prior.write_text("{}\n", encoding="utf-8")
            missing_prior = root / "sq-20260512T1439Z-candidate-limit-live-refresh-family.json"
            missing_later = root / "sq-20260512T1616Z-candidate-limit-live-refresh-family.json"
            docs_path = root / "STATUS.md"
            docs_path.write_text(
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{existing_prior} {root / 'sq-20260512T1439Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n"
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{missing_prior} {root / 'sq-20260512T1616Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n",
                encoding="utf-8",
            )

            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", (docs_path,)):
                with self.assertRaisesRegex(RuntimeError, "configured max depth") as exc:
                    MODULE.build_missing_prior_family_recovery_plan(missing_later, max_depth=1)

        self.assertIn(str(existing_prior.resolve()), str(exc.exception))
        self.assertIn("--restore-missing-prior-family-chain-max-depth 2", str(exc.exception))

    def test_build_missing_prior_family_dependency_chain_lines_marks_truncation_when_depth_cap_hides_more_steps(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            existing_prior = root / "sq-20260512T1319Z-candidate-limit-live-refresh-bundle-summary-family.json"
            existing_prior.write_text("{}\n", encoding="utf-8")
            missing_prior = root / "sq-20260512T1439Z-candidate-limit-live-refresh-family.json"
            missing_later = root / "sq-20260512T1616Z-candidate-limit-live-refresh-family.json"
            docs_path = root / "STATUS.md"
            docs_path.write_text(
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{existing_prior} {root / 'sq-20260512T1439Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n"
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{missing_prior} {root / 'sq-20260512T1616Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n",
                encoding="utf-8",
            )

            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", (docs_path,)):
                dependency_chain_lines = MODULE.build_missing_prior_family_dependency_chain_lines(
                    missing_later,
                    max_depth=1,
                )

        self.assertEqual(len(dependency_chain_lines), 2)
        self.assertIn(str(missing_prior.resolve()), dependency_chain_lines[0])
        self.assertEqual(
            dependency_chain_lines[1],
            "  - ... dependency chain truncated after 1 recorded step(s); continue inspecting from "
            f"{missing_prior.resolve()}",
        )

    def test_append_dependency_chain_truncation_note_adds_only_missing_truncation_fact(self) -> None:
        error_message = "missing prior family recovery plan exhausted the configured max depth"
        truncation_line = (
            "  - ... dependency chain truncated after 6 recorded step(s); continue inspecting from "
            "/tmp/sq-20260512T1809Z-candidate-limit-live-refresh-family.json"
        )

        augmented_error_message = MODULE.append_dependency_chain_truncation_note(
            error_message,
            ["  - /tmp/sq-20260513T0345Z-candidate-limit-live-refresh-family.json", truncation_line],
        )

        self.assertEqual(
            augmented_error_message,
            f"{error_message}\n"
            "recorded recovery chain still depends on additional missing prior family report(s):\n"
            f"{truncation_line}",
        )
        self.assertEqual(
            MODULE.append_dependency_chain_truncation_note(
                augmented_error_message,
                [truncation_line],
            ),
            augmented_error_message,
        )

    def test_inspect_missing_prior_family_recovery_progress_reports_partial_chain_and_terminal_blocker(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            split_root = root / "split-root"
            split_root.mkdir()
            for name, minute in (("1778598000000000000-1111111", 2), ("1778598292296957676-2861978", 4)):
                candidate_bundle = split_root / name
                candidate_bundle.mkdir()
                candidate_mtime = datetime.datetime(2026, 5, 12, 15, minute, tzinfo=datetime.timezone.utc).timestamp()
                os.utime(candidate_bundle, (candidate_mtime, candidate_mtime))

            existing_prior = root / "sq-20260512T1319Z-candidate-limit-live-refresh-bundle-summary-family.json"
            existing_prior.write_text("{}\n", encoding="utf-8")
            missing_prior = root / "sq-20260512T1451Z-candidate-limit-live-refresh-family.json"
            missing_later = root / "sq-20260512T1616Z-candidate-limit-live-refresh-family.json"
            docs_path = root / "STATUS.md"
            docs_path.write_text(
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{existing_prior} {root / 'sq-20260512T1439Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n"
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{missing_prior} {root / 'sq-20260512T1616Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n",
                encoding="utf-8",
            )

            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", (docs_path,)):
                with mock.patch.object(MODULE, "DEFAULT_SPLIT_ROOT", split_root):
                    inspection = MODULE.inspect_missing_prior_family_recovery_progress(missing_later, max_depth=1)

        self.assertEqual(inspection["status"], "depth_exhausted")
        self.assertEqual(inspection["required_depth"], 2)
        self.assertEqual(
            [step["target_family_report_json"] for step in inspection["recovery_plan_steps"]],
            [str(missing_later.resolve())],
        )
        self.assertEqual(inspection["terminal_state"]["status"], "blocked")
        self.assertEqual(
            inspection["terminal_state"]["report_json"],
            str(missing_prior.resolve()),
        )
        self.assertIn("1778598000000000000-1111111", inspection["terminal_state"]["error_message"])
        self.assertIn("1778598292296957676-2861978", inspection["terminal_state"]["error_message"])

    def test_annotate_recovery_progress_carries_terminal_state_aliases(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            split_root = root / "split-root"
            split_root.mkdir()
            for name, minute in (("1778598000000000000-1111111", 2), ("1778598292296957676-2861978", 4)):
                candidate_bundle = split_root / name
                candidate_bundle.mkdir()
                candidate_mtime = datetime.datetime(2026, 5, 12, 15, minute, tzinfo=datetime.timezone.utc).timestamp()
                os.utime(candidate_bundle, (candidate_mtime, candidate_mtime))

            existing_prior = root / "sq-20260512T1319Z-candidate-limit-live-refresh-bundle-summary-family.json"
            existing_prior.write_text("{}\n", encoding="utf-8")
            missing_prior = root / "sq-20260512T1451Z-candidate-limit-live-refresh-family.json"
            missing_later = root / "sq-20260512T1616Z-candidate-limit-live-refresh-family.json"
            docs_path = root / "STATUS.md"
            docs_path.write_text(
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{existing_prior} {root / 'sq-20260512T1439Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n"
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{missing_prior} {root / 'sq-20260512T1616Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n",
                encoding="utf-8",
            )

            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", (docs_path,)):
                with mock.patch.object(MODULE, "DEFAULT_SPLIT_ROOT", split_root):
                    inspection = MODULE.inspect_missing_prior_family_recovery_progress(missing_later, max_depth=1)
                    annotated_progress = MODULE.annotate_recovery_progress(inspection)

        self.assertEqual(annotated_progress["terminal_status"], "blocked")
        self.assertEqual(
            annotated_progress["terminal_report_json"],
            str(missing_prior.resolve()),
        )
        self.assertEqual(
            annotated_progress["terminal_blocked_report_json"],
            str(missing_prior.resolve()),
        )
        self.assertEqual(annotated_progress["terminal_iterations"], 1)
        self.assertIn(
            "1778598000000000000-1111111",
            annotated_progress["terminal_error_message"],
        )

    def test_build_missing_prior_family_recovery_diagnostics_includes_terminal_blocked_report_diagnostics(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            split_root = root / "split-root"
            split_root.mkdir()
            for name, minute in (("1778598000000000000-1111111", 2), ("1778598292296957676-2861978", 4)):
                candidate_bundle = split_root / name
                candidate_bundle.mkdir()
                candidate_mtime = datetime.datetime(2026, 5, 12, 15, minute, tzinfo=datetime.timezone.utc).timestamp()
                os.utime(candidate_bundle, (candidate_mtime, candidate_mtime))

            existing_prior = root / "sq-20260512T1319Z-candidate-limit-live-refresh-bundle-summary-family.json"
            existing_prior.write_text("{}\n", encoding="utf-8")
            missing_prior = root / "sq-20260512T1451Z-candidate-limit-live-refresh-family.json"
            missing_later = root / "sq-20260512T1616Z-candidate-limit-live-refresh-family.json"
            docs_path = root / "STATUS.md"
            docs_path.write_text(
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{existing_prior} {root / 'sq-20260512T1439Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n"
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{missing_prior} {root / 'sq-20260512T1616Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n",
                encoding="utf-8",
            )

            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", (docs_path,)):
                with mock.patch.object(MODULE, "DEFAULT_SPLIT_ROOT", split_root):
                    diagnostics = MODULE.build_missing_prior_family_recovery_diagnostics(
                        missing_later,
                        max_depth=1,
                    )

        self.assertEqual(diagnostics["inspection"]["status"], "depth_exhausted")
        terminal_state = diagnostics["inspection"]["terminal_state"]
        self.assertEqual(terminal_state["status"], "blocked")
        self.assertEqual(terminal_state["report_json"], str(missing_prior.resolve()))
        blocked_report_diagnostics = terminal_state["blocked_report_diagnostics"]
        self.assertEqual(
            blocked_report_diagnostics["missing_prior_family_report_json"],
            str(missing_prior.resolve()),
        )
        self.assertEqual(blocked_report_diagnostics["recovery_command_candidate_count"], 2)
        self.assertEqual(blocked_report_diagnostics["recorded_recovery_command_count"], 0)
        self.assertEqual(blocked_report_diagnostics["inferred_local_rebuild_command_count"], 2)
        self.assertEqual(blocked_report_diagnostics["dependency_chain_lines"], [])
        self.assertIn(
            "1778598000000000000-1111111",
            blocked_report_diagnostics["inferred_local_rebuild_commands"][0],
        )
        self.assertIn(
            "1778598292296957676-2861978",
            blocked_report_diagnostics["inferred_local_rebuild_commands"][1],
        )

    def test_build_missing_prior_family_recovery_diagnostics_carries_selected_progress(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            missing_root = root / "sq-20260512T1025Z-candidate-limit-live-refresh-family.json"
            missing_prior = root / "sq-20260512T1115Z-candidate-limit-live-refresh-family.json"
            missing_later = root / "sq-20260512T1616Z-candidate-limit-live-refresh-family.json"
            docs_path = root / "STATUS.md"
            docs_path.write_text(
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{missing_root} {root / 'sq-20260512T1115Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n"
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{missing_prior} {root / 'sq-20260512T1616Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n",
                encoding="utf-8",
            )

            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", (docs_path,)):
                diagnostics = MODULE.build_missing_prior_family_recovery_diagnostics(
                    missing_later,
                    max_depth=1,
                )

        self.assertEqual(diagnostics["inspection"]["status"], "depth_exhausted")
        selected_recovery_step = diagnostics["selected_recovery_step"]
        self.assertEqual(
            selected_recovery_step["prior_family_report_json"],
            str(missing_prior.resolve()),
        )
        selected_recovery_progress = diagnostics["selected_recovery_progress"]
        self.assertEqual(selected_recovery_progress["status"], "blocked")
        self.assertEqual(
            selected_recovery_progress["blocked_report_json"],
            str(missing_root.resolve()),
        )
        self.assertEqual(
            selected_recovery_progress["recovery_report_json_chain"],
            [
                str(missing_root.resolve()),
                str(missing_prior.resolve()),
                str(missing_later.resolve()),
            ],
        )
        self.assertEqual(selected_recovery_progress["recovery_plan_step_count"], 2)
        self.assertEqual(
            [step["target_family_report_json"] for step in selected_recovery_progress["recovery_plan_steps"]],
            [
                str(missing_prior.resolve()),
                str(missing_later.resolve()),
            ],
        )
        self.assertEqual(
            selected_recovery_progress["recovery_plan_commands"],
            [
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{missing_root} {root / 'sq-20260512T1115Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible",
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{missing_prior} {root / 'sq-20260512T1616Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible",
            ],
        )
        self.assertEqual(
            selected_recovery_progress["recovery_plan_step_source_counts"],
            {"recorded": 2},
        )
        self.assertEqual(
            selected_recovery_progress["recovery_plan_recorded_target_family_report_jsons"],
            [
                str(missing_prior.resolve()),
                str(missing_later.resolve()),
            ],
        )
        self.assertEqual(
            selected_recovery_progress["recovery_plan_inferred_target_family_report_jsons"],
            [],
        )
        self.assertIn(
            str(missing_later.resolve()),
            selected_recovery_progress["recovery_report_json_chain_summary"],
        )
        self.assertIn(
            str(missing_root.resolve()),
            selected_recovery_progress["error_message"],
        )

    def test_collect_recorded_recovery_command_records_ignores_inferred_summary_commands(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            recorded_prior = root / "sq-20260512T1025Z-candidate-limit-live-refresh-family.json"
            recorded_output = root / "sq-20260512T1115Z-candidate-limit-live-refresh"
            inferred_prior = root / "sq-20260512T0945Z-candidate-limit-live-refresh-family.json"
            inferred_output = root / "sq-20260512T1025Z-candidate-limit-live-refresh"
            summary_path = root / "sq-20260526T1230Z-candidate-limit-live-refresh-next68-live-guard-summary.json"
            summary_path.write_text(
                json.dumps(
                    {
                        "prior_family_recovery_diagnostics": {
                            "recorded_recovery_commands": [
                                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                                f"{recorded_prior} {recorded_output} --selection-mode require-command-capture-compatible"
                            ],
                            "selected_recovery_progress": {
                                "recovery_plan_steps": [
                                    {
                                        "command": "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                                        f"{recorded_prior} {recorded_output} --selection-mode require-command-capture-compatible",
                                        "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                                        "prior_family_report_json": str(recorded_prior),
                                        "output_prefix": str(recorded_output),
                                        "target_family_report_json": str(
                                            recorded_output.with_name(recorded_output.name + "-family.json")
                                        ),
                                        "source": "recorded",
                                    },
                                    {
                                        "command": "python3 scripts/rebuild_query_expand_broader_family_reports.py "
                                        f"1778584694994395389-2502563 {inferred_prior} {inferred_output} "
                                        "--selection-mode require-command-capture-compatible",
                                        "helper_name": "scripts/rebuild_query_expand_broader_family_reports.py",
                                        "prior_family_report_json": str(inferred_prior),
                                        "output_prefix": str(inferred_output),
                                        "target_family_report_json": str(
                                            inferred_output.with_name(inferred_output.name + "-family.json")
                                        ),
                                        "source": "inferred_local_split_bundle",
                                    },
                                ]
                            },
                            "inferred_local_rebuild_commands": [
                                "python3 scripts/rebuild_query_expand_broader_family_reports.py "
                                f"1778584694994395389-2502563 {inferred_prior} {inferred_output} "
                                "--selection-mode require-command-capture-compatible"
                            ],
                        },
                        "prior_family_recovery_error": "inferred local rebuild command(s): python3 "
                        "scripts/rebuild_query_expand_broader_family_reports.py "
                        f"1778584694994395389-2502563 {inferred_prior} {inferred_output} "
                        "--selection-mode require-command-capture-compatible",
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

            records = MODULE.collect_recorded_recovery_command_records(search_paths=(summary_path,))

        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["prior_family_report_json"], str(recorded_prior.resolve()))
        self.assertEqual(records[0]["output_prefix"], str(recorded_output.resolve()))
        self.assertEqual(records[0]["search_path"], str(summary_path.resolve()))

    def test_collect_recorded_recovery_command_records_deduplicates_wrapped_narrative_mentions(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_report = root / "sq-20260513T0345Z-candidate-limit-live-refresh-family.json"
            output_prefix = root / "sq-20260513T0433Z-candidate-limit-live-refresh"
            command = (
                "python3 scripts/rebuild_query_expand_broader_family_reports.py "
                f"1778646876245304719-4143695 {prior_report} {output_prefix} "
                "--selection-mode require-command-capture-compatible"
            )
            docs_path = root / "TODO_PRIORITIZED.md"
            docs_path.write_text(
                "\n".join(
                    [
                        f"- Rebuilt the authoritative artifacts with `{command}`; the family report stays current.",
                        f"`{command}`",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            records = MODULE.collect_recorded_recovery_command_records(search_paths=(docs_path,))

        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["command"], command)
        self.assertEqual(records[0]["prior_family_report_json"], str(prior_report.resolve()))
        self.assertEqual(records[0]["output_prefix"], str(output_prefix.resolve()))

    def test_collect_recorded_recovery_command_records_reuses_cached_file_parse_until_mtime_changes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            first_prior = root / "sq-20260513T0345Z-candidate-limit-live-refresh-family.json"
            first_output = root / "sq-20260513T0433Z-candidate-limit-live-refresh"
            first_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{first_prior} {first_output} --selection-mode require-command-capture-compatible"
            )
            docs_path = root / "STATUS.md"
            docs_path.write_text(f"- Refresh with `{first_command}`\n", encoding="utf-8")

            original_read_text = pathlib.Path.read_text
            read_count = 0

            def counting_read_text(
                path_self: pathlib.Path,
                *args: object,
                **kwargs: object,
            ) -> str:
                nonlocal read_count
                if path_self.resolve(strict=False) == docs_path.resolve(strict=False):
                    read_count += 1
                return original_read_text(path_self, *args, **kwargs)

            with mock.patch.object(
                pathlib.Path,
                "read_text",
                autospec=True,
                side_effect=counting_read_text,
            ):
                first_records = MODULE.collect_recorded_recovery_command_records(search_paths=(docs_path,))
                second_records = MODULE.collect_recorded_recovery_command_records(search_paths=(docs_path,))

            self.assertEqual(read_count, 1)
            self.assertEqual(second_records, first_records)
            self.assertEqual(first_records[0]["command"], first_command)

            second_prior = root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
            second_output = root / "sq-20260513T0505Z-candidate-limit-live-refresh"
            second_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{second_prior} {second_output} --selection-mode require-command-capture-compatible"
            )
            docs_path.write_text(
                f"- Refresh with `{first_command}`\n- Refresh with `{second_command}`\n",
                encoding="utf-8",
            )

            with mock.patch.object(
                pathlib.Path,
                "read_text",
                autospec=True,
                side_effect=counting_read_text,
            ):
                refreshed_records = MODULE.collect_recorded_recovery_command_records(search_paths=(docs_path,))

        self.assertEqual(read_count, 2)
        self.assertEqual(len(refreshed_records), 2)
        self.assertEqual(refreshed_records[1]["command"], second_command)
        self.assertEqual(
            refreshed_records[1]["output_prefix"],
            str(second_output.resolve()),
        )

    def test_collect_recorded_recovery_command_records_reads_first_manual_intervention_summary_commands(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            first_prior = root / "sq-20260511T1354Z-live-refresh-family.json"
            first_output = root / "sq-20260512T1025Z-candidate-limit-live-refresh"
            second_prior = root / "sq-20260512T1025Z-candidate-limit-live-refresh-family.json"
            second_output = root / "sq-20260513T0433Z-candidate-limit-live-refresh"
            first_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{first_prior} {first_output} --selection-mode require-command-capture-compatible"
            )
            second_command = (
                "python3 scripts/rebuild_query_expand_broader_family_reports.py "
                f"1778646876245304719-4143695 {second_prior} {second_output} "
                "--selection-mode require-command-capture-compatible"
            )
            checkpoint_path = root / "sq-20260528T0447Z-candidate-limit-live-refresh-next111-live-guard-first-manual-intervention.json"
            checkpoint_path.write_text(
                json.dumps(
                    {
                        "summary_json_path": str(
                            root
                            / "sq-20260528T0447Z-candidate-limit-live-refresh-next111-live-guard-summary.json"
                        ),
                        "requested_prior_family_report_json": str(second_prior),
                        "checkpoint_status": "manual_choice_required",
                        "executable_commands": [first_command, second_command],
                        "step_handoffs": [
                            {"step_index": 1, "command": first_command},
                            {"step_index": 2, "command": second_command},
                        ],
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

            records = MODULE.collect_recorded_recovery_command_records(search_paths=(checkpoint_path,))

        self.assertEqual(len(records), 2)
        self.assertEqual(records[0]["prior_family_report_json"], str(first_prior.resolve()))
        self.assertEqual(records[0]["output_prefix"], str(first_output.resolve()))
        self.assertEqual(records[1]["prior_family_report_json"], str(second_prior.resolve()))
        self.assertEqual(records[1]["output_prefix"], str(second_output.resolve()))
        self.assertNotIn("bundle_label", records[0])
        self.assertEqual(records[1]["bundle_label"], "1778646876245304719-4143695")
        self.assertEqual(records[0]["search_path"], str(checkpoint_path.resolve()))
        self.assertEqual(records[1]["search_path"], str(checkpoint_path.resolve()))

    def test_collect_recorded_recovery_command_records_reads_summary_root_recovery_command_arrays(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            refresh_prior = root / "sq-20260511T1354Z-live-refresh-family.json"
            refresh_output = root / "sq-20260511T1405Z-live-refresh"
            rebuild_prior = root / "sq-20260513T0345Z-candidate-limit-live-refresh-family.json"
            rebuild_output = root / "sq-20260513T0433Z-candidate-limit-live-refresh"
            refresh_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{refresh_prior} {refresh_output} --selection-mode require-command-capture-compatible"
            )
            rebuild_command = (
                "python3 scripts/rebuild_query_expand_broader_family_reports.py "
                f"1778646876245304719-4143695 {rebuild_prior} {rebuild_output} "
                "--selection-mode require-command-capture-compatible"
            )
            summary_path = root / "sq-20260528T1407Z-candidate-limit-live-refresh-next114-live-guard-summary.json"
            summary_path.write_text(
                json.dumps(
                    {
                        "prior_family_recovery_commands": [refresh_command],
                        "prior_family_recovery_reconstruction_executable_commands": [rebuild_command],
                        "prior_family_recovery_blocked_report_recorded_recovery_commands": [refresh_command],
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

            records = MODULE.collect_recorded_recovery_command_records(search_paths=(summary_path,))

        self.assertEqual(len(records), 2)
        self.assertEqual(records[0]["command"], refresh_command)
        self.assertEqual(records[0]["prior_family_report_json"], str(refresh_prior.resolve()))
        self.assertEqual(records[0]["output_prefix"], str(refresh_output.resolve()))
        self.assertEqual(records[0]["source_path"], str(summary_path.resolve()))
        self.assertEqual(records[1]["command"], rebuild_command)
        self.assertEqual(records[1]["prior_family_report_json"], str(rebuild_prior.resolve()))
        self.assertEqual(records[1]["output_prefix"], str(rebuild_output.resolve()))
        self.assertEqual(records[1]["source_path"], str(summary_path.resolve()))

    def test_collect_recorded_recovery_command_records_reads_summary_record_provenance_entries(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_report = root / "sq-20260511T1354Z-live-refresh-family.json"
            output_prefix = root / "sq-20260511T1405Z-live-refresh"
            recovery_path = root / "sq-20260528T1945Z-candidate-limit-live-refresh-next117-live-guard-recovery.md"
            command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{prior_report} {output_prefix} --selection-mode require-command-capture-compatible"
            )
            summary_path = root / "sq-20260528T1945Z-candidate-limit-live-refresh-next117-live-guard-summary.json"
            summary_path.write_text(
                json.dumps(
                    {
                        "prior_family_recovery_blocked_report_recorded_recovery_command_records": [
                            {
                                "command": command,
                                "source": "recorded",
                                "source_path": str(recovery_path),
                            }
                        ]
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

            records = MODULE.collect_recorded_recovery_command_records(search_paths=(summary_path,))

        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["command"], command)
        self.assertEqual(records[0]["prior_family_report_json"], str(prior_report.resolve()))
        self.assertEqual(records[0]["output_prefix"], str(output_prefix.resolve()))
        self.assertEqual(records[0]["search_path"], str(summary_path.resolve()))
        self.assertEqual(records[0]["source_path"], str(recovery_path.resolve()))

    def test_collect_recorded_recovery_command_records_reads_summary_root_first_manual_handoff_fields(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            first_prior = root / "sq-20260511T1354Z-live-refresh-family.json"
            first_output = root / "sq-20260511T1405Z-live-refresh"
            second_prior = root / "sq-20260513T0345Z-candidate-limit-live-refresh-family.json"
            second_output = root / "sq-20260513T0433Z-candidate-limit-live-refresh"
            first_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{first_prior} {first_output} --selection-mode require-command-capture-compatible"
            )
            second_command = (
                "python3 scripts/rebuild_query_expand_broader_family_reports.py "
                f"1778646876245304719-4143695 {second_prior} {second_output} "
                "--selection-mode require-command-capture-compatible"
            )
            summary_path = root / "sq-20260528T1407Z-candidate-limit-live-refresh-next114-live-guard-summary.json"
            summary_path.write_text(
                json.dumps(
                    {
                        "prior_family_recovery_reconstruction_first_manual_intervention_segment_index": 1,
                        "prior_family_recovery_reconstruction_first_manual_intervention_source": "prior_family_recovery",
                        "prior_family_recovery_reconstruction_first_manual_intervention_status": "blocked",
                        "prior_family_recovery_reconstruction_first_manual_intervention_executable_commands": [
                            first_command,
                            second_command,
                        ],
                        "prior_family_recovery_reconstruction_first_manual_intervention_step_handoffs": [
                            {"step_index": 1, "command": first_command},
                            {"step_index": 2, "command": second_command},
                        ],
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

            records = MODULE.collect_recorded_recovery_command_records(search_paths=(summary_path,))

        self.assertEqual(len(records), 2)
        self.assertEqual(records[0]["command"], first_command)
        self.assertEqual(records[0]["prior_family_report_json"], str(first_prior.resolve()))
        self.assertEqual(records[0]["output_prefix"], str(first_output.resolve()))
        self.assertEqual(records[0]["source_path"], str(summary_path.resolve()))
        self.assertEqual(records[1]["command"], second_command)
        self.assertEqual(records[1]["prior_family_report_json"], str(second_prior.resolve()))
        self.assertEqual(records[1]["output_prefix"], str(second_output.resolve()))
        self.assertEqual(records[1]["source_path"], str(summary_path.resolve()))

    def test_collect_recorded_recovery_command_records_follows_summary_referenced_companion_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            recovery_prior = root / "sq-20260511T1354Z-live-refresh-family.json"
            recovery_output = root / "sq-20260511T1405Z-live-refresh"
            rebuild_prior = root / "sq-20260512T1025Z-candidate-limit-live-refresh-family.json"
            rebuild_output = root / "sq-20260512T1115Z-candidate-limit-live-refresh"
            recovery_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{recovery_prior} {recovery_output} --selection-mode require-command-capture-compatible"
            )
            rebuild_command = (
                "python3 scripts/rebuild_query_expand_broader_family_reports.py "
                f"1778646876245304719-4143695 {rebuild_prior} {rebuild_output} "
                "--selection-mode require-command-capture-compatible"
            )
            recovery_path = root / "handoff-recovery-notes.md"
            recovery_path.write_text(
                f"- Resume from `{recovery_command}` once the missing root exists.\n",
                encoding="utf-8",
            )
            reconstruction_path = root / "handoff-reconstruction-script.sh"
            reconstruction_path.write_text(
                "#!/usr/bin/env bash\n"
                "set -euo pipefail\n"
                f"{rebuild_command}\n",
                encoding="utf-8",
            )
            checkpoint_path = root / "manual-handoff-checkpoint.json"
            checkpoint_path.write_text(
                json.dumps(
                    {
                        "summary_json_path": str(
                            root
                            / "sq-20260528T1407Z-candidate-limit-live-refresh-next114-live-guard-summary.json"
                        ),
                        "requested_prior_family_report_json": str(rebuild_prior),
                        "checkpoint_status": "missing_prerequisite_report",
                        "recovery_document_path": str(recovery_path),
                        "reconstruction_script_path": str(reconstruction_path),
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
            summary_path = root / "sq-20260528T1407Z-candidate-limit-live-refresh-next114-live-guard-summary.json"
            summary_path.write_text(
                json.dumps(
                    {
                        "prior_family_recovery_reconstruction_first_manual_intervention_summary_path": str(
                            checkpoint_path
                        )
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

            records = MODULE.collect_recorded_recovery_command_records(search_paths=(summary_path,))

        self.assertEqual(len(records), 2)
        records_by_command = {record["command"]: record for record in records}
        self.assertEqual(set(records_by_command), {recovery_command, rebuild_command})
        self.assertEqual(
            records_by_command[recovery_command]["prior_family_report_json"],
            str(recovery_prior.resolve()),
        )
        self.assertEqual(
            records_by_command[recovery_command]["output_prefix"],
            str(recovery_output.resolve()),
        )
        self.assertEqual(
            records_by_command[recovery_command]["search_path"],
            str(summary_path.resolve()),
        )
        self.assertEqual(
            records_by_command[recovery_command]["source_path"],
            str(recovery_path.resolve()),
        )
        self.assertEqual(
            records_by_command[rebuild_command]["prior_family_report_json"],
            str(rebuild_prior.resolve()),
        )
        self.assertEqual(
            records_by_command[rebuild_command]["output_prefix"],
            str(rebuild_output.resolve()),
        )
        self.assertEqual(
            records_by_command[rebuild_command]["bundle_label"],
            "1778646876245304719-4143695",
        )
        self.assertEqual(
            records_by_command[rebuild_command]["search_path"],
            str(summary_path.resolve()),
        )
        self.assertEqual(
            records_by_command[rebuild_command]["source_path"],
            str(reconstruction_path.resolve()),
        )

    def test_collect_recorded_recovery_command_records_prefers_companion_source_over_summary_duplicate(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_report = root / "sq-20260511T1354Z-live-refresh-family.json"
            output_prefix = root / "sq-20260511T1405Z-live-refresh"
            command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{prior_report} {output_prefix} --selection-mode require-command-capture-compatible"
            )
            recovery_path = root / "handoff-recovery-notes.md"
            recovery_path.write_text(
                f"- Resume from `{command}` once the missing root exists.\n",
                encoding="utf-8",
            )
            summary_path = root / "sq-20260528T1715Z-candidate-limit-live-refresh-next115-live-guard-summary.json"
            summary_path.write_text(
                json.dumps(
                    {
                        "prior_family_recovery_commands": [command],
                        "recovery_document_path": str(recovery_path),
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

            records = MODULE.collect_recorded_recovery_command_records(search_paths=(summary_path,))

        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["command"], command)
        self.assertEqual(records[0]["prior_family_report_json"], str(prior_report.resolve()))
        self.assertEqual(records[0]["output_prefix"], str(output_prefix.resolve()))
        self.assertEqual(records[0]["search_path"], str(summary_path.resolve()))
        self.assertEqual(records[0]["source_path"], str(recovery_path.resolve()))

    def test_collect_recorded_recovery_command_records_prefers_direct_recovery_artifact_over_direct_checkpoint_duplicate(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_report = root / "sq-20260511T1354Z-live-refresh-family.json"
            output_prefix = root / "sq-20260511T1405Z-live-refresh"
            command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{prior_report} {output_prefix} --selection-mode require-command-capture-compatible"
            )
            checkpoint_path = root / "sq-20260528T1805Z-candidate-limit-live-refresh-next116-live-guard-first-manual-intervention.json"
            checkpoint_path.write_text(
                json.dumps(
                    {
                        "summary_json_path": str(
                            root
                            / "sq-20260528T1805Z-candidate-limit-live-refresh-next116-live-guard-summary.json"
                        ),
                        "requested_prior_family_report_json": str(prior_report),
                        "checkpoint_status": "missing_prerequisite_report",
                        "executable_commands": [command],
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
            recovery_path = root / "sq-20260528T1805Z-candidate-limit-live-refresh-next116-live-guard-recovery.md"
            recovery_path.write_text(
                f"- Resume from `{command}` once the missing root exists.\n",
                encoding="utf-8",
            )

            shared_timestamp = datetime.datetime(
                2026, 5, 28, 18, 5, tzinfo=datetime.timezone.utc
            ).timestamp()
            os.utime(checkpoint_path, (shared_timestamp, shared_timestamp))
            os.utime(recovery_path, (shared_timestamp, shared_timestamp))

            empty_search_paths: tuple[pathlib.Path, ...] = ()
            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", empty_search_paths):
                with mock.patch.object(
                    MODULE,
                    "DEFAULT_PRIOR_FAMILY_RECOVERY_SEARCH_PATHS",
                    empty_search_paths,
                ):
                    with mock.patch.object(
                        MODULE,
                        "PRIOR_FAMILY_RECOVERY_DYNAMIC_SEARCH_ROOTS",
                        (root,),
                    ):
                        records = MODULE.collect_recorded_recovery_command_records()

        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["command"], command)
        self.assertEqual(records[0]["prior_family_report_json"], str(prior_report.resolve()))
        self.assertEqual(records[0]["output_prefix"], str(output_prefix.resolve()))
        self.assertEqual(records[0]["search_path"], str(recovery_path.resolve()))
        self.assertEqual(records[0]["source_path"], str(recovery_path.resolve()))

    def test_collect_recorded_recovery_command_records_scans_dynamic_first_manual_intervention_jsons(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_report = root / "sq-20260512T1025Z-candidate-limit-live-refresh-family.json"
            output_prefix = root / "sq-20260513T0433Z-candidate-limit-live-refresh"
            command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{prior_report} {output_prefix} --selection-mode require-command-capture-compatible"
            )
            checkpoint_path = root / "sq-20260528T0447Z-candidate-limit-live-refresh-next111-live-guard-first-manual-intervention.json"
            checkpoint_path.write_text(
                json.dumps(
                    {
                        "summary_json_path": str(
                            root
                            / "sq-20260528T0447Z-candidate-limit-live-refresh-next111-live-guard-summary.json"
                        ),
                        "requested_prior_family_report_json": str(prior_report),
                        "checkpoint_status": "missing_prerequisite_report",
                        "executable_commands": [command],
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

            empty_search_paths: tuple[pathlib.Path, ...] = ()
            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", empty_search_paths):
                with mock.patch.object(
                    MODULE,
                    "DEFAULT_PRIOR_FAMILY_RECOVERY_SEARCH_PATHS",
                    empty_search_paths,
                ):
                    with mock.patch.object(
                        MODULE,
                        "PRIOR_FAMILY_RECOVERY_DYNAMIC_SEARCH_ROOTS",
                        (root,),
                    ):
                        records = MODULE.collect_recorded_recovery_command_records()

        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["command"], command)
        self.assertEqual(records[0]["prior_family_report_json"], str(prior_report.resolve()))
        self.assertEqual(records[0]["output_prefix"], str(output_prefix.resolve()))
        self.assertEqual(records[0]["search_path"], str(checkpoint_path.resolve()))
        self.assertEqual(records[0]["source_path"], str(checkpoint_path.resolve()))

    def test_collect_recorded_recovery_command_records_scans_dynamic_summary_jsons(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            refresh_prior = root / "sq-20260511T1354Z-live-refresh-family.json"
            refresh_output = root / "sq-20260511T1405Z-live-refresh"
            rebuild_prior = root / "sq-20260513T0345Z-candidate-limit-live-refresh-family.json"
            rebuild_output = root / "sq-20260513T0433Z-candidate-limit-live-refresh"
            refresh_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{refresh_prior} {refresh_output} --selection-mode require-command-capture-compatible"
            )
            rebuild_command = (
                "python3 scripts/rebuild_query_expand_broader_family_reports.py "
                f"1778646876245304719-4143695 {rebuild_prior} {rebuild_output} "
                "--selection-mode require-command-capture-compatible"
            )
            summary_path = root / "sq-20260528T1407Z-candidate-limit-live-refresh-next114-live-guard-summary.json"
            summary_path.write_text(
                json.dumps(
                    {
                        "prior_family_recovery_commands": [refresh_command],
                        "prior_family_recovery_reconstruction_executable_commands": [rebuild_command],
                        "prior_family_recovery_blocked_report_recorded_recovery_commands": [refresh_command],
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

            empty_search_paths: tuple[pathlib.Path, ...] = ()
            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", empty_search_paths):
                with mock.patch.object(
                    MODULE,
                    "DEFAULT_PRIOR_FAMILY_RECOVERY_SEARCH_PATHS",
                    empty_search_paths,
                ):
                    with mock.patch.object(
                        MODULE,
                        "PRIOR_FAMILY_RECOVERY_DYNAMIC_SEARCH_ROOTS",
                        (root,),
                    ):
                        records = MODULE.collect_recorded_recovery_command_records()

        self.assertEqual(len(records), 2)
        self.assertEqual(records[0]["command"], refresh_command)
        self.assertEqual(records[0]["prior_family_report_json"], str(refresh_prior.resolve()))
        self.assertEqual(records[0]["output_prefix"], str(refresh_output.resolve()))
        self.assertEqual(records[0]["search_path"], str(summary_path.resolve()))
        self.assertEqual(records[0]["source_path"], str(summary_path.resolve()))
        self.assertEqual(records[1]["command"], rebuild_command)
        self.assertEqual(records[1]["prior_family_report_json"], str(rebuild_prior.resolve()))
        self.assertEqual(records[1]["output_prefix"], str(rebuild_output.resolve()))
        self.assertEqual(records[1]["bundle_label"], "1778646876245304719-4143695")
        self.assertEqual(records[1]["search_path"], str(summary_path.resolve()))
        self.assertEqual(records[1]["source_path"], str(summary_path.resolve()))

    def test_collect_recorded_recovery_command_records_scans_dynamic_annotated_report_jsons(self) -> None:
        for report_suffix in ("-pair.json", "-family.json", "-family-current-code-reread.json"):
            with self.subTest(report_suffix=report_suffix):
                with tempfile.TemporaryDirectory() as temp_dir:
                    root = pathlib.Path(temp_dir)
                    refresh_prior = root / "sq-20260511T1354Z-live-refresh-family.json"
                    refresh_output = root / "sq-20260511T1405Z-live-refresh"
                    rebuild_prior = root / "sq-20260513T0345Z-candidate-limit-live-refresh-family.json"
                    rebuild_output = root / "sq-20260513T0433Z-candidate-limit-live-refresh"
                    refresh_command = (
                        "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                        f"{refresh_prior} {refresh_output} --selection-mode require-command-capture-compatible"
                    )
                    rebuild_command = (
                        "python3 scripts/rebuild_query_expand_broader_family_reports.py "
                        f"1778646876245304719-4143695 {rebuild_prior} {rebuild_output} "
                        "--selection-mode require-command-capture-compatible"
                    )
                    summary_path = root / "archived-live-guard-summary.json"
                    summary_path.write_text(
                        json.dumps(
                            {
                                "prior_family_recovery_commands": [refresh_command],
                                "prior_family_recovery_reconstruction_executable_commands": [
                                    rebuild_command
                                ],
                            },
                            indent=2,
                        ),
                        encoding="utf-8",
                    )
                    report_path = root / f"sq-20260515T1608Z-candidate-limit-live-refresh-next57{report_suffix}"
                    report_path.write_text(
                        json.dumps(
                            {
                                "live_guard_summary_path": str(summary_path),
                            },
                            indent=2,
                        ),
                        encoding="utf-8",
                    )

                    empty_search_paths: tuple[pathlib.Path, ...] = ()
                    with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", empty_search_paths):
                        with mock.patch.object(
                            MODULE,
                            "DEFAULT_PRIOR_FAMILY_RECOVERY_SEARCH_PATHS",
                            empty_search_paths,
                        ):
                            with mock.patch.object(
                                MODULE,
                                "PRIOR_FAMILY_RECOVERY_DYNAMIC_SEARCH_ROOTS",
                                (root,),
                            ):
                                records = MODULE.collect_recorded_recovery_command_records()

                self.assertEqual(len(records), 2)
                self.assertEqual(records[0]["command"], refresh_command)
                self.assertEqual(records[0]["prior_family_report_json"], str(refresh_prior.resolve()))
                self.assertEqual(records[0]["output_prefix"], str(refresh_output.resolve()))
                self.assertEqual(records[0]["search_path"], str(report_path.resolve()))
                self.assertEqual(records[0]["source_path"], str(summary_path.resolve()))
                self.assertEqual(records[1]["command"], rebuild_command)
                self.assertEqual(records[1]["prior_family_report_json"], str(rebuild_prior.resolve()))
                self.assertEqual(records[1]["output_prefix"], str(rebuild_output.resolve()))
                self.assertEqual(records[1]["bundle_label"], "1778646876245304719-4143695")
                self.assertEqual(records[1]["search_path"], str(report_path.resolve()))
                self.assertEqual(records[1]["source_path"], str(summary_path.resolve()))

    def test_collect_recorded_recovery_command_records_dynamic_summary_can_follow_nonstandard_companion_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            recovery_prior = root / "sq-20260511T1354Z-live-refresh-family.json"
            recovery_output = root / "sq-20260511T1405Z-live-refresh"
            rebuild_prior = root / "sq-20260512T1025Z-candidate-limit-live-refresh-family.json"
            rebuild_output = root / "sq-20260512T1115Z-candidate-limit-live-refresh"
            recovery_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{recovery_prior} {recovery_output} --selection-mode require-command-capture-compatible"
            )
            rebuild_command = (
                "python3 scripts/rebuild_query_expand_broader_family_reports.py "
                f"1778646876245304719-4143695 {rebuild_prior} {rebuild_output} "
                "--selection-mode require-command-capture-compatible"
            )
            recovery_path = root / "archive-recovery-notes.md"
            recovery_path.write_text(
                f"- Resume from `{recovery_command}` once the missing root exists.\n",
                encoding="utf-8",
            )
            reconstruction_path = root / "archive-reconstruction-script.sh"
            reconstruction_path.write_text(
                "#!/usr/bin/env bash\n"
                "set -euo pipefail\n"
                f"{rebuild_command}\n",
                encoding="utf-8",
            )
            checkpoint_path = root / "archive-checkpoint.json"
            checkpoint_path.write_text(
                json.dumps(
                    {
                        "summary_json_path": str(
                            root
                            / "sq-20260528T1407Z-candidate-limit-live-refresh-next114-live-guard-summary.json"
                        ),
                        "requested_prior_family_report_json": str(rebuild_prior),
                        "checkpoint_status": "missing_prerequisite_report",
                        "recovery_document_path": str(recovery_path),
                        "reconstruction_script_path": str(reconstruction_path),
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
            summary_path = root / "sq-20260528T1407Z-candidate-limit-live-refresh-next114-live-guard-summary.json"
            summary_path.write_text(
                json.dumps(
                    {
                        "prior_family_recovery_reconstruction_first_manual_intervention_summary_path": str(
                            checkpoint_path
                        )
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

            empty_search_paths: tuple[pathlib.Path, ...] = ()
            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", empty_search_paths):
                with mock.patch.object(
                    MODULE,
                    "DEFAULT_PRIOR_FAMILY_RECOVERY_SEARCH_PATHS",
                    empty_search_paths,
                ):
                    with mock.patch.object(
                        MODULE,
                        "PRIOR_FAMILY_RECOVERY_DYNAMIC_SEARCH_ROOTS",
                        (root,),
                    ):
                        records = MODULE.collect_recorded_recovery_command_records()

        self.assertEqual(len(records), 2)
        records_by_command = {record["command"]: record for record in records}
        self.assertEqual(set(records_by_command), {recovery_command, rebuild_command})
        self.assertEqual(
            records_by_command[recovery_command]["prior_family_report_json"],
            str(recovery_prior.resolve()),
        )
        self.assertEqual(
            records_by_command[recovery_command]["output_prefix"],
            str(recovery_output.resolve()),
        )
        self.assertEqual(
            records_by_command[recovery_command]["search_path"],
            str(summary_path.resolve()),
        )
        self.assertEqual(
            records_by_command[recovery_command]["source_path"],
            str(recovery_path.resolve()),
        )
        self.assertEqual(
            records_by_command[rebuild_command]["prior_family_report_json"],
            str(rebuild_prior.resolve()),
        )
        self.assertEqual(
            records_by_command[rebuild_command]["output_prefix"],
            str(rebuild_output.resolve()),
        )
        self.assertEqual(
            records_by_command[rebuild_command]["bundle_label"],
            "1778646876245304719-4143695",
        )
        self.assertEqual(
            records_by_command[rebuild_command]["search_path"],
            str(summary_path.resolve()),
        )
        self.assertEqual(
            records_by_command[rebuild_command]["source_path"],
            str(reconstruction_path.resolve()),
        )

    def test_collect_recorded_recovery_command_records_reads_recovery_markdown_and_reconstruction_script_commands(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            markdown_prior = root / "sq-20260511T1354Z-live-refresh-family.json"
            markdown_output = root / "sq-20260511T1405Z-live-refresh"
            script_prior = root / "sq-20260512T1025Z-candidate-limit-live-refresh-family.json"
            script_output = root / "sq-20260512T1115Z-candidate-limit-live-refresh"
            markdown_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{markdown_prior} {markdown_output} --selection-mode require-command-capture-compatible"
            )
            script_command = (
                "python3 scripts/rebuild_query_expand_broader_family_reports.py "
                f"1778646876245304719-4143695 {script_prior} {script_output} "
                "--selection-mode require-command-capture-compatible"
            )
            recovery_path = root / "sq-20260528T0447Z-candidate-limit-live-refresh-next111-live-guard-recovery.md"
            recovery_path.write_text(
                f"- Resume from `{markdown_command}` once the missing root exists.\n",
                encoding="utf-8",
            )
            reconstruction_path = root / "sq-20260528T0447Z-candidate-limit-live-refresh-next111-live-guard-reconstruction.sh"
            reconstruction_path.write_text(
                "#!/usr/bin/env bash\n"
                "set -euo pipefail\n"
                f"{script_command}\n",
                encoding="utf-8",
            )

            records = MODULE.collect_recorded_recovery_command_records(
                search_paths=(recovery_path, reconstruction_path)
            )

        self.assertEqual(len(records), 2)
        self.assertEqual(records[0]["command"], markdown_command)
        self.assertEqual(records[0]["prior_family_report_json"], str(markdown_prior.resolve()))
        self.assertEqual(records[0]["output_prefix"], str(markdown_output.resolve()))
        self.assertEqual(records[0]["search_path"], str(recovery_path.resolve()))
        self.assertEqual(records[0]["source_path"], str(recovery_path.resolve()))
        self.assertEqual(records[1]["command"], script_command)
        self.assertEqual(records[1]["prior_family_report_json"], str(script_prior.resolve()))
        self.assertEqual(records[1]["output_prefix"], str(script_output.resolve()))
        self.assertEqual(records[1]["bundle_label"], "1778646876245304719-4143695")
        self.assertEqual(records[1]["search_path"], str(reconstruction_path.resolve()))
        self.assertEqual(records[1]["source_path"], str(reconstruction_path.resolve()))

    def test_collect_recorded_recovery_command_records_scans_dynamic_recovery_docs_and_scripts(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            recovery_prior = root / "sq-20260511T1354Z-live-refresh-family.json"
            recovery_output = root / "sq-20260511T1405Z-live-refresh"
            reconstruction_prior = root / "sq-20260512T1025Z-candidate-limit-live-refresh-family.json"
            reconstruction_output = root / "sq-20260512T1115Z-candidate-limit-live-refresh"
            recovery_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{recovery_prior} {recovery_output} --selection-mode require-command-capture-compatible"
            )
            reconstruction_command = (
                "python3 scripts/rebuild_query_expand_broader_family_reports.py "
                f"1778646876245304719-4143695 {reconstruction_prior} {reconstruction_output} "
                "--selection-mode require-command-capture-compatible"
            )
            (root / "sq-20260527T0945Z-candidate-limit-live-refresh-next91-live-guard-recovery.md").write_text(
                f"- Follow `{recovery_command}` before the later checkpoints.\n",
                encoding="utf-8",
            )
            (root / "sq-20260527T0945Z-candidate-limit-live-refresh-next91-live-guard-reconstruction.sh").write_text(
                "#!/usr/bin/env bash\n"
                "set -euo pipefail\n"
                f"{reconstruction_command}\n",
                encoding="utf-8",
            )

            empty_search_paths: tuple[pathlib.Path, ...] = ()
            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", empty_search_paths):
                with mock.patch.object(
                    MODULE,
                    "DEFAULT_PRIOR_FAMILY_RECOVERY_SEARCH_PATHS",
                    empty_search_paths,
                ):
                    with mock.patch.object(
                        MODULE,
                        "PRIOR_FAMILY_RECOVERY_DYNAMIC_SEARCH_ROOTS",
                        (root,),
                    ):
                        records = MODULE.collect_recorded_recovery_command_records()

        self.assertEqual(len(records), 2)
        records_by_command = {record["command"]: record for record in records}

        recovery_record = records_by_command[recovery_command]
        self.assertEqual(
            recovery_record["prior_family_report_json"], str(recovery_prior.resolve())
        )
        self.assertEqual(recovery_record["output_prefix"], str(recovery_output.resolve()))
        self.assertTrue(recovery_record["search_path"].endswith("-live-guard-recovery.md"))
        self.assertTrue(recovery_record["source_path"].endswith("-live-guard-recovery.md"))

        reconstruction_record = records_by_command[reconstruction_command]
        self.assertEqual(
            reconstruction_record["prior_family_report_json"],
            str(reconstruction_prior.resolve()),
        )
        self.assertEqual(
            reconstruction_record["output_prefix"], str(reconstruction_output.resolve())
        )
        self.assertEqual(
            reconstruction_record["bundle_label"], "1778646876245304719-4143695"
        )
        self.assertTrue(
            reconstruction_record["search_path"].endswith("-live-guard-reconstruction.sh")
        )
        self.assertTrue(
            reconstruction_record["source_path"].endswith("-live-guard-reconstruction.sh")
        )

    def test_find_recorded_bundle_labels_for_output_prefix_reads_checkpoint_json_rebuild_bundle_labels(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_report = root / "sq-20260512T1025Z-candidate-limit-live-refresh-family.json"
            output_prefix = root / "sq-20260513T0433Z-candidate-limit-live-refresh"
            checkpoint_path = root / "sq-20260528T0447Z-candidate-limit-live-refresh-next111-live-guard-first-manual-intervention.json"
            checkpoint_path.write_text(
                json.dumps(
                    {
                        "summary_json_path": str(
                            root
                            / "sq-20260528T0447Z-candidate-limit-live-refresh-next111-live-guard-summary.json"
                        ),
                        "requested_prior_family_report_json": str(prior_report),
                        "checkpoint_status": "manual_choice_required",
                        "executable_commands": [
                            "python3 scripts/rebuild_query_expand_broader_family_reports.py "
                            f"1778646876245304719-4143695 {prior_report} {output_prefix} "
                            "--selection-mode require-command-capture-compatible"
                        ],
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

            bundle_labels = MODULE.find_recorded_bundle_labels_for_output_prefix(
                output_prefix,
                search_paths=(checkpoint_path,),
            )

        self.assertEqual(bundle_labels, {"1778646876245304719-4143695"})

    def test_collect_recorded_recovery_command_records_keeps_distinct_rebuild_bundle_labels_for_same_target(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_report = root / "sq-20260512T1025Z-candidate-limit-live-refresh-family.json"
            output_prefix = root / "sq-20260513T0433Z-candidate-limit-live-refresh"
            first_bundle = "1778646876245304719-4143695"
            second_bundle = "1778646999999999999-4143696"
            checkpoint_path = root / "sq-20260528T0447Z-candidate-limit-live-refresh-next111-live-guard-first-manual-intervention.json"
            checkpoint_path.write_text(
                json.dumps(
                    {
                        "summary_json_path": str(
                            root
                            / "sq-20260528T0447Z-candidate-limit-live-refresh-next111-live-guard-summary.json"
                        ),
                        "requested_prior_family_report_json": str(prior_report),
                        "checkpoint_status": "manual_choice_required",
                        "executable_commands": [
                            "python3 scripts/rebuild_query_expand_broader_family_reports.py "
                            f"{first_bundle} {prior_report} {output_prefix} "
                            "--selection-mode require-command-capture-compatible",
                            "python3 scripts/rebuild_query_expand_broader_family_reports.py "
                            f"{second_bundle} {prior_report} {output_prefix} "
                            "--selection-mode require-command-capture-compatible",
                        ],
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

            records = MODULE.collect_recorded_recovery_command_records(search_paths=(checkpoint_path,))

        self.assertEqual(len(records), 2)
        self.assertEqual(
            {record["bundle_label"] for record in records},
            {first_bundle, second_bundle},
        )
        self.assertTrue(all(record["output_prefix"] == str(output_prefix.resolve()) for record in records))

    def test_infer_local_missing_prior_family_recovery_commands_excludes_checkpoint_json_recorded_bundle_labels(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            split_root = root / "split-root"
            split_root.mkdir()
            excluded_bundle = split_root / "1778598000000000000-1111111"
            excluded_bundle.mkdir()
            excluded_bundle_mtime = datetime.datetime(2026, 5, 12, 15, 2, tzinfo=datetime.timezone.utc).timestamp()
            os.utime(excluded_bundle, (excluded_bundle_mtime, excluded_bundle_mtime))
            kept_bundle = split_root / "1778598292296957676-2861978"
            kept_bundle.mkdir()
            kept_bundle_mtime = datetime.datetime(2026, 5, 12, 15, 4, tzinfo=datetime.timezone.utc).timestamp()
            os.utime(kept_bundle, (kept_bundle_mtime, kept_bundle_mtime))

            existing_prior = root / "sq-20260512T1319Z-candidate-limit-live-refresh-bundle-summary-family.json"
            missing_prior = root / "sq-20260512T1451Z-candidate-limit-live-refresh-family.json"
            later_family = root / "sq-20260512T1616Z-candidate-limit-live-refresh-family.json"
            docs_path = root / "STATUS.md"
            docs_path.write_text(
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{existing_prior} {root / 'sq-20260512T1439Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n"
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{missing_prior} {root / 'sq-20260512T1616Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n",
                encoding="utf-8",
            )
            checkpoint_path = root / "sq-20260528T0447Z-candidate-limit-live-refresh-next111-live-guard-first-manual-intervention.json"
            checkpoint_path.write_text(
                json.dumps(
                    {
                        "summary_json_path": str(
                            root
                            / "sq-20260528T0447Z-candidate-limit-live-refresh-next111-live-guard-summary.json"
                        ),
                        "requested_prior_family_report_json": str(later_family),
                        "checkpoint_status": "manual_choice_required",
                        "executable_commands": [
                            "python3 scripts/rebuild_query_expand_broader_family_reports.py "
                            f"{excluded_bundle.name} {root / 'sq-20260512T1405Z-other-family.json'} "
                            f"{root / 'sq-20260512T1503Z-other-output'} --selection-mode require-command-capture-compatible"
                        ],
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

            commands = MODULE.infer_local_missing_prior_family_recovery_commands(
                missing_prior,
                search_paths=(docs_path, checkpoint_path),
                split_root=split_root,
                max_matches=3,
            )

        self.assertEqual(len(commands), 1)
        self.assertEqual(commands[0]["bundle_label"], kept_bundle.name)
        self.assertIn(kept_bundle.name, commands[0]["command"])

    def test_infer_local_missing_prior_family_recovery_commands_excludes_all_recorded_bundle_labels_for_same_target(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            split_root = root / "split-root"
            split_root.mkdir()
            first_excluded_bundle = split_root / "1778598000000000000-1111111"
            first_excluded_bundle.mkdir()
            first_excluded_bundle_mtime = datetime.datetime(2026, 5, 12, 15, 2, tzinfo=datetime.timezone.utc).timestamp()
            os.utime(first_excluded_bundle, (first_excluded_bundle_mtime, first_excluded_bundle_mtime))
            second_excluded_bundle = split_root / "1778598123456789012-2222222"
            second_excluded_bundle.mkdir()
            second_excluded_bundle_mtime = datetime.datetime(2026, 5, 12, 15, 2, tzinfo=datetime.timezone.utc).timestamp()
            os.utime(second_excluded_bundle, (second_excluded_bundle_mtime, second_excluded_bundle_mtime))
            kept_bundle = split_root / "1778598292296957676-2861978"
            kept_bundle.mkdir()
            kept_bundle_mtime = datetime.datetime(2026, 5, 12, 15, 2, tzinfo=datetime.timezone.utc).timestamp()
            os.utime(kept_bundle, (kept_bundle_mtime, kept_bundle_mtime))

            existing_prior = root / "sq-20260512T1319Z-candidate-limit-live-refresh-bundle-summary-family.json"
            missing_prior = root / "sq-20260512T1451Z-candidate-limit-live-refresh-family.json"
            later_family = root / "sq-20260512T1616Z-candidate-limit-live-refresh-family.json"
            later_output = root / "sq-20260512T1503Z-candidate-limit-live-refresh"
            docs_path = root / "STATUS.md"
            docs_path.write_text(
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{existing_prior} {root / 'sq-20260512T1439Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n"
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{missing_prior} {root / 'sq-20260512T1616Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n",
                encoding="utf-8",
            )
            checkpoint_path = root / "sq-20260528T0447Z-candidate-limit-live-refresh-next111-live-guard-first-manual-intervention.json"
            checkpoint_path.write_text(
                json.dumps(
                    {
                        "summary_json_path": str(
                            root
                            / "sq-20260528T0447Z-candidate-limit-live-refresh-next111-live-guard-summary.json"
                        ),
                        "requested_prior_family_report_json": str(later_family),
                        "checkpoint_status": "manual_choice_required",
                        "executable_commands": [
                            "python3 scripts/rebuild_query_expand_broader_family_reports.py "
                            f"{first_excluded_bundle.name} {root / 'sq-20260512T1405Z-other-family.json'} "
                            f"{later_output} --selection-mode require-command-capture-compatible",
                            "python3 scripts/rebuild_query_expand_broader_family_reports.py "
                            f"{second_excluded_bundle.name} {root / 'sq-20260512T1405Z-other-family.json'} "
                            f"{later_output} --selection-mode require-command-capture-compatible",
                        ],
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

            commands = MODULE.infer_local_missing_prior_family_recovery_commands(
                missing_prior,
                search_paths=(docs_path, checkpoint_path),
                split_root=split_root,
                max_matches=3,
            )

        self.assertEqual(len(commands), 1)
        self.assertEqual(commands[0]["bundle_label"], kept_bundle.name)
        self.assertIn(kept_bundle.name, commands[0]["command"])

    def test_collect_prior_family_reconstruction_segments_orders_deeper_progress_candidates_then_current_progress(self) -> None:
        blocked_root = "/tmp/sq-20260512T1451Z-candidate-limit-live-refresh-family.json"
        existing_root = "/tmp/sq-20260512T1319Z-candidate-limit-live-refresh-bundle-summary-family.json"
        shared_prior = "/tmp/sq-20260512T1439Z-candidate-limit-live-refresh-family.json"
        current_target = "/tmp/sq-20260512T1616Z-candidate-limit-live-refresh-family.json"
        deeper_command = (
            "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
            f"{existing_root} /tmp/sq-20260512T1439Z-candidate-limit-live-refresh "
            "--selection-mode require-command-capture-compatible"
        )
        inferred_command = (
            "python3 scripts/rebuild_query_expand_broader_family_reports.py "
            f"1778598000000000000-1111111 {shared_prior} /tmp/sq-20260512T1451Z-candidate-limit-live-refresh "
            "--selection-mode require-command-capture-compatible"
        )
        current_command = (
            "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
            f"{blocked_root} /tmp/sq-20260512T1616Z-candidate-limit-live-refresh "
            "--selection-mode require-command-capture-compatible"
        )

        segments = MODULE.collect_prior_family_reconstruction_segments(
            {
                "status": "blocked",
                "blocked_report_json": blocked_root,
                "recovery_plan_steps": [
                    {
                        "command": current_command,
                        "target_family_report_json": current_target,
                        "source": "recorded",
                    }
                ],
            },
            {
                "missing_prior_family_report_json": blocked_root,
                "inferred_local_rebuild_commands": [inferred_command],
            },
            {
                "status": "existing_root",
                "existing_root_report_json": existing_root,
                "recovery_plan_steps": [
                    {
                        "command": deeper_command,
                        "target_family_report_json": shared_prior,
                        "source": "recorded",
                    }
                ],
            },
            restore_missing_prior_family_chain_max_depth=52,
        )

        self.assertEqual(
            [segment["source"] for segment in segments],
            [
                "prior_family_recovery_blocked_report_recovery",
                "prior_family_recovery_blocked_report_inferred_local_rebuild_commands",
                "prior_family_recovery",
            ],
        )
        self.assertEqual(segments[0]["commands"], [deeper_command])
        self.assertEqual(
            segments[0]["executable_commands"],
            [
                deeper_command
                + " --restore-missing-prior-family-chain --restore-missing-prior-family-chain-max-depth 52"
            ],
        )
        self.assertEqual(segments[1]["commands"], [inferred_command])
        self.assertEqual(segments[1]["executable_commands"], [inferred_command])
        self.assertEqual(segments[2]["commands"], [current_command])
        self.assertEqual(
            segments[2]["executable_commands"],
            [
                current_command
                + " --restore-missing-prior-family-chain --restore-missing-prior-family-chain-max-depth 52"
            ],
        )
        self.assertTrue(segments[0]["auto_runnable"])
        self.assertTrue(segments[1]["auto_runnable"])
        self.assertTrue(segments[2]["auto_runnable"])

    def test_collect_prior_family_reconstruction_segments_skips_duplicate_command_handoffs_from_merged_blocked_report_sources(self) -> None:
        blocked_root = "/tmp/sq-20260512T1025Z-candidate-limit-live-refresh-family.json"
        existing_root = "/tmp/sq-20260511T1354Z-live-refresh-family.json"
        current_target = "/tmp/sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
        blocked_report_output = "/tmp/sq-20260512T1025Z-candidate-limit-live-refresh"
        next_output = "/tmp/sq-20260513T0433Z-candidate-limit-live-refresh"
        recorded_command = (
            "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
            f"{existing_root} {blocked_report_output} --selection-mode require-command-capture-compatible"
        )
        inferred_command = (
            "python3 scripts/rebuild_query_expand_broader_family_reports.py "
            f"1778584694994395389-2502563 {existing_root} {blocked_report_output} "
            "--selection-mode require-command-capture-compatible"
        )
        next_command = (
            "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
            f"{blocked_root} {next_output} --selection-mode require-command-capture-compatible"
        )

        segments = MODULE.collect_prior_family_reconstruction_segments(
            {
                "status": "blocked",
                "blocked_report_json": blocked_root,
                "recovery_plan_steps": [
                    {
                        "command": next_command,
                        "target_family_report_json": current_target,
                        "source": "recorded",
                    }
                ],
            },
            {
                "missing_prior_family_report_json": blocked_root,
                "recorded_recovery_commands": [recorded_command],
                "inferred_local_rebuild_commands": [inferred_command],
            },
            {
                "status": "existing_root",
                "existing_root_report_json": existing_root,
                "recovery_plan_steps": [
                    {
                        "command": recorded_command,
                        "target_family_report_json": blocked_root,
                        "source": "recorded",
                    }
                ],
            },
            restore_missing_prior_family_chain_max_depth=52,
        )

        self.assertEqual(
            [segment["source"] for segment in segments],
            [
                "prior_family_recovery_blocked_report_recovery",
                "prior_family_recovery_blocked_report_inferred_local_rebuild_commands",
                "prior_family_recovery",
            ],
        )
        self.assertEqual(
            [command for segment in segments for command in segment["commands"]],
            [recorded_command, inferred_command, next_command],
        )

    def test_collect_prior_family_reconstruction_segments_merges_same_target_candidate_commands_into_one_manual_choice_segment(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            existing_root = root / "sq-20260511T1354Z-live-refresh-family.json"
            existing_root.write_text("{}\n", encoding="utf-8")
            blocked_root = root / "sq-20260512T1025Z-candidate-limit-live-refresh-family.json"
            current_target = root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
            blocked_report_output = root / "sq-20260512T1025Z-candidate-limit-live-refresh"
            next_output = root / "sq-20260513T0433Z-candidate-limit-live-refresh"
            recorded_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{existing_root} {blocked_report_output} --selection-mode require-command-capture-compatible"
            )
            inferred_command = (
                "python3 scripts/rebuild_query_expand_broader_family_reports.py "
                f"1778584694994395389-2502563 {existing_root} {blocked_report_output} "
                "--selection-mode require-command-capture-compatible"
            )
            next_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{blocked_root} {next_output} --selection-mode require-command-capture-compatible"
            )

            segments = MODULE.collect_prior_family_reconstruction_segments(
                {
                    "status": "blocked",
                    "blocked_report_json": str(blocked_root),
                    "recovery_plan_steps": [
                        {
                            "command": next_command,
                            "target_family_report_json": str(current_target),
                            "source": "recorded",
                        }
                    ],
                },
                {
                    "missing_prior_family_report_json": str(blocked_root),
                    "recorded_recovery_commands": [recorded_command],
                    "inferred_local_rebuild_commands": [inferred_command],
                },
                None,
                restore_missing_prior_family_chain_max_depth=52,
            )

            script_text = MODULE.render_prior_family_reconstruction_script(
                segments,
                summary_path=root / "sq-refresh-live-guard-summary.json",
                prior_family_report_json=current_target,
            )
            first_manual_intervention = (
                MODULE.summarize_first_prior_family_reconstruction_manual_intervention(segments)
            )

        self.assertEqual(
            [segment["source"] for segment in segments],
            [
                "prior_family_recovery_blocked_report_command_candidates",
                "prior_family_recovery",
            ],
        )
        self.assertEqual(
            segments[0]["source_names"],
            [
                "prior_family_recovery_blocked_report_recorded_recovery_commands",
                "prior_family_recovery_blocked_report_inferred_local_rebuild_commands",
            ],
        )
        self.assertEqual(segments[0]["commands"], [recorded_command, inferred_command])
        self.assertTrue(segments[0]["ambiguous"])
        self.assertTrue(segments[0]["manual_intervention_required"])
        self.assertEqual(segments[0]["manual_intervention_reasons"], ["manual_choice_required"])
        self.assertFalse(segments[0]["auto_runnable"])
        self.assertFalse(segments[1]["auto_runnable"])
        self.assertIn(
            "# Combined source names: prior_family_recovery_blocked_report_recorded_recovery_commands, prior_family_recovery_blocked_report_inferred_local_rebuild_commands",
            script_text,
        )
        self.assertIn(
            'echo "manual choice required for reconstruction segment 1 (prior_family_recovery_blocked_report_command_candidates); inspect the commented commands above" >&2',
            script_text,
        )
        self.assertEqual(
            first_manual_intervention["source_names"],
            [
                "prior_family_recovery_blocked_report_recorded_recovery_commands",
                "prior_family_recovery_blocked_report_inferred_local_rebuild_commands",
            ],
        )

    def test_summarize_first_prior_family_reconstruction_manual_intervention_records_chain_details(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            missing_root = root / "sq-20260511T1354Z-live-refresh-family.json"
            report_0248 = root / "sq-20260512T0248Z-live-refresh-family.json"
            report_0245 = root / "sq-20260512T0245Z-live-refresh-family.json"
            report_0455 = root / "sq-20260512T0455Z-candidate-limit-live-refresh-family.json"
            report_1319 = root / "sq-20260512T1319Z-candidate-limit-live-refresh-bundle-summary-family.json"
            report_0433 = root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
            target_report = root / "sq-20260513T0500Z-candidate-limit-live-refresh-family.json"
            target_report.write_text("{}\n", encoding="utf-8")

            manual_intervention = MODULE.summarize_first_prior_family_reconstruction_manual_intervention(
                [
                    {
                        "source": "prior_family_recovery_blocked_report_inferred_local_rebuild_commands",
                        "ambiguous": True,
                        "manual_intervention_required": True,
                        "manual_intervention_reasons": ["manual_choice_required"],
                        "command_count": 5,
                        "executable_commands": [
                            "python3 scripts/rebuild_query_expand_broader_family_reports.py 1778 /tmp/root /tmp/out"
                        ],
                        "report_json_chain": [
                            str(missing_root.resolve()),
                            str(report_0248.resolve()),
                            str(report_0245.resolve()),
                            str(report_0455.resolve()),
                            str(report_1319.resolve()),
                            str(report_0433.resolve()),
                        ],
                        "target_report_json": str(target_report.resolve()),
                        "blocked_prerequisite_report_jsons": [str(missing_root.resolve())],
                    }
                ]
            )

        assert manual_intervention is not None
        self.assertEqual(manual_intervention["report_json_chain_count"], 6)
        self.assertEqual(manual_intervention["root_report_json"], str(missing_root.resolve()))
        self.assertFalse(manual_intervention["root_report_json_exists"])
        self.assertEqual(manual_intervention["first_candidate_limit_report_json_index"], 4)
        self.assertEqual(
            manual_intervention["first_candidate_limit_report_json"],
            str(report_0455.resolve()),
        )
        self.assertTrue(manual_intervention["bundle_summary_detour_present"])
        self.assertEqual(
            manual_intervention["bundle_summary_detour_report_jsons"],
            [str(report_1319.resolve())],
        )
        self.assertEqual(
            manual_intervention["first_non_monotonic_report_json_pair"],
            [str(report_0248.resolve()), str(report_0245.resolve())],
        )
        self.assertEqual(manual_intervention["target_report_json"], str(target_report.resolve()))
        self.assertTrue(manual_intervention["target_report_json_exists"])
        self.assertEqual(
            manual_intervention["primary_blocked_prerequisite_report_json"],
            str(missing_root.resolve()),
        )
        self.assertFalse(manual_intervention["primary_blocked_prerequisite_report_json_exists"])

    def test_collect_prior_family_reconstruction_segments_marks_missing_start_report_as_manual_intervention(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            missing_start = root / "sq-20260511T1354Z-live-refresh-family.json"
            target_report = root / "sq-20260511T1405Z-live-refresh-family.json"
            command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{missing_start} {root / 'sq-20260511T1405Z-live-refresh'} "
                "--selection-mode require-command-capture-compatible"
            )

            segments = MODULE.collect_prior_family_reconstruction_segments(
                {
                    "status": "blocked",
                    "start_report_json": str(missing_start),
                    "blocked_report_json": str(missing_start),
                    "recovery_plan_steps": [
                        {
                            "command": command,
                            "target_family_report_json": str(target_report),
                            "source": "recorded",
                        }
                    ],
                },
                None,
                None,
                restore_missing_prior_family_chain_max_depth=52,
            )

        self.assertEqual(len(segments), 1)
        segment = segments[0]
        self.assertEqual(segment["source"], "prior_family_recovery")
        self.assertTrue(segment["manual_intervention_required"])
        self.assertEqual(
            segment["manual_intervention_reasons"],
            ["missing_prerequisite_report"],
        )
        self.assertFalse(segment["auto_runnable"])
        self.assertEqual(
            segment["blocked_prerequisite_report_jsons"],
            [str(missing_start.resolve())],
        )

    def test_write_prior_family_reconstruction_script_keeps_ambiguous_segments_commented(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            summary_path = root / "sq-refresh-live-guard-summary.json"
            prior_family_report_json = root / "sq-family.json"
            deeper_command = "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py /tmp/a /tmp/b"
            ambiguous_command_one = "python3 scripts/rebuild_query_expand_broader_family_reports.py 111 /tmp/c /tmp/d"
            ambiguous_command_two = "python3 scripts/rebuild_query_expand_broader_family_reports.py 222 /tmp/c /tmp/e"
            final_command = "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py /tmp/f /tmp/g"

            script_path = MODULE.write_prior_family_reconstruction_script(
                summary_path=summary_path,
                prior_family_report_json=prior_family_report_json,
                reconstruction_segments=[
                    {
                        "source": "prior_family_recovery_blocked_report_recovery",
                        "status": "existing_root",
                        "command_count": 1,
                        "executable_commands": [deeper_command],
                        "report_json_chain": ["/tmp/a", "/tmp/b"],
                    },
                    {
                        "source": "prior_family_recovery_blocked_report_inferred_local_rebuild_commands",
                        "source_names": [
                            "prior_family_recovery_blocked_report_recorded_recovery_commands",
                            "prior_family_recovery_blocked_report_inferred_local_rebuild_commands",
                        ],
                        "command_count": 2,
                        "ambiguous": True,
                        "executable_commands": [ambiguous_command_one, ambiguous_command_two],
                        "target_report_json": "/tmp/c",
                    },
                    {
                        "source": "prior_family_recovery",
                        "status": "blocked",
                        "command_count": 1,
                        "executable_commands": [final_command],
                        "report_json_chain": ["/tmp/f", "/tmp/g"],
                    },
                ],
            )

            self.assertIsNotNone(script_path)
            assert script_path is not None
            self.assertTrue(script_path.exists())
            self.assertTrue(os.access(script_path, os.X_OK))
            script_text = script_path.read_text(encoding="utf-8")

        self.assertIn("#!/usr/bin/env bash", script_text)
        self.assertIn("set -euo pipefail", script_text)
        self.assertIn(deeper_command, script_text)
        self.assertIn(
            "# First manual intervention checkpoint: segment 2 (prior_family_recovery_blocked_report_inferred_local_rebuild_commands)",
            script_text,
        )
        self.assertIn("# Auto-runnable commands before checkpoint: 1", script_text)
        self.assertIn("# Manual intervention reason(s): manual_choice_required", script_text)
        self.assertIn(
            "# Manual intervention source names: prior_family_recovery_blocked_report_recorded_recovery_commands, prior_family_recovery_blocked_report_inferred_local_rebuild_commands",
            script_text,
        )
        self.assertIn("# Manual intervention mixed-source handoff: true", script_text)
        self.assertIn("# Manual intervention target report: /tmp/c", script_text)
        self.assertIn("# Manual intervention checkpoint executable command count: 2", script_text)
        self.assertIn("# Manual intervention checkpoint command(s):", script_text)
        self.assertIn("manual_choice_required=true", script_text)
        self.assertIn(f"#   {ambiguous_command_one}", script_text)
        self.assertIn(f"#   {ambiguous_command_two}", script_text)
        self.assertIn("exit 1", script_text)
        self.assertIn(final_command, script_text)

    def test_write_prior_family_reconstruction_script_stops_when_prerequisite_report_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            summary_path = root / "sq-refresh-live-guard-summary.json"
            prior_family_report_json = root / "sq-family.json"
            blocked_report = root / "sq-missing-family.json"
            should_not_run = root / "should-not-run.txt"
            dependent_command = (
                "python3 -c \"from pathlib import Path; "
                f"Path({str(should_not_run)!r}).write_text('ran', encoding='utf-8')\""
            )

            script_path = MODULE.write_prior_family_reconstruction_script(
                summary_path=summary_path,
                prior_family_report_json=prior_family_report_json,
                reconstruction_segments=[
                    {
                        "source": "prior_family_recovery",
                        "status": "blocked",
                        "command_count": 1,
                        "manual_intervention_required": True,
                        "blocked_prerequisite_report_jsons": [str(blocked_report)],
                        "executable_commands": [dependent_command],
                        "report_json_chain": [str(blocked_report), "/tmp/next"],
                    }
                ],
            )

            self.assertIsNotNone(script_path)
            assert script_path is not None

            completed = subprocess.run(
                [str(script_path)],
                check=False,
                capture_output=True,
                text=True,
            )
            script_text = script_path.read_text(encoding="utf-8")

        self.assertEqual(completed.returncode, 1)
        self.assertIn("still depends on missing prerequisite report(s)", completed.stderr)
        self.assertFalse(should_not_run.exists())
        self.assertIn(
            "# First manual intervention checkpoint: segment 1 (prior_family_recovery)",
            script_text,
        )
        self.assertIn("# Auto-runnable commands before checkpoint: 0", script_text)
        self.assertIn("# Manual intervention reason(s): missing_prerequisite_report", script_text)
        self.assertIn("# Manual intervention checkpoint executable command count: 1", script_text)
        self.assertIn(
            f"# Manual intervention checkpoint blocked command: {dependent_command}",
            script_text,
        )
        self.assertIn(
            f"# Primary blocked prerequisite report: {blocked_report}",
            script_text,
        )
        self.assertIn(str(blocked_report), script_text)

    def test_write_prior_family_reconstruction_script_executes_safe_prefix_then_stops_at_manual_choice(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            summary_path = root / "sq-refresh-live-guard-summary.json"
            prior_family_report_json = root / "sq-family.json"
            ran_before_stop = root / "ran-before-stop.txt"
            skipped_after_stop = root / "skipped-after-stop.txt"
            ambiguous_choice_one = root / "ambiguous-choice-one.txt"
            ambiguous_choice_two = root / "ambiguous-choice-two.txt"

            before_stop_command = (
                "python3 -c \"from pathlib import Path; "
                f"Path({str(ran_before_stop)!r}).write_text('before', encoding='utf-8')\""
            )
            ambiguous_command_one = (
                "python3 -c \"from pathlib import Path; "
                f"Path({str(ambiguous_choice_one)!r}).write_text('ambiguous-1', encoding='utf-8')\""
            )
            ambiguous_command_two = (
                "python3 -c \"from pathlib import Path; "
                f"Path({str(ambiguous_choice_two)!r}).write_text('ambiguous-2', encoding='utf-8')\""
            )
            after_stop_command = (
                "python3 -c \"from pathlib import Path; "
                f"Path({str(skipped_after_stop)!r}).write_text('after', encoding='utf-8')\""
            )

            script_path = MODULE.write_prior_family_reconstruction_script(
                summary_path=summary_path,
                prior_family_report_json=prior_family_report_json,
                reconstruction_segments=[
                    {
                        "source": "prior_family_recovery_blocked_report_recovery",
                        "status": "existing_root",
                        "command_count": 1,
                        "executable_commands": [before_stop_command],
                        "report_json_chain": ["/tmp/a", "/tmp/b"],
                    },
                    {
                        "source": "prior_family_recovery_blocked_report_inferred_local_rebuild_commands",
                        "command_count": 2,
                        "ambiguous": True,
                        "executable_commands": [ambiguous_command_one, ambiguous_command_two],
                        "target_report_json": "/tmp/c",
                    },
                    {
                        "source": "prior_family_recovery",
                        "status": "blocked",
                        "command_count": 1,
                        "executable_commands": [after_stop_command],
                        "report_json_chain": ["/tmp/f", "/tmp/g"],
                    },
                ],
            )

            self.assertIsNotNone(script_path)
            assert script_path is not None

            completed = subprocess.run(
                [str(script_path)],
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(completed.returncode, 1)
            self.assertIn("manual choice required for reconstruction segment 2", completed.stderr)
            self.assertTrue(ran_before_stop.exists())
            self.assertFalse(ambiguous_choice_one.exists())
            self.assertFalse(ambiguous_choice_two.exists())
            self.assertFalse(skipped_after_stop.exists())

    def test_write_prior_family_recovery_document_summarizes_chain_and_reconstruction_handoff(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            summary_path = root / "sq-refresh-live-guard-summary.json"
            prior_family_report_json = root / "sq-family.json"

            document_path = MODULE.write_prior_family_recovery_document(
                summary_path=summary_path,
                prior_family_report_json=prior_family_report_json,
                summary={
                    "status": "missing_prior_family_report",
                    "prior_family_report_exists": False,
                    "restore_missing_prior_family_chain_requested": True,
                    "restore_missing_prior_family_chain_max_depth": 52,
                    "prior_family_recovery_progress_source": "selected_recovery_progress",
                    "prior_family_recovery_status": "blocked",
                    "prior_family_recovery_start_report_json": "/tmp/sq-20260513T0433Z-candidate-limit-live-refresh-family.json",
                    "prior_family_recovery_blocked_report_json": "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                    "prior_family_recovery_blocked_report_diagnostics_source": "inspection.blocked_report_diagnostics",
                    "prior_family_recovery_blocked_report_merge_status": "mixed_source_command_handoff",
                    "prior_family_recovery_blocked_report_merge_summary": "mixed-source blocked-report diagnostics kept selected_recovery_progress.blocked_report_diagnostics and merged command/dependency fields from inspection.blocked_report_diagnostics",
                    "prior_family_recovery_blocked_report_diagnostics_candidate_sources": [
                        "selected_recovery_progress.blocked_report_diagnostics",
                        "inspection.blocked_report_diagnostics",
                    ],
                    "prior_family_recovery_blocked_report_selected_source_names": [
                        "selected_recovery_progress.blocked_report_diagnostics",
                        "inspection.blocked_report_diagnostics",
                    ],
                    "prior_family_recovery_blocked_report_mixed_source_command_merge_sources": [
                        "inspection.blocked_report_diagnostics",
                    ],
                    "prior_family_recovery_blocked_report_mixed_source_recovery_progress_merge_sources": [
                        "selected_recovery_progress.blocked_report_diagnostics",
                    ],
                    "prior_family_recovery_blocked_report_recovery_progress_source": "selected_recovery_progress.blocked_report_diagnostics.selected_recovery_progress",
                    "prior_family_recovery_blocked_report_recovery_progress_candidate_sources": [
                        "selected_recovery_progress.blocked_report_diagnostics.selected_recovery_progress",
                        "inspection.blocked_report_diagnostics.selected_recovery_progress",
                    ],
                    "prior_family_recovery_blocked_report_recovery_status": "existing_root",
                    "prior_family_recovery_blocked_report_recovery_start_report_json": "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                    "prior_family_recovery_blocked_report_recovery_blocked_report_json": "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                    "prior_family_recovery_blocked_report_recovery_existing_root_report_json": "/tmp/sq-20260510T2330Z-live-refresh-family.json",
                    "prior_family_recovery_blocked_report_recovery_report_json_chain_summary": "/tmp/sq-20260510T2330Z-live-refresh-family.json -> /tmp/sq-20260511T1354Z-live-refresh-family.json (1 command(s))",
                    "prior_family_recovery_blocked_report_recovery_report_json_chain": [
                        "/tmp/sq-20260510T2330Z-live-refresh-family.json",
                        "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                    ],
                    "prior_family_recovery_blocked_report_recovery_plan_step_count": 1,
                    "prior_family_recovery_blocked_report_recovery_step_source_counts": {
                        "recorded": 1,
                    },
                    "prior_family_recovery_blocked_report_recovery_plan_steps": [
                        {
                            "source": "recorded",
                            "target_family_report_json": "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                            "command": "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py /tmp/upstream /tmp/recovery --selection-mode require-command-capture-compatible",
                        }
                    ],
                    "prior_family_recovery_blocked_report_merge_field_sources": {
                        "recorded_recovery_commands": "inspection.blocked_report_diagnostics",
                        "selected_recovery_progress": "selected_recovery_progress.blocked_report_diagnostics",
                    },
                    "prior_family_recovery_blocked_report_merge_field_names_by_source": {
                        "inspection.blocked_report_diagnostics": [
                            "dependency_chain_lines",
                            "recorded_recovery_commands",
                        ],
                        "selected_recovery_progress.blocked_report_diagnostics": [
                            "selected_recovery_progress"
                        ],
                    },
                    "prior_family_recovery_blocked_report_mixed_source_merge_present": True,
                    "prior_family_recovery_report_json_chain_summary": "04:33 -> 03:45 -> ... -> 13:54",
                    "prior_family_recovery_plan_step_count": 2,
                    "prior_family_recovery_step_source_counts": {
                        "recorded": 1,
                        "inferred_local_split_bundle": 1,
                    },
                    "prior_family_recovery_plan_steps": [
                        {
                            "source": "recorded",
                            "target_family_report_json": "/tmp/sq-20260513T0345Z-candidate-limit-live-refresh-family.json",
                            "command": "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py /tmp/root /tmp/out --selection-mode require-command-capture-compatible",
                        },
                        {
                            "source": "inferred_local_split_bundle",
                            "target_family_report_json": "/tmp/sq-20260513T0433Z-candidate-limit-live-refresh-family.json",
                            "command": "python3 scripts/rebuild_query_expand_broader_family_reports.py 1778 /tmp/prior /tmp/out --selection-mode require-command-capture-compatible",
                        },
                    ],
                    "prior_family_recovery_reconstruction_requires_manual_choice": True,
                    "prior_family_recovery_reconstruction_requires_manual_intervention": True,
                    "prior_family_recovery_reconstruction_auto_runnable_command_count": 0,
                    "prior_family_recovery_reconstruction_first_manual_intervention_segment_index": 2,
                    "prior_family_recovery_reconstruction_first_manual_intervention_source": "prior_family_recovery_blocked_report_inferred_local_rebuild_commands",
                    "prior_family_recovery_reconstruction_first_manual_intervention_source_names": [
                        "prior_family_recovery_blocked_report_recorded_recovery_commands",
                        "prior_family_recovery_blocked_report_inferred_local_rebuild_commands",
                    ],
                    "prior_family_recovery_reconstruction_first_manual_intervention_manual_choice_required": True,
                    "prior_family_recovery_reconstruction_first_manual_intervention_auto_runnable_command_count_before": 0,
                    "prior_family_recovery_reconstruction_first_manual_intervention_status": "blocked",
                    "prior_family_recovery_reconstruction_first_manual_intervention_command_count": 2,
                    "prior_family_recovery_reconstruction_first_manual_intervention_report_json_chain": [
                        "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                        "/tmp/sq-20260512T1025Z-candidate-limit-live-refresh-family.json",
                    ],
                    "prior_family_recovery_reconstruction_first_manual_intervention_report_json_chain_summary": "/tmp/sq-20260511T1354Z-live-refresh-family.json -> /tmp/sq-20260512T1025Z-candidate-limit-live-refresh-family.json (2 command(s))",
                    "prior_family_recovery_reconstruction_first_manual_intervention_prerequisite_report_json_count": 1,
                    "prior_family_recovery_reconstruction_first_manual_intervention_prerequisite_report_jsons": [
                        "/tmp/sq-20260511T1354Z-live-refresh-family.json"
                    ],
                    "prior_family_recovery_reconstruction_first_manual_intervention_produced_report_json_count": 1,
                    "prior_family_recovery_reconstruction_first_manual_intervention_produced_report_jsons": [
                        "/tmp/sq-20260512T1025Z-candidate-limit-live-refresh-family.json"
                    ],
                    "prior_family_recovery_reconstruction_first_manual_intervention_reasons": [
                        "manual_choice_required"
                    ],
                    "prior_family_recovery_reconstruction_first_manual_intervention_target_report_json": "/tmp/sq-20260512T1115Z-candidate-limit-live-refresh-family.json",
                    "prior_family_recovery_reconstruction_first_manual_intervention_executable_command_count": 2,
                    "prior_family_recovery_reconstruction_first_manual_intervention_executable_commands": [
                        "python3 scripts/rebuild_query_expand_broader_family_reports.py 111 /tmp/c /tmp/d",
                        "python3 scripts/rebuild_query_expand_broader_family_reports.py 222 /tmp/c /tmp/e",
                    ],
                    "prior_family_recovery_reconstruction_first_manual_intervention_primary_blocked_prerequisite_report_json": "/tmp/sq-20260512T1115Z-candidate-limit-live-refresh-family.json",
                    "prior_family_recovery_reconstruction_script_path": str(root / "sq-refresh-live-guard-reconstruction.sh"),
                    "prior_family_recovery_reconstruction_segments": [
                        {
                            "source": "prior_family_recovery_blocked_report_recovery",
                            "status": "existing_root",
                            "command_count": 1,
                            "report_json_chain": [
                                "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                                "/tmp/sq-20260512T1025Z-candidate-limit-live-refresh-family.json",
                            ],
                            "executable_commands": [
                                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py /tmp/a /tmp/b --restore-missing-prior-family-chain --restore-missing-prior-family-chain-max-depth 52"
                            ],
                        },
                        {
                            "source": "prior_family_recovery_blocked_report_inferred_local_rebuild_commands",
                            "command_count": 2,
                            "ambiguous": True,
                            "manual_intervention_required": True,
                            "target_report_json": "/tmp/sq-20260512T1115Z-candidate-limit-live-refresh-family.json",
                            "executable_commands": [
                                "python3 scripts/rebuild_query_expand_broader_family_reports.py 111 /tmp/c /tmp/d",
                                "python3 scripts/rebuild_query_expand_broader_family_reports.py 222 /tmp/c /tmp/e",
                            ],
                        },
                    ],
                    "prior_family_recovery_blocked_report_diagnostics": {
                        "missing_prior_family_report_json": "/tmp/sq-20260512T1115Z-candidate-limit-live-refresh-family.json",
                        "dependency_chain_lines": [
                            "... dependency chain truncated after 6 recorded step(s); continue inspecting from /tmp/sq-20260512T1809Z-candidate-limit-live-refresh-family.json"
                        ],
                        "recorded_recovery_commands": [
                            "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py /tmp/c /tmp/d"
                        ],
                        "inferred_local_rebuild_commands": [
                            "python3 scripts/rebuild_query_expand_broader_family_reports.py 111 /tmp/c /tmp/d"
                        ],
                    },
                    "prior_family_recovery_error": "blocked on /tmp/sq-20260511T1354Z-live-refresh-family.json",
                },
            )

            self.assertTrue(document_path.exists())
            document_text = document_path.read_text(encoding="utf-8")

        self.assertEqual(document_path.name, "sq-refresh-live-guard-recovery.md")
        self.assertIn("# Prior family recovery handoff", document_text)
        self.assertIn("04:33 -> 03:45 -> ... -> 13:54", document_text)
        self.assertIn("Blocked report merge status: `mixed_source_command_handoff`", document_text)
        self.assertIn(
            "Blocked report merge summary: `mixed-source blocked-report diagnostics kept selected_recovery_progress.blocked_report_diagnostics and merged command/dependency fields from inspection.blocked_report_diagnostics`",
            document_text,
        )
        self.assertIn(
            "Blocked report diagnostics candidate sources: `selected_recovery_progress.blocked_report_diagnostics | inspection.blocked_report_diagnostics`",
            document_text,
        )
        self.assertIn(
            "Blocked report selected source names: `selected_recovery_progress.blocked_report_diagnostics | inspection.blocked_report_diagnostics`",
            document_text,
        )
        self.assertIn(
            "Blocked report mixed-source command merge sources: `inspection.blocked_report_diagnostics`",
            document_text,
        )
        self.assertIn(
            "Blocked report mixed-source recovery-progress merge sources: `selected_recovery_progress.blocked_report_diagnostics`",
            document_text,
        )
        self.assertIn(
            "Blocked report recovery-progress candidate sources: `selected_recovery_progress.blocked_report_diagnostics.selected_recovery_progress | inspection.blocked_report_diagnostics.selected_recovery_progress`",
            document_text,
        )
        self.assertIn(
            "Blocked report recovery progress source: `selected_recovery_progress.blocked_report_diagnostics.selected_recovery_progress`",
            document_text,
        )
        self.assertIn("## Blocked report recovery progress", document_text)
        self.assertIn("- Status: `existing_root`", document_text)
        self.assertIn(
            "- Candidate sources: `selected_recovery_progress.blocked_report_diagnostics.selected_recovery_progress | inspection.blocked_report_diagnostics.selected_recovery_progress`",
            document_text,
        )
        self.assertIn("- Recovery plan step count: `1`", document_text)
        self.assertIn("- Recovery report chain:", document_text)
        self.assertIn("  - `/tmp/sq-20260510T2330Z-live-refresh-family.json`", document_text)
        self.assertIn("  - `/tmp/sq-20260511T1354Z-live-refresh-family.json`", document_text)
        self.assertIn("- Recovery step source counts:", document_text)
        self.assertIn("  - `recorded`: `1`", document_text)
        self.assertIn("- Recovery plan steps:", document_text)
        self.assertIn(
            "    - command: `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py /tmp/upstream /tmp/recovery --selection-mode require-command-capture-compatible`",
            document_text,
        )
        self.assertIn("Blocked report mixed-source merge present: `True`", document_text)
        self.assertIn("## Blocked report merge field sources", document_text)
        self.assertIn(
            "- `recorded_recovery_commands` <- `inspection.blocked_report_diagnostics`",
            document_text,
        )
        self.assertIn(
            "- `selected_recovery_progress` <- `selected_recovery_progress.blocked_report_diagnostics`",
            document_text,
        )
        self.assertIn("## Blocked report merge field names by source", document_text)
        self.assertIn(
            "- `inspection.blocked_report_diagnostics`: `dependency_chain_lines | recorded_recovery_commands`",
            document_text,
        )
        self.assertIn(
            "- `selected_recovery_progress.blocked_report_diagnostics`: `selected_recovery_progress`",
            document_text,
        )
        self.assertIn("## Recovery plan steps", document_text)
        self.assertIn("## Reconstruction segments", document_text)
        self.assertIn("## First manual intervention checkpoint", document_text)
        self.assertIn("Requested prior family report exists: `False`", document_text)
        self.assertIn("Blocked report: `/tmp/sq-20260511T1354Z-live-refresh-family.json`", document_text)
        self.assertIn("Blocked report diagnostics source: `inspection.blocked_report_diagnostics`", document_text)
        self.assertIn("First manual intervention segment: `2`", document_text)
        self.assertIn("First manual intervention source: `prior_family_recovery_blocked_report_inferred_local_rebuild_commands`", document_text)
        self.assertIn("First manual intervention status: `blocked`", document_text)
        self.assertIn("First manual intervention command count: `2`", document_text)
        self.assertIn(
            "First manual intervention report chain: `/tmp/sq-20260511T1354Z-live-refresh-family.json -> /tmp/sq-20260512T1025Z-candidate-limit-live-refresh-family.json (2 command(s))`",
            document_text,
        )
        self.assertIn("First manual intervention report chain entries:", document_text)
        self.assertIn("  - `/tmp/sq-20260511T1354Z-live-refresh-family.json`", document_text)
        self.assertIn("  - `/tmp/sq-20260512T1025Z-candidate-limit-live-refresh-family.json`", document_text)
        self.assertIn("Primary blocked prerequisite report: `/tmp/sq-20260512T1115Z-candidate-limit-live-refresh-family.json`", document_text)
        self.assertIn("Reason(s): `manual_choice_required`", document_text)
        self.assertIn(
            "Combined source names: `prior_family_recovery_blocked_report_recorded_recovery_commands | prior_family_recovery_blocked_report_inferred_local_rebuild_commands`",
            document_text,
        )
        self.assertIn(
            "Source names: `prior_family_recovery_blocked_report_recorded_recovery_commands | prior_family_recovery_blocked_report_inferred_local_rebuild_commands`",
            document_text,
        )
        self.assertIn("Mixed-source handoff: `True`", document_text)
        self.assertIn("Manual choice required: `True`", document_text)
        self.assertIn("Prerequisite report count: `1`", document_text)
        self.assertIn("Prerequisite reports:", document_text)
        self.assertIn("Produced reports:", document_text)
        self.assertIn("Produced report count: `1`", document_text)
        self.assertIn("Checkpoint executable command count: `2`", document_text)
        self.assertIn("Checkpoint executable command(s):", document_text)
        self.assertIn(
            "`python3 scripts/rebuild_query_expand_broader_family_reports.py 111 /tmp/c /tmp/d`",
            document_text,
        )
        self.assertIn("Manual intervention required: `True`", document_text)
        self.assertIn("Auto-runnable reconstruction command count: `0`", document_text)
        self.assertIn("## Blocked report diagnostics", document_text)
        self.assertIn("dependency chain truncated after 6 recorded step(s)", document_text)

    def test_write_prior_family_recovery_document_keeps_recovery_progress_handoff_fields(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            summary_path = root / "sq-refresh-live-guard-summary.json"
            prior_family_report_json = root / "sq-family.json"

            document_path = MODULE.write_prior_family_recovery_document(
                summary_path=summary_path,
                prior_family_report_json=prior_family_report_json,
                summary={
                    "status": "missing_prior_family_report",
                    "prior_family_report_exists": False,
                    "restore_missing_prior_family_chain_requested": True,
                    "restore_missing_prior_family_chain_max_depth": 1,
                    "prior_family_recovery_status": "blocked",
                    "prior_family_recovery_start_report_json": "/tmp/sq-start.json",
                    "prior_family_recovery_blocked_report_json": "/tmp/sq-blocked.json",
                    "prior_family_recovery_blocked_report_diagnostics_source": "inspection.blocked_report_diagnostics",
                    "prior_family_recovery_blocked_report_merge_status": "mixed_source_recovery_progress_handoff",
                    "prior_family_recovery_blocked_report_merge_summary": "mixed-source blocked-report diagnostics kept inspection.blocked_report_diagnostics and merged nested recovery progress from selected_recovery_progress.blocked_report_diagnostics",
                    "prior_family_recovery_blocked_report_diagnostics_candidate_sources": [
                        "inspection.blocked_report_diagnostics",
                        "selected_recovery_progress.blocked_report_diagnostics",
                    ],
                    "prior_family_recovery_blocked_report_selected_source_names": [
                        "inspection.blocked_report_diagnostics",
                        "selected_recovery_progress.blocked_report_diagnostics",
                    ],
                    "prior_family_recovery_blocked_report_mixed_source_command_merge_sources": [],
                    "prior_family_recovery_blocked_report_mixed_source_recovery_progress_merge_sources": [
                        "selected_recovery_progress.blocked_report_diagnostics",
                    ],
                    "prior_family_recovery_blocked_report_recovery_progress_candidate_sources": [
                        "selected_recovery_progress",
                    ],
                    "prior_family_recovery_blocked_report_recovery_progress_source": "selected_recovery_progress",
                    "prior_family_recovery_blocked_report_recovery_status": "existing_root",
                    "prior_family_recovery_blocked_report_recovery_start_report_json": "/tmp/sq-blocked.json",
                    "prior_family_recovery_blocked_report_recovery_existing_root_report_json": "/tmp/sq-root.json",
                    "prior_family_recovery_blocked_report_recovery_report_json_chain": [
                        "/tmp/sq-root.json",
                        "/tmp/sq-blocked.json",
                    ],
                    "prior_family_recovery_blocked_report_recovery_plan_step_count": 1,
                    "prior_family_recovery_blocked_report_recovery_step_source_counts": {
                        "recorded": 1,
                    },
                    "prior_family_recovery_blocked_report_recovery_plan_steps": [
                        {
                            "source": "recorded",
                            "target_family_report_json": "/tmp/sq-blocked.json",
                            "command": "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py /tmp/sq-root.json /tmp/sq-out --selection-mode require-command-capture-compatible",
                        }
                    ],
                    "prior_family_recovery_blocked_report_merge_field_sources": {
                        "selected_recovery_progress": "selected_recovery_progress.blocked_report_diagnostics",
                    },
                    "prior_family_recovery_blocked_report_merge_field_names_by_source": {
                        "selected_recovery_progress.blocked_report_diagnostics": [
                            "selected_recovery_progress"
                        ],
                    },
                    "prior_family_recovery_blocked_report_mixed_source_merge_present": True,
                    "prior_family_recovery_blocked_report_diagnostics": {
                        "missing_prior_family_report_json": "/tmp/sq-blocked.json",
                        "missing_prior_family_report_exists": False,
                        "recorded_recovery_command_count": 1,
                        "recorded_recovery_commands": [
                            "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py /tmp/root /tmp/out --selection-mode require-command-capture-compatible"
                        ],
                    },
                    "prior_family_recovery_error": "blocked on /tmp/sq-blocked.json",
                },
            )

            self.assertTrue(document_path.exists())
            document_text = document_path.read_text(encoding="utf-8")

        self.assertIn(
            "Blocked report merge status: `mixed_source_recovery_progress_handoff`",
            document_text,
        )
        self.assertIn(
            "Blocked report mixed-source recovery-progress merge sources: `selected_recovery_progress.blocked_report_diagnostics`",
            document_text,
        )
        self.assertIn(
            "Blocked report recovery-progress candidate sources: `selected_recovery_progress`",
            document_text,
        )
        self.assertNotIn(
            "Blocked report mixed-source command merge sources:",
            document_text,
        )
        blocked_report_progress_section = document_text.split(
            "## Blocked report recovery progress",
            1,
        )[1].split("\n## ", 1)[0]
        self.assertIn("- Source: `selected_recovery_progress`", blocked_report_progress_section)
        self.assertIn("- Status: `existing_root`", blocked_report_progress_section)
        self.assertIn(
            "- Candidate sources: `selected_recovery_progress`",
            blocked_report_progress_section,
        )
        self.assertIn("- Recovery report chain:", blocked_report_progress_section)
        self.assertIn("  - `/tmp/sq-root.json`", blocked_report_progress_section)
        self.assertIn("  - `/tmp/sq-blocked.json`", blocked_report_progress_section)

    def test_write_prior_family_recovery_document_derives_mixed_source_merge_presence_when_flag_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            summary_path = root / "sq-refresh-live-guard-summary.json"
            prior_family_report_json = root / "sq-family.json"

            document_path = MODULE.write_prior_family_recovery_document(
                summary_path=summary_path,
                prior_family_report_json=prior_family_report_json,
                summary={
                    "status": "missing_prior_family_report",
                    "prior_family_report_exists": False,
                    "restore_missing_prior_family_chain_requested": True,
                    "restore_missing_prior_family_chain_max_depth": 1,
                    "prior_family_recovery_status": "blocked",
                    "prior_family_recovery_start_report_json": "/tmp/sq-start.json",
                    "prior_family_recovery_blocked_report_json": "/tmp/sq-blocked.json",
                    "prior_family_recovery_blocked_report_diagnostics_source": "inspection.blocked_report_diagnostics",
                    "prior_family_recovery_blocked_report_merge_status": "mixed_source_command_handoff",
                    "prior_family_recovery_blocked_report_selected_source_names": [
                        "inspection.blocked_report_diagnostics",
                        "prior_family_recovery_progress.selected_recovery_progress",
                    ],
                    "prior_family_recovery_blocked_report_mixed_source_command_merge_sources": [
                        "prior_family_recovery_progress.selected_recovery_progress"
                    ],
                    "prior_family_recovery_error": "blocked on /tmp/sq-blocked.json",
                },
            )

            document_text = document_path.read_text(encoding="utf-8")

        self.assertIn("Blocked report mixed-source merge present: `True`", document_text)

    def test_write_prior_family_first_manual_intervention_summary_records_checkpoint_handoff(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            summary_path = root / "sq-refresh-live-guard-summary.json"
            prior_family_report_json = root / "sq-family.json"

            summary_json_path = MODULE.write_prior_family_first_manual_intervention_summary(
                summary_path=summary_path,
                prior_family_report_json=prior_family_report_json,
                summary={
                    "prior_family_report_exists": False,
                    "prior_family_recovery_reconstruction_requires_manual_choice": False,
                    "prior_family_recovery_reconstruction_requires_manual_intervention": True,
                    "prior_family_recovery_reconstruction_auto_runnable_command_count": 0,
                    "prior_family_recovery_reconstruction_executable_command_count": 3,
                    "prior_family_recovery_reconstruction_segments": [
                        {"source": "prior_family_recovery", "command_count": 3}
                    ],
                    "prior_family_recovery_reconstruction_first_manual_intervention_segment_index": 1,
                    "prior_family_recovery_reconstruction_first_manual_intervention_source": "prior_family_recovery",
                    "prior_family_recovery_reconstruction_first_manual_intervention_source_names": [
                        "prior_family_recovery"
                    ],
                    "prior_family_recovery_reconstruction_first_manual_intervention_manual_choice_required": False,
                    "prior_family_recovery_reconstruction_first_manual_intervention_auto_runnable_command_count_before": 0,
                    "prior_family_recovery_reconstruction_first_manual_intervention_status": "blocked",
                    "prior_family_recovery_reconstruction_first_manual_intervention_command_count": 3,
                    "prior_family_recovery_reconstruction_first_manual_intervention_report_json_chain": [
                        "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                        "/tmp/sq-20260512T1025Z-candidate-limit-live-refresh-family.json",
                        "/tmp/sq-20260513T0433Z-candidate-limit-live-refresh-family.json",
                    ],
                    "prior_family_recovery_reconstruction_first_manual_intervention_report_json_chain_summary": "/tmp/sq-20260511T1354Z-live-refresh-family.json -> /tmp/sq-20260513T0433Z-candidate-limit-live-refresh-family.json (3 command(s))",
                    "prior_family_recovery_reconstruction_first_manual_intervention_prerequisite_report_json_count": 3,
                    "prior_family_recovery_reconstruction_first_manual_intervention_prerequisite_report_jsons": [
                        "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                        "/tmp/sq-20260512T1025Z-candidate-limit-live-refresh-family.json",
                    ],
                    "prior_family_recovery_reconstruction_first_manual_intervention_produced_report_json_count": 3,
                    "prior_family_recovery_reconstruction_first_manual_intervention_produced_report_jsons": [
                        "/tmp/sq-20260512T1115Z-candidate-limit-live-refresh-family.json",
                        "/tmp/sq-20260513T0433Z-candidate-limit-live-refresh-family.json",
                    ],
                    "prior_family_recovery_reconstruction_first_manual_intervention_reasons": [
                        "missing_prerequisite_report"
                    ],
                    "prior_family_recovery_reconstruction_first_manual_intervention_target_report_json": "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                    "prior_family_recovery_reconstruction_first_manual_intervention_executable_commands": [
                        "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py /tmp/root /tmp/out"
                    ],
                    "prior_family_recovery_reconstruction_first_manual_intervention_step_handoff_count": 2,
                    "prior_family_recovery_reconstruction_first_manual_intervention_step_handoffs": [
                        {
                            "step_index": 1,
                            "source": "prior_family_recovery",
                            "source_names": ["prior_family_recovery"],
                            "command": "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py /tmp/root /tmp/out",
                            "prerequisite_report_json": "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                            "produced_report_json": "/tmp/sq-20260512T1115Z-candidate-limit-live-refresh-family.json",
                            "target_report_json": "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                            "blocked_prerequisite_report_json": "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                        },
                        {
                            "step_index": 2,
                            "source": "prior_family_recovery",
                            "source_names": ["prior_family_recovery"],
                            "prerequisite_report_json": "/tmp/sq-20260512T1025Z-candidate-limit-live-refresh-family.json",
                            "produced_report_json": "/tmp/sq-20260513T0433Z-candidate-limit-live-refresh-family.json",
                            "target_report_json": "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                        },
                    ],
                    "prior_family_recovery_reconstruction_first_manual_intervention_blocked_prerequisite_report_jsons": [
                        "/tmp/sq-20260511T1354Z-live-refresh-family.json"
                    ],
                    "prior_family_recovery_reconstruction_first_manual_intervention_primary_blocked_prerequisite_report_json": "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                    "prior_family_recovery_reconstruction_script_path": str(root / "sq-refresh-live-guard-reconstruction.sh"),
                    "prior_family_recovery_document_path": str(root / "sq-refresh-live-guard-recovery.md"),
                    "prior_family_recovery_blocked_report_json": "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                    "prior_family_recovery_blocked_report_diagnostics_source": "inspection.blocked_report_diagnostics",
                    "prior_family_recovery_blocked_report_diagnostics_candidate_sources": [
                        "inspection.blocked_report_diagnostics"
                    ],
                    "prior_family_recovery_blocked_report_missing_prior_family_report_json": "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                    "prior_family_recovery_blocked_report_recovery_command_candidate_count": 1,
                    "prior_family_recovery_blocked_report_recorded_recovery_command_count": 1,
                    "prior_family_recovery_blocked_report_inferred_local_rebuild_command_count": 0,
                    "prior_family_recovery_blocked_report_recorded_recovery_commands": [
                        "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py /tmp/root /tmp/out"
                    ],
                    "prior_family_recovery_blocked_report_dependency_chain_lines": [
                        "  - blocked on /tmp/sq-20260511T1354Z-live-refresh-family.json"
                    ],
                    "prior_family_recovery_blocked_report_recovery_progress_source": "selected_recovery_progress.blocked_report_diagnostics.selected_recovery_progress",
                    "prior_family_recovery_blocked_report_recovery_progress_candidate_sources": [
                        "selected_recovery_progress.blocked_report_diagnostics.selected_recovery_progress"
                    ],
                    "prior_family_recovery_blocked_report_recovery_status": "blocked",
                    "prior_family_recovery_blocked_report_recovery_start_report_json": "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                    "prior_family_recovery_blocked_report_recovery_blocked_report_json": "/tmp/sq-20260510T2330Z-live-refresh-family.json",
                    "prior_family_recovery_blocked_report_recovery_existing_root_report_json": "/tmp/sq-20260510T0100Z-live-refresh-family.json",
                    "prior_family_recovery_blocked_report_recovery_required_depth": 1,
                    "prior_family_recovery_blocked_report_recovery_report_json_chain_summary": "/tmp/sq-20260510T0100Z-live-refresh-family.json -> /tmp/sq-20260511T1354Z-live-refresh-family.json (1 command(s))",
                    "prior_family_recovery_blocked_report_recovery_report_json_chain": [
                        "/tmp/sq-20260510T0100Z-live-refresh-family.json",
                        "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                    ],
                    "prior_family_recovery_blocked_report_recovery_plan_step_count": 1,
                    "prior_family_recovery_blocked_report_recovery_step_source_counts": {
                        "recorded": 1,
                    },
                    "prior_family_recovery_blocked_report_recovery_commands": [
                        "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py /tmp/upstream /tmp/recovered"
                    ],
                    "prior_family_recovery_blocked_report_recovery_plan_steps": [
                        {
                            "source": "recorded",
                            "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                            "command": "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py /tmp/upstream /tmp/recovered",
                            "prior_family_report_json": "/tmp/sq-20260510T0100Z-live-refresh-family.json",
                            "output_prefix": "/tmp/recovered",
                            "target_family_report_json": "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                        }
                    ],
                    "prior_family_recovery_blocked_report_merge_status": "single_source",
                    "prior_family_recovery_blocked_report_merge_summary": "single-source blocked-report diagnostics from inspection.blocked_report_diagnostics",
                    "prior_family_recovery_blocked_report_selected_source_names": [
                        "inspection.blocked_report_diagnostics"
                    ],
                    "prior_family_recovery_blocked_report_mixed_source_command_merge_sources": [
                        "inspection.blocked_report_diagnostics"
                    ],
                    "prior_family_recovery_blocked_report_mixed_source_recovery_progress_merge_sources": [
                        "selected_recovery_progress.blocked_report_diagnostics"
                    ],
                    "prior_family_recovery_blocked_report_merge_field_sources": {
                        "recorded_recovery_commands": "inspection.blocked_report_diagnostics",
                        "selected_recovery_progress": "selected_recovery_progress.blocked_report_diagnostics",
                    },
                    "prior_family_recovery_blocked_report_merge_field_names_by_source": {
                        "inspection.blocked_report_diagnostics": [
                            "dependency_chain_lines",
                            "recorded_recovery_commands",
                        ],
                        "selected_recovery_progress.blocked_report_diagnostics": [
                            "selected_recovery_progress"
                        ],
                    },
                    "prior_family_recovery_blocked_report_mixed_source_merge_present": False,
                },
            )

            self.assertIsNotNone(summary_json_path)
            assert summary_json_path is not None
            self.assertEqual(
                summary_json_path.name,
                "sq-refresh-live-guard-first-manual-intervention.json",
            )
            payload = json.loads(summary_json_path.read_text(encoding="utf-8"))

        self.assertEqual(payload["summary_json_path"], str(summary_path))
        self.assertEqual(payload["requested_prior_family_report_json"], str(prior_family_report_json))
        self.assertFalse(payload["requested_prior_family_report_exists"])
        self.assertEqual(payload["checkpoint_status"], "missing_prerequisite_report")
        self.assertEqual(payload["segment_index"], 1)
        self.assertEqual(payload["source"], "prior_family_recovery")
        self.assertEqual(payload["source_names"], ["prior_family_recovery"])
        self.assertEqual(payload["status"], "blocked")
        self.assertEqual(payload["command_count"], 3)
        self.assertEqual(
            payload["report_json_chain_summary"],
            "/tmp/sq-20260511T1354Z-live-refresh-family.json -> /tmp/sq-20260513T0433Z-candidate-limit-live-refresh-family.json (3 command(s))",
        )
        self.assertEqual(
            payload["report_json_chain"],
            [
                "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                "/tmp/sq-20260512T1025Z-candidate-limit-live-refresh-family.json",
                "/tmp/sq-20260513T0433Z-candidate-limit-live-refresh-family.json",
            ],
        )
        self.assertEqual(payload["prerequisite_report_json_count"], 3)
        self.assertEqual(
            payload["prerequisite_report_jsons"],
            [
                "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                "/tmp/sq-20260512T1025Z-candidate-limit-live-refresh-family.json",
            ],
        )
        self.assertEqual(payload["produced_report_json_count"], 3)
        self.assertEqual(
            payload["produced_report_jsons"],
            [
                "/tmp/sq-20260512T1115Z-candidate-limit-live-refresh-family.json",
                "/tmp/sq-20260513T0433Z-candidate-limit-live-refresh-family.json",
            ],
        )
        self.assertFalse(payload["manual_choice_required"])
        self.assertEqual(payload["auto_runnable_command_count_before"], 0)
        self.assertEqual(payload["reasons"], ["missing_prerequisite_report"])
        self.assertEqual(
            payload["target_report_json"],
            "/tmp/sq-20260511T1354Z-live-refresh-family.json",
        )
        self.assertFalse(payload["target_report_json_exists"])
        self.assertEqual(payload["executable_command_count"], 1)
        self.assertEqual(payload["step_handoff_count"], 2)
        self.assertEqual(
            payload["step_handoffs"],
            [
                {
                    "step_index": 1,
                    "source": "prior_family_recovery",
                    "source_names": ["prior_family_recovery"],
                    "command": "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py /tmp/root /tmp/out",
                    "prerequisite_report_json": "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                    "produced_report_json": "/tmp/sq-20260512T1115Z-candidate-limit-live-refresh-family.json",
                    "target_report_json": "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                    "blocked_prerequisite_report_json": "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                },
                {
                    "step_index": 2,
                    "source": "prior_family_recovery",
                    "source_names": ["prior_family_recovery"],
                    "prerequisite_report_json": "/tmp/sq-20260512T1025Z-candidate-limit-live-refresh-family.json",
                    "produced_report_json": "/tmp/sq-20260513T0433Z-candidate-limit-live-refresh-family.json",
                    "target_report_json": "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                },
            ],
        )
        self.assertEqual(
            payload["primary_blocked_prerequisite_report_json"],
            "/tmp/sq-20260511T1354Z-live-refresh-family.json",
        )
        self.assertFalse(payload["primary_blocked_prerequisite_report_json_exists"])
        self.assertEqual(
            payload["reconstruction_script_path"],
            str(root / "sq-refresh-live-guard-reconstruction.sh"),
        )
        self.assertEqual(
            payload["recovery_document_path"],
            str(root / "sq-refresh-live-guard-recovery.md"),
        )
        self.assertEqual(
            payload["blocked_report_json"],
            "/tmp/sq-20260511T1354Z-live-refresh-family.json",
        )
        self.assertEqual(
            payload["blocked_report_diagnostics_source"],
            "inspection.blocked_report_diagnostics",
        )
        self.assertEqual(
            payload["blocked_report_diagnostics_candidate_sources"],
            ["inspection.blocked_report_diagnostics"],
        )
        self.assertEqual(
            payload["blocked_report_recovery_progress_source"],
            "selected_recovery_progress.blocked_report_diagnostics.selected_recovery_progress",
        )
        self.assertEqual(
            payload["blocked_report_recovery_progress_candidate_sources"],
            ["selected_recovery_progress.blocked_report_diagnostics.selected_recovery_progress"],
        )
        self.assertEqual(
            payload["blocked_report_diagnostics"],
            {
                "missing_prior_family_report_json": "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                "recovery_command_candidate_count": 1,
                "recorded_recovery_command_count": 1,
                "inferred_local_rebuild_command_count": 0,
                "recorded_recovery_commands": [
                    "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py /tmp/root /tmp/out"
                ],
                "dependency_chain_lines": [
                    "  - blocked on /tmp/sq-20260511T1354Z-live-refresh-family.json"
                ],
            },
        )
        self.assertEqual(
            payload["blocked_report_recovery_progress"],
            {
                "source": "selected_recovery_progress.blocked_report_diagnostics.selected_recovery_progress",
                "candidate_sources": [
                    "selected_recovery_progress.blocked_report_diagnostics.selected_recovery_progress"
                ],
                "status": "blocked",
                "start_report_json": "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                "existing_root_report_json": "/tmp/sq-20260510T0100Z-live-refresh-family.json",
                "blocked_report_json": "/tmp/sq-20260510T2330Z-live-refresh-family.json",
                "required_depth": 1,
                "report_json_chain": [
                    "/tmp/sq-20260510T0100Z-live-refresh-family.json",
                    "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                ],
                "report_json_chain_summary": "/tmp/sq-20260510T0100Z-live-refresh-family.json -> /tmp/sq-20260511T1354Z-live-refresh-family.json (1 command(s))",
                "commands": [
                    "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py /tmp/upstream /tmp/recovered"
                ],
                "command_count": 1,
                "plan_step_count": 1,
                "step_source_counts": {"recorded": 1},
                "plan_steps": [
                    {
                        "source": "recorded",
                        "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                        "command": "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py /tmp/upstream /tmp/recovered",
                        "prior_family_report_json": "/tmp/sq-20260510T0100Z-live-refresh-family.json",
                        "output_prefix": "/tmp/recovered",
                        "target_family_report_json": "/tmp/sq-20260511T1354Z-live-refresh-family.json",
                    }
                ],
            },
        )
        self.assertEqual(payload["blocked_report_merge_status"], "single_source")
        self.assertEqual(
            payload["blocked_report_merge_summary"],
            "single-source blocked-report diagnostics from inspection.blocked_report_diagnostics",
        )
        self.assertEqual(
            payload["blocked_report_selected_source_names"],
            ["inspection.blocked_report_diagnostics"],
        )
        self.assertEqual(
            payload["blocked_report_mixed_source_command_merge_sources"],
            ["inspection.blocked_report_diagnostics"],
        )
        self.assertEqual(
            payload["blocked_report_mixed_source_recovery_progress_merge_sources"],
            ["selected_recovery_progress.blocked_report_diagnostics"],
        )
        self.assertEqual(
            payload["blocked_report_merge_field_sources"],
            {
                "recorded_recovery_commands": "inspection.blocked_report_diagnostics",
                "selected_recovery_progress": "selected_recovery_progress.blocked_report_diagnostics",
            },
        )
        self.assertEqual(
            payload["blocked_report_merge_field_names_by_source"],
            {
                "inspection.blocked_report_diagnostics": [
                    "dependency_chain_lines",
                    "recorded_recovery_commands",
                ],
                "selected_recovery_progress.blocked_report_diagnostics": [
                    "selected_recovery_progress"
                ],
            },
        )
        self.assertFalse(payload["blocked_report_mixed_source_merge_present"])

    def test_write_prior_family_first_manual_intervention_summary_keeps_combined_source_names_for_manual_choice_checkpoint(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            summary_path = root / "sq-refresh-live-guard-summary.json"
            prior_family_report_json = root / "sq-family.json"

            summary_json_path = MODULE.write_prior_family_first_manual_intervention_summary(
                summary_path=summary_path,
                prior_family_report_json=prior_family_report_json,
                summary={
                    "prior_family_recovery_reconstruction_requires_manual_choice": True,
                    "prior_family_recovery_reconstruction_requires_manual_intervention": True,
                    "prior_family_recovery_reconstruction_auto_runnable_command_count": 0,
                    "prior_family_recovery_reconstruction_executable_command_count": 2,
                    "prior_family_recovery_reconstruction_segments": [
                        {
                            "source": "prior_family_recovery_blocked_report_command_candidates",
                            "command_count": 2,
                        }
                    ],
                    "prior_family_recovery_reconstruction_first_manual_intervention_segment_index": 1,
                    "prior_family_recovery_reconstruction_first_manual_intervention_source": "prior_family_recovery_blocked_report_command_candidates",
                    "prior_family_recovery_reconstruction_first_manual_intervention_source_names": [
                        "prior_family_recovery_blocked_report_recorded_recovery_commands",
                        "prior_family_recovery_blocked_report_inferred_local_rebuild_commands",
                    ],
                    "prior_family_recovery_reconstruction_first_manual_intervention_manual_choice_required": True,
                    "prior_family_recovery_reconstruction_first_manual_intervention_auto_runnable_command_count_before": 0,
                    "prior_family_recovery_reconstruction_first_manual_intervention_status": "blocked",
                    "prior_family_recovery_reconstruction_first_manual_intervention_command_count": 2,
                    "prior_family_recovery_reconstruction_first_manual_intervention_reasons": [
                        "manual_choice_required"
                    ],
                    "prior_family_recovery_reconstruction_first_manual_intervention_executable_commands": [
                        "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py /tmp/root /tmp/out-a",
                        "python3 scripts/rebuild_query_expand_broader_family_reports.py 1778 /tmp/root /tmp/out-b",
                    ],
                },
            )

            self.assertIsNotNone(summary_json_path)
            assert summary_json_path is not None
            payload = json.loads(summary_json_path.read_text(encoding="utf-8"))

        self.assertEqual(payload["checkpoint_status"], "manual_choice_required")
        self.assertEqual(
            payload["source_names"],
            [
                "prior_family_recovery_blocked_report_recorded_recovery_commands",
                "prior_family_recovery_blocked_report_inferred_local_rebuild_commands",
            ],
        )

    def test_write_prior_family_first_manual_intervention_summary_derives_mixed_source_merge_presence_when_flag_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            summary_path = root / "sq-refresh-live-guard-summary.json"
            prior_family_report_json = root / "sq-family.json"

            summary_json_path = MODULE.write_prior_family_first_manual_intervention_summary(
                summary_path=summary_path,
                prior_family_report_json=prior_family_report_json,
                summary={
                    "prior_family_recovery_reconstruction_requires_manual_choice": True,
                    "prior_family_recovery_reconstruction_requires_manual_intervention": True,
                    "prior_family_recovery_reconstruction_auto_runnable_command_count": 0,
                    "prior_family_recovery_reconstruction_executable_command_count": 2,
                    "prior_family_recovery_reconstruction_segments": [
                        {
                            "source": "prior_family_recovery_blocked_report_command_candidates",
                            "command_count": 2,
                        }
                    ],
                    "prior_family_recovery_reconstruction_first_manual_intervention_segment_index": 1,
                    "prior_family_recovery_reconstruction_first_manual_intervention_source": "prior_family_recovery_blocked_report_command_candidates",
                    "prior_family_recovery_reconstruction_first_manual_intervention_source_names": [
                        "inspection.blocked_report_diagnostics",
                        "prior_family_recovery_progress.selected_recovery_progress",
                    ],
                    "prior_family_recovery_reconstruction_first_manual_intervention_manual_choice_required": True,
                    "prior_family_recovery_reconstruction_first_manual_intervention_auto_runnable_command_count_before": 0,
                    "prior_family_recovery_reconstruction_first_manual_intervention_status": "blocked",
                    "prior_family_recovery_reconstruction_first_manual_intervention_command_count": 2,
                    "prior_family_recovery_reconstruction_first_manual_intervention_reasons": [
                        "manual_choice_required"
                    ],
                    "prior_family_recovery_reconstruction_first_manual_intervention_executable_commands": [
                        "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py /tmp/root /tmp/out-a",
                        "python3 scripts/rebuild_query_expand_broader_family_reports.py 1778 /tmp/root /tmp/out-b",
                    ],
                    "prior_family_recovery_blocked_report_merge_status": "mixed_source_command_handoff",
                    "prior_family_recovery_blocked_report_selected_source_names": [
                        "inspection.blocked_report_diagnostics",
                        "prior_family_recovery_progress.selected_recovery_progress",
                    ],
                    "prior_family_recovery_blocked_report_mixed_source_command_merge_sources": [
                        "prior_family_recovery_progress.selected_recovery_progress"
                    ],
                },
            )

            self.assertIsNotNone(summary_json_path)
            assert summary_json_path is not None
            payload = json.loads(summary_json_path.read_text(encoding="utf-8"))

        self.assertTrue(payload["blocked_report_mixed_source_merge_present"])

    def test_build_missing_prior_family_recovery_diagnostics_uses_recent_summary_json_records(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            missing_root = root / "sq-20260511T1354Z-live-refresh-family.json"
            missing_prior = root / "sq-20260512T1025Z-candidate-limit-live-refresh-family.json"
            missing_later = root / "sq-20260512T1115Z-candidate-limit-live-refresh-family.json"
            summary_path = root / "sq-20260526T1230Z-candidate-limit-live-refresh-next68-live-guard-summary.json"
            summary_path.write_text(
                json.dumps(
                    {
                        "prior_family_recovery_diagnostics": {
                            "recorded_recovery_commands": [
                                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                                f"{missing_prior} {root / 'sq-20260512T1115Z-candidate-limit-live-refresh'} "
                                "--selection-mode require-command-capture-compatible"
                            ],
                            "selected_recovery_progress": {
                                "recovery_plan_steps": [
                                    {
                                        "command": "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                                        f"{missing_root} {root / 'sq-20260512T1025Z-candidate-limit-live-refresh'} "
                                        "--selection-mode require-command-capture-compatible",
                                        "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                                        "prior_family_report_json": str(missing_root),
                                        "output_prefix": str(root / 'sq-20260512T1025Z-candidate-limit-live-refresh'),
                                        "target_family_report_json": str(missing_prior),
                                        "source": "recorded",
                                    }
                                ]
                            }
                        }
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_DYNAMIC_SEARCH_ROOTS", (root,)):
                diagnostics = MODULE.build_missing_prior_family_recovery_diagnostics(
                    missing_later,
                    max_depth=1,
                )

        self.assertEqual(diagnostics["inspection"]["status"], "depth_exhausted")
        selected_recovery_progress = diagnostics["selected_recovery_progress"]
        self.assertEqual(selected_recovery_progress["status"], "blocked")
        self.assertEqual(
            selected_recovery_progress["blocked_report_json"],
            str(missing_root.resolve()),
        )
        blocked_report_diagnostics = diagnostics["inspection"]["terminal_state"]["blocked_report_diagnostics"]
        self.assertEqual(
            blocked_report_diagnostics["missing_prior_family_report_json"],
            str(missing_root.resolve()),
        )

    def test_build_missing_prior_family_report_diagnostics_tracks_shared_prior_progress_for_ambiguous_candidates(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            split_root = root / "split-root"
            split_root.mkdir()
            for name, minute in (("1778584694994395389-2502563", 18), ("1778585443084038342-2523145", 30)):
                candidate_bundle = split_root / name
                candidate_bundle.mkdir()
                candidate_mtime = datetime.datetime(2026, 5, 12, 11, minute, tzinfo=datetime.timezone.utc).timestamp()
                os.utime(candidate_bundle, (candidate_mtime, candidate_mtime))

            missing_root = root / "sq-20260511T1354Z-live-refresh-family.json"
            shared_missing_prior = root / "sq-20260512T1025Z-candidate-limit-live-refresh-family.json"
            ambiguous_missing = root / "sq-20260512T1115Z-candidate-limit-live-refresh-family.json"
            summary_path = root / "sq-20260526T1230Z-candidate-limit-live-refresh-next68-live-guard-summary.json"
            summary_path.write_text(
                json.dumps(
                    {
                        "prior_family_recovery_diagnostics": {
                            "recorded_recovery_commands": [
                                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                                f"{ambiguous_missing} {root / 'sq-20260512T1145Z-candidate-limit-live-refresh'} "
                                "--selection-mode require-command-capture-compatible"
                            ],
                            "selected_recovery_progress": {
                                "recovery_plan_steps": [
                                    {
                                        "command": "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                                        f"{missing_root} {root / 'sq-20260512T1025Z-candidate-limit-live-refresh'} "
                                        "--selection-mode require-command-capture-compatible",
                                        "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                                        "prior_family_report_json": str(missing_root),
                                        "output_prefix": str(root / 'sq-20260512T1025Z-candidate-limit-live-refresh'),
                                        "target_family_report_json": str(shared_missing_prior),
                                        "source": "recorded",
                                    }
                                ]
                            }
                        }
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", (summary_path,)):
                with mock.patch.object(MODULE, "DEFAULT_SPLIT_ROOT", split_root):
                    diagnostics = MODULE.build_missing_prior_family_report_diagnostics(
                        ambiguous_missing,
                        include_selected_recovery_progress=True,
                        selected_recovery_progress_max_depth=8,
                    )

        self.assertIsNone(diagnostics["selected_recovery_step"])
        self.assertIsNone(diagnostics["selected_recovery_progress"])
        self.assertEqual(
            diagnostics["shared_candidate_prior_family_report_json"],
            str(shared_missing_prior.resolve()),
        )
        shared_progress = diagnostics["shared_candidate_prior_family_recovery_progress"]
        self.assertEqual(shared_progress["status"], "blocked")
        self.assertEqual(
            shared_progress["blocked_report_json"],
            str(missing_root.resolve()),
        )

    def test_build_missing_prior_family_report_message_includes_shared_upstream_blocker_for_ambiguous_candidates(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            split_root = root / "split-root"
            split_root.mkdir()
            for name, minute in (("1778584694994395389-2502563", 18), ("1778585443084038342-2523145", 30)):
                candidate_bundle = split_root / name
                candidate_bundle.mkdir()
                candidate_mtime = datetime.datetime(2026, 5, 12, 11, minute, tzinfo=datetime.timezone.utc).timestamp()
                os.utime(candidate_bundle, (candidate_mtime, candidate_mtime))

            missing_root = root / "sq-20260511T1354Z-live-refresh-family.json"
            shared_missing_prior = root / "sq-20260512T1025Z-candidate-limit-live-refresh-family.json"
            ambiguous_missing = root / "sq-20260512T1115Z-candidate-limit-live-refresh-family.json"
            summary_path = root / "sq-20260526T1230Z-candidate-limit-live-refresh-next68-live-guard-summary.json"
            summary_path.write_text(
                json.dumps(
                    {
                        "prior_family_recovery_diagnostics": {
                            "recorded_recovery_commands": [
                                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                                f"{ambiguous_missing} {root / 'sq-20260512T1145Z-candidate-limit-live-refresh'} "
                                "--selection-mode require-command-capture-compatible"
                            ],
                            "selected_recovery_progress": {
                                "recovery_plan_steps": [
                                    {
                                        "command": "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                                        f"{missing_root} {root / 'sq-20260512T1025Z-candidate-limit-live-refresh'} "
                                        "--selection-mode require-command-capture-compatible",
                                        "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                                        "prior_family_report_json": str(missing_root),
                                        "output_prefix": str(root / 'sq-20260512T1025Z-candidate-limit-live-refresh'),
                                        "target_family_report_json": str(shared_missing_prior),
                                        "source": "recorded",
                                    }
                                ]
                            }
                        }
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", (summary_path,)):
                with mock.patch.object(MODULE, "DEFAULT_SPLIT_ROOT", split_root):
                    message = MODULE.build_missing_prior_family_report_message(ambiguous_missing)

        self.assertIn("all candidate recovery commands still converge on the same upstream blocker path", message)
        self.assertIn(str(shared_missing_prior.resolve()), message)
        self.assertIn(str(missing_root.resolve()), message)

    def test_prior_family_recovery_search_paths_include_worklog(self) -> None:
        self.assertIn(
            MODULE.REPO_ROOT / "logs" / "WORKLOG.md",
            MODULE.PRIOR_FAMILY_RECOVERY_SEARCH_PATHS,
        )

    def test_emitted_bundle_was_preexisting_detects_preexisting_split_bundle_path(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            split_root = pathlib.Path(temp_dir) / "split-root"
            split_root.mkdir()
            preexisting_bundle = split_root / "1778494525989976863-103736"
            preexisting_bundle.mkdir()

            self.assertTrue(
                MODULE.emitted_bundle_was_preexisting(
                    str(preexisting_bundle),
                    {preexisting_bundle.resolve()},
                )
            )
            self.assertFalse(
                MODULE.emitted_bundle_was_preexisting(
                    str(split_root / "1778494525989976863-103737"),
                    {preexisting_bundle.resolve()},
                )
            )
            self.assertIsNone(MODULE.emitted_bundle_was_preexisting(None, {preexisting_bundle.resolve()}))


class MainFlowTests(unittest.TestCase):
    def test_main_reports_recorded_rebuild_command_when_prior_family_report_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            missing_prior = root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            docs_path = root / "STATUS.md"
            docs_path.write_text(
                "- Rebuild with `python3 scripts/rebuild_query_expand_broader_family_reports.py "
                "1778646876245304719-4143695 /tmp/sq-20260513T0345Z-candidate-limit-live-refresh-family.json "
                f"{root / 'sq-20260513T0433Z-candidate-limit-live-refresh'} --selection-mode require-command-capture-compatible`\n",
                encoding="utf-8",
            )

            argv = [
                "refresh",
                str(missing_prior),
                str(root / "artifacts" / "sq-refresh"),
                "--rebuild-script",
                str(rebuild_script),
            ]
            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", (docs_path,)):
                with mock.patch.object(MODULE.sys, "argv", argv):
                    with self.assertRaisesRegex(FileNotFoundError, "recorded recovery command") as exc:
                        MODULE.main()

            self.assertIn(str(missing_prior.resolve()), str(exc.exception))
            self.assertIn("scripts/rebuild_query_expand_broader_family_reports.py", str(exc.exception))

    def test_main_reports_nested_recovery_chain_when_prior_family_report_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            missing_prior = root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
            nested_missing_prior = root / "sq-20260513T0345Z-candidate-limit-live-refresh-family.json"
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            docs_path = root / "STATUS.md"
            docs_path.write_text(
                "- Rebuild with `python3 scripts/rebuild_query_expand_broader_family_reports.py "
                f"1778646876245304719-4143695 {nested_missing_prior} "
                f"{root / 'sq-20260513T0433Z-candidate-limit-live-refresh'} --selection-mode require-command-capture-compatible`\n"
                "- Refresh with `python3 -m py_compile scripts/refresh_query_expand_broader_family_from_live_guard.py "
                "tests/test_refresh_query_expand_broader_family_from_live_guard.py && python3 "
                "scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{root / 'sq-20260513T0205Z-candidate-limit-live-refresh-family.json'} "
                f"{root / 'sq-20260513T0345Z-candidate-limit-live-refresh'} --selection-mode require-command-capture-compatible`\n",
                encoding="utf-8",
            )

            argv = [
                "refresh",
                str(missing_prior),
                str(root / "artifacts" / "sq-refresh"),
                "--rebuild-script",
                str(rebuild_script),
            ]
            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", (docs_path,)):
                with mock.patch.object(MODULE.sys, "argv", argv):
                    with self.assertRaisesRegex(FileNotFoundError, "additional missing prior family report") as exc:
                        MODULE.main()

            self.assertIn(str(missing_prior.resolve()), str(exc.exception))
            self.assertIn(str(nested_missing_prior.resolve()), str(exc.exception))
            self.assertIn("scripts/rebuild_query_expand_broader_family_reports.py", str(exc.exception))
            self.assertIn("scripts/refresh_query_expand_broader_family_from_live_guard.py", str(exc.exception))

    def test_main_writes_prior_family_recovery_summary_when_restore_depth_hits_deeper_blocker(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            split_root = root / "split-root"
            split_root.mkdir()
            for name, minute in (("1778598000000000000-1111111", 2), ("1778598292296957676-2861978", 4)):
                candidate_bundle = split_root / name
                candidate_bundle.mkdir()
                candidate_mtime = datetime.datetime(2026, 5, 12, 15, minute, tzinfo=datetime.timezone.utc).timestamp()
                os.utime(candidate_bundle, (candidate_mtime, candidate_mtime))

            existing_prior = root / "sq-20260512T1319Z-candidate-limit-live-refresh-bundle-summary-family.json"
            existing_prior.write_text("{}\n", encoding="utf-8")
            missing_prior = root / "sq-20260512T1451Z-candidate-limit-live-refresh-family.json"
            missing_later = root / "sq-20260512T1616Z-candidate-limit-live-refresh-family.json"
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            docs_path = root / "STATUS.md"
            docs_path.write_text(
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{existing_prior} {root / 'sq-20260512T1439Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n"
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{missing_prior} {root / 'sq-20260512T1616Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n",
                encoding="utf-8",
            )
            output_prefix = root / "artifacts" / "sq-refresh"

            argv = [
                "refresh",
                str(missing_later),
                str(output_prefix),
                "--rebuild-script",
                str(rebuild_script),
                "--restore-missing-prior-family-chain",
                "--restore-missing-prior-family-chain-max-depth",
                "1",
            ]
            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", (docs_path,)):
                with mock.patch.object(MODULE, "DEFAULT_SPLIT_ROOT", split_root):
                    with mock.patch.object(MODULE.sys, "argv", argv):
                        with self.assertRaisesRegex(FileNotFoundError, "configured max depth"):
                            MODULE.main()

            summary = json.loads(
                (output_prefix.parent / "sq-refresh-live-guard-summary.json").read_text(encoding="utf-8")
            )
            self.assertEqual(summary["status"], "missing_prior_family_report")
            self.assertTrue(summary["restore_missing_prior_family_chain_requested"])
            self.assertEqual(summary["restore_missing_prior_family_chain_max_depth"], 1)
            self.assertEqual(summary["restored_prior_family_recovery_step_count"], 0)
            self.assertEqual(
                summary["prior_family_recovery_progress_candidate_sources"],
                ["selected_recovery_progress", "inspection"],
            )
            self.assertTrue(summary["prior_family_recovery_progress_present"])
            self.assertEqual(summary["prior_family_recovery_progress_source"], "selected_recovery_progress")
            self.assertIn("--restore-missing-prior-family-chain-max-depth 2", summary["prior_family_recovery_error"])
            diagnostics = summary["prior_family_recovery_diagnostics"]
            self.assertEqual(diagnostics["inspection"]["status"], "depth_exhausted")
            self.assertEqual(diagnostics["inspection"]["required_depth"], 2)
            self.assertEqual(
                diagnostics["inspection"]["terminal_state"]["report_json"],
                str(missing_prior.resolve()),
            )
            terminal_blocked_report_diagnostics = diagnostics["inspection"]["terminal_state"][
                "blocked_report_diagnostics"
            ]
            self.assertEqual(
                terminal_blocked_report_diagnostics["missing_prior_family_report_json"],
                str(missing_prior.resolve()),
            )
            self.assertEqual(terminal_blocked_report_diagnostics["recovery_command_candidate_count"], 2)
            self.assertEqual(terminal_blocked_report_diagnostics["inferred_local_rebuild_command_count"], 2)
            self.assertEqual(diagnostics["inferred_local_rebuild_command_count"], 0)
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_diagnostics_source"],
                "inspection.terminal_blocked_report_diagnostics",
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_diagnostics_candidate_sources"],
                ["inspection.terminal_blocked_report_diagnostics"],
            )
            self.assertTrue(summary["prior_family_recovery_blocked_report_diagnostics_present"])
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_missing_prior_family_report_json"],
                str(missing_prior.resolve()),
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_command_candidate_count"],
                2,
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_inferred_local_rebuild_command_count"],
                2,
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recorded_recovery_commands"],
                [],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_dependency_chain_lines"],
                [],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_progress_candidate_sources"],
                ["shared_candidate_prior_family_recovery_progress"],
            )
            self.assertTrue(summary["prior_family_recovery_blocked_report_recovery_progress_present"])
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_progress_source"],
                "shared_candidate_prior_family_recovery_progress",
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_status"],
                "existing_root",
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_existing_root_report_json"],
                str(existing_prior.resolve()),
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_report_json_chain"],
                [
                    str(existing_prior.resolve()),
                    str((root / 'sq-20260512T1439Z-candidate-limit-live-refresh-family.json').resolve()),
                ],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_plan_step_count"],
                1,
            )
            self.assertIn(
                "1778598000000000000-1111111",
                summary["prior_family_recovery_blocked_report_inferred_local_rebuild_commands"][0],
            )
            self.assertIn(
                "1778598292296957676-2861978",
                summary["prior_family_recovery_blocked_report_inferred_local_rebuild_commands"][1],
            )

    def test_main_carries_dependency_chain_truncation_into_prior_family_recovery_error(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            chain_reports = [
                root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json",
                root / "sq-20260513T0345Z-candidate-limit-live-refresh-family.json",
                root / "sq-20260513T0205Z-candidate-limit-live-refresh-family.json",
                root / "sq-20260513T0009Z-candidate-limit-live-refresh-family.json",
                root / "sq-20260512T2207Z-candidate-limit-live-refresh-family.json",
                root / "sq-20260512T2010Z-candidate-limit-live-refresh-family.json",
                root / "sq-20260512T1809Z-candidate-limit-live-refresh-family.json",
                root / "sq-20260512T1616Z-candidate-limit-live-refresh-family.json",
            ]
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            docs_path = root / "STATUS.md"
            docs_lines = []
            for missing_report, prior_report in zip(chain_reports, chain_reports[1:]):
                output_prefix_for_missing = pathlib.Path(str(missing_report).removesuffix("-family.json"))
                docs_lines.append(
                    "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                    f"{prior_report} {output_prefix_for_missing} --selection-mode require-command-capture-compatible`"
                )
            docs_path.write_text("\n".join(docs_lines) + "\n", encoding="utf-8")
            output_prefix = root / "artifacts" / "sq-refresh"

            argv = [
                "refresh",
                str(chain_reports[0]),
                str(output_prefix),
                "--rebuild-script",
                str(rebuild_script),
                "--restore-missing-prior-family-chain",
                "--restore-missing-prior-family-chain-max-depth",
                "1",
            ]
            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", (docs_path,)):
                with mock.patch.object(MODULE.sys, "argv", argv):
                    with self.assertRaisesRegex(FileNotFoundError, "configured max depth"):
                        MODULE.main()

            summary = json.loads(
                (output_prefix.parent / "sq-refresh-live-guard-summary.json").read_text(encoding="utf-8")
            )
            expected_truncation_line = (
                "  - ... dependency chain truncated after 6 recorded step(s); continue inspecting from "
                f"{chain_reports[6].resolve()}"
            )
            self.assertEqual(
                summary["prior_family_recovery_diagnostics"]["dependency_chain_lines"][-1],
                expected_truncation_line,
            )
            self.assertIn(expected_truncation_line, summary["prior_family_recovery_error"])

    def test_main_writes_prior_family_recovery_summary_when_restore_depth_reaches_blocked_root(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            split_root = root / "split-root"
            split_root.mkdir()
            for name, minute in (("1778598000000000000-1111111", 2), ("1778598292296957676-2861978", 4)):
                candidate_bundle = split_root / name
                candidate_bundle.mkdir()
                candidate_mtime = datetime.datetime(2026, 5, 12, 15, minute, tzinfo=datetime.timezone.utc).timestamp()
                os.utime(candidate_bundle, (candidate_mtime, candidate_mtime))

            existing_prior = root / "sq-20260512T1319Z-candidate-limit-live-refresh-bundle-summary-family.json"
            existing_prior.write_text("{}\n", encoding="utf-8")
            missing_prior = root / "sq-20260512T1451Z-candidate-limit-live-refresh-family.json"
            missing_later = root / "sq-20260512T1616Z-candidate-limit-live-refresh-family.json"
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            docs_path = root / "STATUS.md"
            docs_path.write_text(
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{existing_prior} {root / 'sq-20260512T1439Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n"
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{missing_prior} {root / 'sq-20260512T1616Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n",
                encoding="utf-8",
            )
            output_prefix = root / "artifacts" / "sq-refresh"

            argv = [
                "refresh",
                str(missing_later),
                str(output_prefix),
                "--rebuild-script",
                str(rebuild_script),
                "--restore-missing-prior-family-chain",
                "--restore-missing-prior-family-chain-max-depth",
                "2",
            ]
            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", (docs_path,)):
                with mock.patch.object(MODULE, "DEFAULT_SPLIT_ROOT", split_root):
                    with mock.patch.object(MODULE.sys, "argv", argv):
                        with self.assertRaisesRegex(FileNotFoundError, str(missing_prior.resolve())):
                            MODULE.main()

            summary = json.loads(
                (output_prefix.parent / "sq-refresh-live-guard-summary.json").read_text(encoding="utf-8")
            )
            self.assertEqual(summary["status"], "missing_prior_family_report")
            self.assertTrue(summary["restore_missing_prior_family_chain_requested"])
            self.assertEqual(summary["restore_missing_prior_family_chain_max_depth"], 2)
            self.assertEqual(summary["restored_prior_family_recovery_step_count"], 0)
            self.assertEqual(
                summary["prior_family_recovery_progress_candidate_sources"],
                ["selected_recovery_progress", "inspection"],
            )
            self.assertTrue(summary["prior_family_recovery_progress_present"])
            self.assertEqual(summary["prior_family_recovery_progress_source"], "selected_recovery_progress")
            self.assertIn("1778598000000000000-1111111", summary["prior_family_recovery_error"])
            self.assertIn("1778598292296957676-2861978", summary["prior_family_recovery_error"])
            diagnostics = summary["prior_family_recovery_diagnostics"]
            self.assertEqual(diagnostics["inspection"]["status"], "blocked")
            self.assertEqual(
                diagnostics["inspection"]["blocked_report_json"],
                str(missing_prior.resolve()),
            )
            self.assertIn("1778598000000000000-1111111", diagnostics["inspection"]["error_message"])
            self.assertIn("1778598292296957676-2861978", diagnostics["inspection"]["error_message"])
            blocked_report_diagnostics = diagnostics["inspection"]["blocked_report_diagnostics"]
            self.assertEqual(
                blocked_report_diagnostics["missing_prior_family_report_json"],
                str(missing_prior.resolve()),
            )
            self.assertEqual(blocked_report_diagnostics["recovery_command_candidate_count"], 2)
            self.assertEqual(blocked_report_diagnostics["inferred_local_rebuild_command_count"], 2)
            self.assertEqual(diagnostics["inferred_local_rebuild_command_count"], 0)
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_diagnostics_source"],
                "inspection.blocked_report_diagnostics",
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_diagnostics_candidate_sources"],
                ["inspection.blocked_report_diagnostics"],
            )
            self.assertTrue(summary["prior_family_recovery_blocked_report_diagnostics_present"])
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_missing_prior_family_report_json"],
                str(missing_prior.resolve()),
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_command_candidate_count"],
                2,
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_inferred_local_rebuild_command_count"],
                2,
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recorded_recovery_commands"],
                [],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_dependency_chain_lines"],
                [],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_progress_candidate_sources"],
                ["shared_candidate_prior_family_recovery_progress"],
            )
            self.assertTrue(summary["prior_family_recovery_blocked_report_recovery_progress_present"])
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_progress_source"],
                "shared_candidate_prior_family_recovery_progress",
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_status"],
                "existing_root",
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_existing_root_report_json"],
                str(existing_prior.resolve()),
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_report_json_chain"],
                [
                    str(existing_prior.resolve()),
                    str((root / 'sq-20260512T1439Z-candidate-limit-live-refresh-family.json').resolve()),
                ],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_plan_step_count"],
                1,
            )
            self.assertIn(
                "1778598000000000000-1111111",
                summary["prior_family_recovery_blocked_report_inferred_local_rebuild_commands"][0],
            )
            self.assertIn(
                "1778598292296957676-2861978",
                summary["prior_family_recovery_blocked_report_inferred_local_rebuild_commands"][1],
            )
            self.assertTrue(summary["prior_family_recovery_reconstruction_present"])
            self.assertEqual(
                [segment["source"] for segment in summary["prior_family_recovery_reconstruction_segments"]],
                [
                    "prior_family_recovery_blocked_report_recovery",
                    "prior_family_recovery_blocked_report_inferred_local_rebuild_commands",
                    "prior_family_recovery",
                ],
            )
            self.assertEqual(summary["prior_family_recovery_reconstruction_command_count"], 4)
            self.assertEqual(
                summary["prior_family_recovery_reconstruction_segments"][0]["report_json_chain"],
                [
                    str(existing_prior.resolve()),
                    str((root / 'sq-20260512T1439Z-candidate-limit-live-refresh-family.json').resolve()),
                ],
            )
            reconstruction_segments = summary["prior_family_recovery_reconstruction_segments"]
            self.assertFalse(reconstruction_segments[0].get("ambiguous", False))
            self.assertTrue(reconstruction_segments[1]["ambiguous"])
            self.assertEqual(
                reconstruction_segments[1]["target_report_json"],
                str(missing_prior.resolve()),
            )
            self.assertFalse(reconstruction_segments[2].get("ambiguous", False))
            self.assertEqual(
                summary["prior_family_recovery_reconstruction_executable_command_count"],
                4,
            )
            self.assertEqual(
                summary["prior_family_recovery_reconstruction_ambiguous_segment_count"],
                1,
            )
            self.assertTrue(summary["prior_family_recovery_reconstruction_requires_manual_choice"])
            self.assertTrue(summary["prior_family_recovery_reconstruction_requires_manual_intervention"])
            self.assertEqual(
                summary["prior_family_recovery_reconstruction_auto_runnable_command_count"],
                1,
            )
            self.assertEqual(
                summary["prior_family_recovery_reconstruction_first_manual_intervention_segment_index"],
                2,
            )
            self.assertEqual(
                summary["prior_family_recovery_reconstruction_first_manual_intervention_source"],
                "prior_family_recovery_blocked_report_inferred_local_rebuild_commands",
            )
            self.assertEqual(
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_source_names"
                ],
                ["prior_family_recovery_blocked_report_inferred_local_rebuild_commands"],
            )
            self.assertTrue(
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_manual_choice_required"
                ]
            )
            self.assertEqual(
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_auto_runnable_command_count_before"
                ],
                1,
            )
            self.assertEqual(
                summary["prior_family_recovery_reconstruction_first_manual_intervention_status"],
                "blocked",
            )
            self.assertEqual(
                summary["prior_family_recovery_reconstruction_first_manual_intervention_command_count"],
                2,
            )
            self.assertEqual(
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_report_json_chain_summary"
                ],
                f"{(root / 'sq-20260512T1439Z-candidate-limit-live-refresh-family.json').resolve()} -> {missing_prior.resolve()} (2 command(s))",
            )
            self.assertEqual(
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_prerequisite_report_json_count"
                ],
                1,
            )
            self.assertEqual(
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_produced_report_json_count"
                ],
                1,
            )
            self.assertEqual(
                summary["prior_family_recovery_reconstruction_first_manual_intervention_reasons"],
                ["manual_choice_required"],
            )
            self.assertEqual(
                summary["prior_family_recovery_reconstruction_first_manual_intervention_target_report_json"],
                str(missing_prior.resolve()),
            )
            self.assertEqual(
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_executable_command_count"
                ],
                2,
            )
            self.assertEqual(
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_executable_commands"
                ],
                summary["prior_family_recovery_reconstruction_executable_commands"][1:3],
            )
            self.assertIn(
                "--restore-missing-prior-family-chain --restore-missing-prior-family-chain-max-depth 2",
                summary["prior_family_recovery_reconstruction_executable_commands"][0],
            )
            self.assertEqual(
                summary["prior_family_recovery_reconstruction_auto_runnable_commands"],
                [summary["prior_family_recovery_reconstruction_executable_commands"][0]],
            )
            self.assertEqual(
                summary["prior_family_recovery_reconstruction_executable_commands"][1],
                summary["prior_family_recovery_reconstruction_commands"][1],
            )
            self.assertEqual(
                summary["prior_family_recovery_reconstruction_executable_commands"][2],
                summary["prior_family_recovery_reconstruction_commands"][2],
            )
            self.assertIn(
                "--restore-missing-prior-family-chain --restore-missing-prior-family-chain-max-depth 2",
                summary["prior_family_recovery_reconstruction_executable_commands"][3],
            )
            self.assertIn(
                "1778598000000000000-1111111",
                summary["prior_family_recovery_reconstruction_commands"][1],
            )
            self.assertIn(
                "1778598292296957676-2861978",
                summary["prior_family_recovery_reconstruction_commands"][2],
            )
            self.assertTrue(summary["prior_family_recovery_reconstruction_script_present"])
            reconstruction_script_path = pathlib.Path(
                summary["prior_family_recovery_reconstruction_script_path"]
            )
            self.assertTrue(reconstruction_script_path.exists())
            self.assertTrue(os.access(reconstruction_script_path, os.X_OK))
            reconstruction_script = reconstruction_script_path.read_text(encoding="utf-8")
            self.assertIn("#!/usr/bin/env bash", reconstruction_script)
            self.assertIn(
                summary["prior_family_recovery_reconstruction_executable_commands"][0],
                reconstruction_script,
            )
            self.assertIn(
                f"#   {summary['prior_family_recovery_reconstruction_executable_commands'][1]}",
                reconstruction_script,
            )
            self.assertIn(
                f"#   {summary['prior_family_recovery_reconstruction_executable_commands'][2]}",
                reconstruction_script,
            )
            self.assertIn(
                "# Manual intervention checkpoint executable command count: 2",
                reconstruction_script,
            )
            self.assertIn("# Manual intervention segment status: blocked", reconstruction_script)
            self.assertIn("# Manual intervention segment command count: 2", reconstruction_script)
            self.assertIn(
                f"# Manual intervention report chain: {(root / 'sq-20260512T1439Z-candidate-limit-live-refresh-family.json').resolve()} -> {missing_prior.resolve()} (2 command(s))",
                reconstruction_script,
            )
            self.assertIn(
                "# First manual intervention checkpoint: segment 2 (prior_family_recovery_blocked_report_inferred_local_rebuild_commands)",
                reconstruction_script,
            )
            self.assertIn("# Manual intervention reason(s): manual_choice_required", reconstruction_script)
            self.assertIn(
                f"# Manual intervention target report: {missing_prior.resolve()}",
                reconstruction_script,
            )
            self.assertIn("manual choice required for reconstruction segment 2", reconstruction_script)
            self.assertIn("exit 1", reconstruction_script)
            self.assertTrue(summary["prior_family_recovery_document_present"])
            recovery_document_path = pathlib.Path(summary["prior_family_recovery_document_path"])
            self.assertTrue(recovery_document_path.exists())
            recovery_document = recovery_document_path.read_text(encoding="utf-8")
            self.assertIn("# Prior family recovery handoff", recovery_document)
            self.assertIn(
                str(existing_prior.resolve()),
                recovery_document,
            )
            self.assertIn(
                str(missing_prior.resolve()),
                recovery_document,
            )
            self.assertIn("## Reconstruction segments", recovery_document)
            self.assertIn("## Recovery plan steps", recovery_document)
            self.assertIn("## First manual intervention checkpoint", recovery_document)
            self.assertIn("First manual intervention segment: `2`", recovery_document)
            self.assertIn("First manual intervention status: `blocked`", recovery_document)
            self.assertIn("First manual intervention command count: `2`", recovery_document)
            self.assertIn(
                f"First manual intervention report chain: `{(root / 'sq-20260512T1439Z-candidate-limit-live-refresh-family.json').resolve()} -> {missing_prior.resolve()} (2 command(s))`",
                recovery_document,
            )
            self.assertIn("First manual intervention report chain entries:", recovery_document)
            self.assertIn(
                f"  - `{(root / 'sq-20260512T1439Z-candidate-limit-live-refresh-family.json').resolve()}`",
                recovery_document,
            )
            self.assertIn(f"  - `{missing_prior.resolve()}`", recovery_document)
            self.assertIn("Prerequisite report count: `1`", recovery_document)
            self.assertIn("Prerequisite reports:", recovery_document)
            self.assertIn("Produced report count: `1`", recovery_document)
            self.assertIn("Produced reports:", recovery_document)
            self.assertIn("Checkpoint executable command count: `2`", recovery_document)
            self.assertIn(
                str(missing_prior.resolve()),
                recovery_document,
            )
            self.assertIn(
                summary["prior_family_recovery_reconstruction_script_path"],
                recovery_document,
            )
            self.assertTrue(
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_summary_present"
                ]
            )
            checkpoint_summary_path = pathlib.Path(
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_summary_path"
                ]
            )
            self.assertTrue(checkpoint_summary_path.exists())
            checkpoint_summary = json.loads(checkpoint_summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                checkpoint_summary["segment_index"],
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_segment_index"
                ],
            )
            self.assertEqual(
                checkpoint_summary["source"],
                summary["prior_family_recovery_reconstruction_first_manual_intervention_source"],
            )
            self.assertEqual(
                checkpoint_summary["source_names"],
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_source_names"
                ],
            )
            self.assertEqual(
                checkpoint_summary["status"],
                summary["prior_family_recovery_reconstruction_first_manual_intervention_status"],
            )
            self.assertEqual(
                checkpoint_summary["command_count"],
                summary["prior_family_recovery_reconstruction_first_manual_intervention_command_count"],
            )
            self.assertEqual(
                checkpoint_summary["report_json_chain_summary"],
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_report_json_chain_summary"
                ],
            )
            self.assertEqual(
                checkpoint_summary["report_json_chain"],
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_report_json_chain"
                ],
            )
            self.assertEqual(
                checkpoint_summary["report_json_chain_count"],
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_report_json_chain_count"
                ],
            )
            self.assertEqual(
                checkpoint_summary["root_report_json"],
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_root_report_json"
                ],
            )
            self.assertEqual(
                checkpoint_summary["root_report_json_exists"],
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_root_report_json_exists"
                ],
            )
            self.assertEqual(
                checkpoint_summary["target_report_json_exists"],
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_target_report_json_exists"
                ],
            )
            self.assertEqual(
                checkpoint_summary["primary_blocked_prerequisite_report_json_exists"],
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_primary_blocked_prerequisite_report_json_exists"
                ],
            )
            self.assertFalse(checkpoint_summary["bundle_summary_detour_present"])
            self.assertEqual(
                checkpoint_summary["prerequisite_report_json_count"],
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_prerequisite_report_json_count"
                ],
            )
            self.assertEqual(
                checkpoint_summary["prerequisite_report_jsons"],
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_prerequisite_report_jsons"
                ],
            )
            self.assertEqual(
                checkpoint_summary["produced_report_json_count"],
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_produced_report_json_count"
                ],
            )
            self.assertEqual(
                checkpoint_summary["produced_report_jsons"],
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_produced_report_jsons"
                ],
            )
            self.assertEqual(
                checkpoint_summary["checkpoint_status"],
                "manual_choice_required",
            )
            self.assertEqual(
                checkpoint_summary["target_report_json"],
                str(missing_prior.resolve()),
            )
            self.assertEqual(
                checkpoint_summary["reconstruction_script_path"],
                summary["prior_family_recovery_reconstruction_script_path"],
            )
            self.assertEqual(
                checkpoint_summary["recovery_document_path"],
                summary["prior_family_recovery_document_path"],
            )
            self.assertEqual(
                checkpoint_summary["blocked_report_diagnostics"]["missing_prior_family_report_json"],
                str(missing_prior.resolve()),
            )
            self.assertEqual(
                checkpoint_summary["blocked_report_diagnostics"]["recovery_command_candidate_count"],
                2,
            )
            self.assertEqual(
                checkpoint_summary["blocked_report_diagnostics"]["inferred_local_rebuild_command_count"],
                2,
            )
            self.assertEqual(
                checkpoint_summary["blocked_report_diagnostics"]["recorded_recovery_commands"],
                [],
            )
            self.assertEqual(
                checkpoint_summary["blocked_report_diagnostics"]["dependency_chain_lines"],
                [],
            )
            self.assertEqual(
                checkpoint_summary["blocked_report_recovery_progress"]["source"],
                "shared_candidate_prior_family_recovery_progress",
            )
            self.assertEqual(
                checkpoint_summary["blocked_report_recovery_progress"]["status"],
                "existing_root",
            )
            self.assertEqual(
                checkpoint_summary["blocked_report_recovery_progress"]["existing_root_report_json"],
                str(existing_prior.resolve()),
            )
            self.assertEqual(
                checkpoint_summary["blocked_report_recovery_progress"]["report_json_chain"],
                [
                    str(existing_prior.resolve()),
                    str((root / 'sq-20260512T1439Z-candidate-limit-live-refresh-family.json').resolve()),
                ],
            )
            self.assertEqual(
                checkpoint_summary["blocked_report_recovery_progress"]["plan_step_count"],
                1,
            )
            self.assertIn(
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_summary_path"
                ],
                recovery_document,
            )

    def test_main_writes_shared_prior_progress_inside_ambiguous_recovery_summary(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            split_root = root / "split-root"
            split_root.mkdir()
            for name, minute in (("1778584694994395389-2502563", 18), ("1778585443084038342-2523145", 30)):
                candidate_bundle = split_root / name
                candidate_bundle.mkdir()
                candidate_mtime = datetime.datetime(2026, 5, 12, 11, minute, tzinfo=datetime.timezone.utc).timestamp()
                os.utime(candidate_bundle, (candidate_mtime, candidate_mtime))

            missing_root = root / "sq-20260511T1354Z-live-refresh-family.json"
            shared_missing_prior = root / "sq-20260512T1025Z-candidate-limit-live-refresh-family.json"
            ambiguous_missing = root / "sq-20260512T1115Z-candidate-limit-live-refresh-family.json"
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            summary_path = root / "sq-20260526T1230Z-candidate-limit-live-refresh-next68-live-guard-summary.json"
            summary_path.write_text(
                json.dumps(
                    {
                        "prior_family_recovery_diagnostics": {
                            "recorded_recovery_commands": [
                                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                                f"{ambiguous_missing} {root / 'sq-20260512T1145Z-candidate-limit-live-refresh'} "
                                "--selection-mode require-command-capture-compatible"
                            ],
                            "selected_recovery_progress": {
                                "recovery_plan_steps": [
                                    {
                                        "command": "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                                        f"{missing_root} {root / 'sq-20260512T1025Z-candidate-limit-live-refresh'} "
                                        "--selection-mode require-command-capture-compatible",
                                        "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                                        "prior_family_report_json": str(missing_root),
                                        "output_prefix": str(root / 'sq-20260512T1025Z-candidate-limit-live-refresh'),
                                        "target_family_report_json": str(shared_missing_prior),
                                        "source": "recorded",
                                    }
                                ]
                            }
                        }
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
            output_prefix = root / "artifacts" / "sq-refresh"

            argv = [
                "refresh",
                str(ambiguous_missing),
                str(output_prefix),
                "--rebuild-script",
                str(rebuild_script),
                "--restore-missing-prior-family-chain",
                "--restore-missing-prior-family-chain-max-depth",
                "2",
            ]
            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", (summary_path,)):
                with mock.patch.object(MODULE, "DEFAULT_SPLIT_ROOT", split_root):
                    with mock.patch.object(MODULE.sys, "argv", argv):
                        with self.assertRaisesRegex(FileNotFoundError, str(ambiguous_missing.resolve())):
                            MODULE.main()

            summary = json.loads(
                (output_prefix.parent / "sq-refresh-live-guard-summary.json").read_text(encoding="utf-8")
            )
            diagnostics = summary["prior_family_recovery_diagnostics"]
            self.assertIsNone(diagnostics["selected_recovery_step"])
            self.assertIsNone(diagnostics["selected_recovery_progress"])
            self.assertEqual(
                diagnostics["shared_candidate_prior_family_report_json"],
                str(shared_missing_prior.resolve()),
            )
            shared_progress = diagnostics["shared_candidate_prior_family_recovery_progress"]
            self.assertEqual(shared_progress["status"], "blocked")
            self.assertEqual(
                shared_progress["blocked_report_json"],
                str(missing_root.resolve()),
            )
            self.assertIn(
                "all candidate recovery commands still converge on the same upstream blocker path",
                summary["prior_family_recovery_error"],
            )
            self.assertIn(str(shared_missing_prior.resolve()), summary["prior_family_recovery_error"])
            self.assertIn(str(missing_root.resolve()), summary["prior_family_recovery_error"])

    def test_main_writes_selected_progress_inside_recovery_summary(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            missing_root = root / "sq-20260512T1025Z-candidate-limit-live-refresh-family.json"
            missing_prior = root / "sq-20260512T1115Z-candidate-limit-live-refresh-family.json"
            missing_later = root / "sq-20260512T1616Z-candidate-limit-live-refresh-family.json"
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            docs_path = root / "STATUS.md"
            docs_path.write_text(
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{missing_root} {root / 'sq-20260512T1115Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n"
                "- Refresh with `python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{missing_prior} {root / 'sq-20260512T1616Z-candidate-limit-live-refresh'} "
                "--selection-mode require-command-capture-compatible`\n",
                encoding="utf-8",
            )
            output_prefix = root / "artifacts" / "sq-refresh"

            argv = [
                "refresh",
                str(missing_later),
                str(output_prefix),
                "--rebuild-script",
                str(rebuild_script),
                "--restore-missing-prior-family-chain",
                "--restore-missing-prior-family-chain-max-depth",
                "1",
            ]
            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", (docs_path,)):
                with mock.patch.object(MODULE.sys, "argv", argv):
                    with self.assertRaisesRegex(FileNotFoundError, str(missing_root.resolve())):
                        MODULE.main()

            summary = json.loads(
                (output_prefix.parent / "sq-refresh-live-guard-summary.json").read_text(encoding="utf-8")
            )
            diagnostics = summary["prior_family_recovery_diagnostics"]
            selected_recovery_step = diagnostics["selected_recovery_step"]
            self.assertEqual(
                selected_recovery_step["prior_family_report_json"],
                str(missing_prior.resolve()),
            )
            selected_recovery_progress = diagnostics["selected_recovery_progress"]
            self.assertEqual(selected_recovery_progress["status"], "blocked")
            self.assertEqual(
                selected_recovery_progress["blocked_report_json"],
                str(missing_root.resolve()),
            )
            self.assertEqual(
                summary["prior_family_recovery_report_json_chain"],
                [
                    str(missing_root.resolve()),
                    str(missing_prior.resolve()),
                    str(missing_later.resolve()),
                ],
            )
            self.assertEqual(
                summary["prior_family_recovery_progress_candidate_sources"],
                ["selected_recovery_progress", "inspection"],
            )
            self.assertTrue(summary["prior_family_recovery_progress_present"])
            self.assertEqual(summary["prior_family_recovery_progress_source"], "selected_recovery_progress")
            self.assertEqual(summary["prior_family_recovery_plan_step_count"], 2)
            self.assertEqual(
                [step["target_family_report_json"] for step in summary["prior_family_recovery_plan_steps"]],
                [
                    str(missing_prior.resolve()),
                    str(missing_later.resolve()),
                ],
            )
            self.assertEqual(
                summary["prior_family_recovery_commands"],
                [
                    "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                    f"{missing_root} {root / 'sq-20260512T1115Z-candidate-limit-live-refresh'} "
                    "--selection-mode require-command-capture-compatible",
                    "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                    f"{missing_prior} {root / 'sq-20260512T1616Z-candidate-limit-live-refresh'} "
                    "--selection-mode require-command-capture-compatible",
                ],
            )
            self.assertEqual(summary["prior_family_recovery_step_source_counts"], {"recorded": 2})
            self.assertEqual(
                summary["prior_family_recovery_recorded_target_family_report_jsons"],
                [
                    str(missing_prior.resolve()),
                    str(missing_later.resolve()),
                ],
            )
            self.assertEqual(summary["prior_family_recovery_inferred_target_family_report_jsons"], [])
            self.assertEqual(summary["prior_family_recovery_status"], "blocked")
            self.assertEqual(
                summary["prior_family_recovery_start_report_json"],
                str(missing_later.resolve()),
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_json"],
                str(missing_root.resolve()),
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_diagnostics_source"],
                "inspection.terminal_blocked_report_diagnostics",
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_diagnostics_candidate_sources"],
                ["inspection.terminal_blocked_report_diagnostics"],
            )
            self.assertTrue(summary["prior_family_recovery_blocked_report_diagnostics_present"])
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_missing_prior_family_report_json"],
                str(missing_root.resolve()),
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_command_candidate_count"],
                0,
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recorded_recovery_commands"],
                [],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_inferred_local_rebuild_commands"],
                [],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_dependency_chain_lines"],
                [],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_progress_candidate_sources"],
                [],
            )
            self.assertFalse(summary["prior_family_recovery_blocked_report_recovery_progress_present"])
            self.assertNotIn(
                "prior_family_recovery_blocked_report_recovery_progress_source",
                summary,
            )
            self.assertNotIn(
                "prior_family_recovery_blocked_report_recovery_plan_step_count",
                summary,
            )
            self.assertIn(
                str(missing_root.resolve()),
                summary["prior_family_recovery_error_message"],
            )
            self.assertIn(
                str(missing_later.resolve()),
                summary["prior_family_recovery_report_json_chain_summary"],
            )

    def test_write_prior_family_recovery_failure_summary_marks_blocked_report_progress_absent_without_diagnostics(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            summary_path = root / "sq-refresh-live-guard-summary.json"
            prior_family_report_json = root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
            existing_root = root / "sq-20260513T0205Z-candidate-limit-live-refresh-family.json"
            diagnostics = {
                "inspection": {
                    "status": "existing_root",
                    "start_report_json": str(prior_family_report_json.resolve()),
                    "configured_max_depth": 1,
                    "recovery_plan_steps": [],
                    "existing_root_report_json": str(existing_root.resolve()),
                },
                "selected_recovery_progress": {
                    "status": "existing_root",
                    "start_report_json": str(prior_family_report_json.resolve()),
                    "configured_max_depth": 8,
                    "recovery_plan_steps": [],
                    "existing_root_report_json": str(existing_root.resolve()),
                },
            }

            with mock.patch.object(
                MODULE,
                "build_missing_prior_family_recovery_diagnostics",
                return_value=diagnostics,
            ):
                MODULE.write_prior_family_recovery_failure_summary(
                    summary_path=summary_path,
                    prior_family_report_json=prior_family_report_json,
                    restore_missing_prior_family_chain_requested=True,
                    restore_missing_prior_family_chain_max_depth=1,
                    restored_prior_family_recovery_steps=[],
                    error_message="missing prior family report json",
                )

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                summary["prior_family_recovery_progress_candidate_sources"],
                ["selected_recovery_progress", "inspection"],
            )
            self.assertTrue(summary["prior_family_recovery_progress_present"])
            self.assertEqual(summary["prior_family_recovery_progress_source"], "selected_recovery_progress")
            self.assertEqual(summary["prior_family_recovery_blocked_report_diagnostics_candidate_sources"], [])
            self.assertFalse(summary["prior_family_recovery_blocked_report_diagnostics_present"])
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_progress_candidate_sources"],
                [],
            )
            self.assertFalse(summary["prior_family_recovery_blocked_report_recovery_progress_present"])
            self.assertNotIn(
                "prior_family_recovery_blocked_report_recovery_progress_source",
                summary,
            )

    def test_write_prior_family_recovery_failure_summary_ignores_empty_progress_placeholders(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            summary_path = root / "sq-refresh-live-guard-summary.json"
            prior_family_report_json = root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
            diagnostics = {
                "inspection": {},
                "selected_recovery_progress": {},
                "shared_candidate_prior_family_recovery_progress": {},
            }

            with mock.patch.object(
                MODULE,
                "build_missing_prior_family_recovery_diagnostics",
                return_value=diagnostics,
            ):
                MODULE.write_prior_family_recovery_failure_summary(
                    summary_path=summary_path,
                    prior_family_report_json=prior_family_report_json,
                    restore_missing_prior_family_chain_requested=True,
                    restore_missing_prior_family_chain_max_depth=1,
                    restored_prior_family_recovery_steps=[],
                    error_message="missing prior family report json",
                )

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(summary["prior_family_recovery_progress_candidate_sources"], [])
            self.assertFalse(summary["prior_family_recovery_progress_present"])
            self.assertNotIn("prior_family_recovery_progress_source", summary)

    def test_promote_recovery_progress_command_evidence_into_blocked_report_diagnostics_backfills_empty_command_fields(self) -> None:
        blocked_report = pathlib.Path("/tmp/sq-20260511T1354Z-live-refresh-family.json")
        existing_root = pathlib.Path("/tmp/sq-20260510T2330Z-live-refresh-family.json")
        recorded_command = (
            "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
            f"{existing_root} /tmp/sq-20260511T1405Z-live-refresh --selection-mode require-command-capture-compatible"
        )
        inferred_command = (
            "python3 scripts/rebuild_query_expand_broader_family_reports.py "
            f"1778646876245304719-4143695 {existing_root} /tmp/sq-20260511T1405Z-live-refresh "
            "--selection-mode require-command-capture-compatible"
        )
        progress = MODULE.annotate_recovery_progress(
            {
                "status": "blocked",
                "start_report_json": "/tmp/sq-20260513T0433Z-candidate-limit-live-refresh-family.json",
                "blocked_report_json": str(blocked_report),
                "recovery_plan_steps": [
                    {
                        "command": recorded_command,
                        "target_family_report_json": str(blocked_report),
                        "source": "recorded",
                    },
                    {
                        "command": inferred_command,
                        "target_family_report_json": str(blocked_report),
                        "source": "inferred_local_split_bundle",
                    },
                ],
            }
        )

        promoted = MODULE.promote_recovery_progress_command_evidence_into_blocked_report_diagnostics(
            {
                "missing_prior_family_report_json": str(blocked_report),
                "missing_prior_family_report_exists": False,
                "recovery_command_candidate_count": 0,
                "recorded_recovery_command_count": 0,
                "inferred_local_rebuild_command_count": 0,
                "recorded_recovery_commands": [],
                "inferred_local_rebuild_commands": [],
                "dependency_chain_lines": [],
            },
            progress,
        )

        self.assertEqual(promoted["missing_prior_family_report_json"], str(blocked_report.resolve()))
        self.assertFalse(promoted["missing_prior_family_report_exists"])
        self.assertEqual(promoted["recovery_command_candidate_count"], 2)
        self.assertEqual(promoted["recorded_recovery_command_count"], 1)
        self.assertEqual(promoted["inferred_local_rebuild_command_count"], 1)
        self.assertEqual(promoted["recorded_recovery_commands"], [recorded_command])
        self.assertEqual(promoted["inferred_local_rebuild_commands"], [inferred_command])

    def test_promote_recovery_progress_command_evidence_into_blocked_report_diagnostics_backfills_missing_record_provenance_when_commands_already_exist(self) -> None:
        blocked_report = pathlib.Path("/tmp/sq-20260511T1354Z-live-refresh-family.json")
        next_output = pathlib.Path("/tmp/sq-20260511T1405Z-live-refresh")
        recovery_path = pathlib.Path(
            "/tmp/sq-20260528T2012Z-candidate-limit-live-refresh-next118-live-guard-recovery.md"
        )
        recorded_command = (
            "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
            f"{blocked_report} {next_output} --selection-mode require-command-capture-compatible"
        )
        recorded_command_record = {
            "command": recorded_command,
            "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
            "prior_family_report_json": str(blocked_report.resolve()),
            "output_prefix": str(next_output.resolve()),
            "target_family_report_json": str(
                pathlib.Path("/tmp/sq-20260511T1405Z-live-refresh-family.json").resolve()
            ),
            "source": "recorded",
            "search_path": str(pathlib.Path("/tmp/sq-refresh-live-guard-summary.json").resolve()),
            "source_path": str(recovery_path.resolve()),
        }
        progress = MODULE.annotate_recovery_progress(
            {
                "status": "blocked",
                "start_report_json": "/tmp/sq-20260513T0433Z-candidate-limit-live-refresh-family.json",
                "blocked_report_json": str(blocked_report),
                "recovery_plan_steps": [
                    {
                        "command": recorded_command,
                        "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                        "prior_family_report_json": str(blocked_report.resolve()),
                        "output_prefix": str(next_output.resolve()),
                        "target_family_report_json": str(
                            pathlib.Path("/tmp/sq-20260511T1405Z-live-refresh-family.json").resolve()
                        ),
                        "source": "recorded",
                    }
                ],
            }
        )

        with mock.patch.object(
            MODULE,
            "collect_recorded_recovery_command_records_for_recovery_progress",
            return_value=[recorded_command_record],
        ):
            promoted = MODULE.promote_recovery_progress_command_evidence_into_blocked_report_diagnostics(
                {
                    "missing_prior_family_report_json": str(blocked_report.resolve()),
                    "missing_prior_family_report_exists": False,
                    "recovery_command_candidate_count": 1,
                    "recorded_recovery_command_count": 1,
                    "inferred_local_rebuild_command_count": 0,
                    "recorded_recovery_commands": [recorded_command],
                    "recorded_recovery_command_records": [],
                    "inferred_local_rebuild_commands": [],
                    "dependency_chain_lines": [],
                },
                progress,
            )

        self.assertEqual(
            promoted["recorded_recovery_command_records"],
            [recorded_command_record],
        )

    def test_collect_recorded_recovery_command_records_for_recovery_progress_normalizes_commented_commands(self) -> None:
        blocked_report = pathlib.Path("/tmp/sq-20260511T1354Z-live-refresh-family.json")
        next_output = pathlib.Path("/tmp/sq-20260511T1405Z-live-refresh")
        normalized_command = (
            "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
            f"{blocked_report} {next_output} --selection-mode require-command-capture-compatible"
        )
        commented_command = f"#   #   {normalized_command}"
        progress = MODULE.annotate_recovery_progress(
            {
                "status": "blocked",
                "start_report_json": "/tmp/sq-20260513T0433Z-candidate-limit-live-refresh-family.json",
                "blocked_report_json": str(blocked_report),
                "recovery_plan_steps": [
                    {
                        "command": commented_command,
                        "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                        "prior_family_report_json": str(blocked_report.resolve()),
                        "output_prefix": str(next_output.resolve()),
                        "target_family_report_json": str(blocked_report.resolve()),
                        "source": "recorded",
                    }
                ],
            }
        )

        with mock.patch.object(
            MODULE,
            "collect_recorded_recovery_command_records",
            return_value=[
                {
                    "command": commented_command,
                    "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                    "prior_family_report_json": str(blocked_report.resolve()),
                    "output_prefix": str(next_output.resolve()),
                    "target_family_report_json": str(blocked_report.resolve()),
                    "source": "recorded",
                    "search_path": str(
                        pathlib.Path(
                            "/tmp/sq-20260528T2012Z-candidate-limit-live-refresh-next118-live-guard-summary.json"
                        ).resolve()
                    ),
                    "source_path": str(
                        pathlib.Path(
                            "/tmp/sq-20260528T2012Z-candidate-limit-live-refresh-next118-live-guard-recovery.md"
                        ).resolve()
                    ),
                }
            ],
        ):
            matched_records = MODULE.collect_recorded_recovery_command_records_for_recovery_progress(
                progress
            )

        self.assertEqual(len(matched_records), 1)
        self.assertEqual(matched_records[0]["command"], normalized_command)

    def test_build_executable_recorded_recovery_command_normalizes_commented_refresh_commands(self) -> None:
        commented_command = (
            "#   #   python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
            "/tmp/sq-20260511T1354Z-live-refresh-family.json /tmp/sq-20260511T1405Z-live-refresh "
            "--selection-mode require-command-capture-compatible"
        )

        executable_command = MODULE.build_executable_recorded_recovery_command(
            commented_command,
            helper_name="scripts/refresh_query_expand_broader_family_from_live_guard.py",
            restore_missing_prior_family_chain_max_depth=7,
        )

        self.assertTrue(
            executable_command.startswith(
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
            )
        )
        self.assertNotIn("#   ", executable_command)
        self.assertIn(
            "--restore-missing-prior-family-chain --restore-missing-prior-family-chain-max-depth 7",
            executable_command,
        )

    def test_promote_recovery_progress_command_evidence_into_blocked_report_diagnostics_merges_partial_command_fields(self) -> None:
        blocked_report = pathlib.Path("/tmp/sq-20260511T1354Z-live-refresh-family.json")
        next_output = pathlib.Path("/tmp/sq-20260511T1405Z-live-refresh")
        later_output = pathlib.Path("/tmp/sq-20260511T1410Z-live-refresh")
        existing_root = pathlib.Path("/tmp/sq-20260510T2330Z-live-refresh-family.json")
        recorded_command = (
            "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
            f"{blocked_report} {next_output} --selection-mode require-command-capture-compatible"
        )
        later_recorded_command = (
            "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
            f"{next_output.with_name(next_output.name + '-family.json')} {later_output} --selection-mode require-command-capture-compatible"
        )
        inferred_command = (
            "python3 scripts/rebuild_query_expand_broader_family_reports.py "
            f"1778646876245304719-4143695 {existing_root} {next_output} "
            "--selection-mode require-command-capture-compatible"
        )
        progress = MODULE.annotate_recovery_progress(
            {
                "status": "blocked",
                "start_report_json": str((pathlib.Path("/tmp/sq-20260513T0433Z-candidate-limit-live-refresh-family.json")).resolve()),
                "blocked_report_json": str(blocked_report.resolve()),
                "recovery_plan_steps": [
                    {
                        "command": recorded_command,
                        "source": "recorded",
                    },
                    {
                        "command": later_recorded_command,
                        "source": "recorded",
                    },
                    {
                        "command": inferred_command,
                        "source": "inferred_local_split_bundle",
                    },
                ],
            }
        )

        promoted = MODULE.promote_recovery_progress_command_evidence_into_blocked_report_diagnostics(
            {
                "missing_prior_family_report_json": str(blocked_report.resolve()),
                "missing_prior_family_report_exists": False,
                "recovery_command_candidate_count": 1,
                "recorded_recovery_command_count": 1,
                "inferred_local_rebuild_command_count": 0,
                "recorded_recovery_commands": [recorded_command],
                "recorded_recovery_command_records": [],
                "inferred_local_rebuild_commands": [],
                "dependency_chain_lines": [],
            },
            progress,
        )

        self.assertEqual(
            promoted["recorded_recovery_commands"],
            [recorded_command, later_recorded_command],
        )
        self.assertEqual(
            promoted["inferred_local_rebuild_commands"],
            [inferred_command],
        )
        self.assertEqual(promoted["recorded_recovery_command_count"], 2)
        self.assertEqual(promoted["inferred_local_rebuild_command_count"], 1)
        self.assertEqual(promoted["recovery_command_candidate_count"], 3)

    def test_promote_recovery_progress_command_evidence_into_blocked_report_diagnostics_supplements_complete_primary_with_additional_commands(self) -> None:
        blocked_report = pathlib.Path("/tmp/sq-20260511T1354Z-live-refresh-family.json")
        next_output = pathlib.Path("/tmp/sq-20260511T1405Z-live-refresh")
        later_output = pathlib.Path("/tmp/sq-20260511T1410Z-live-refresh")
        existing_root = pathlib.Path("/tmp/sq-20260510T2330Z-live-refresh-family.json")
        recorded_command = (
            "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
            f"{blocked_report} {next_output} --selection-mode require-command-capture-compatible"
        )
        later_recorded_command = (
            "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
            f"{next_output.with_name(next_output.name + '-family.json')} {later_output} --selection-mode require-command-capture-compatible"
        )
        inferred_command = (
            "python3 scripts/rebuild_query_expand_broader_family_reports.py "
            f"1778646876245304719-4143695 {existing_root} {next_output} "
            "--selection-mode require-command-capture-compatible"
        )
        recorded_command_record = {
            "command": recorded_command,
            "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
            "prior_family_report_json": str(blocked_report.resolve()),
            "output_prefix": str(next_output.resolve()),
            "target_family_report_json": str(
                pathlib.Path("/tmp/sq-20260511T1405Z-live-refresh-family.json").resolve()
            ),
            "source": "recorded",
        }
        later_recorded_command_record = {
            "command": later_recorded_command,
            "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
            "prior_family_report_json": str(
                pathlib.Path("/tmp/sq-20260511T1405Z-live-refresh-family.json").resolve()
            ),
            "output_prefix": str(later_output.resolve()),
            "target_family_report_json": str(
                pathlib.Path("/tmp/sq-20260511T1410Z-live-refresh-family.json").resolve()
            ),
            "source": "recorded",
        }
        progress = MODULE.annotate_recovery_progress(
            {
                "status": "blocked",
                "start_report_json": str(
                    pathlib.Path(
                        "/tmp/sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
                    ).resolve()
                ),
                "blocked_report_json": str(blocked_report.resolve()),
                "recovery_plan_steps": [
                    {
                        "command": recorded_command,
                        "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                        "prior_family_report_json": str(blocked_report.resolve()),
                        "output_prefix": str(next_output.resolve()),
                        "target_family_report_json": str(blocked_report.resolve()),
                        "source": "recorded",
                    },
                    {
                        "command": later_recorded_command,
                        "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                        "prior_family_report_json": str(
                            pathlib.Path("/tmp/sq-20260511T1405Z-live-refresh-family.json").resolve()
                        ),
                        "output_prefix": str(later_output.resolve()),
                        "target_family_report_json": str(blocked_report.resolve()),
                        "source": "recorded",
                    },
                    {
                        "command": inferred_command,
                        "helper_name": "scripts/rebuild_query_expand_broader_family_reports.py",
                        "prior_family_report_json": str(existing_root.resolve()),
                        "output_prefix": str(next_output.resolve()),
                        "target_family_report_json": str(blocked_report.resolve()),
                        "source": "inferred_local_split_bundle",
                    },
                ],
            }
        )

        with mock.patch.object(
            MODULE,
            "collect_recorded_recovery_command_records_for_recovery_progress",
            return_value=[recorded_command_record, later_recorded_command_record],
        ):
            promoted, contributed = (
                MODULE.promote_recovery_progress_command_evidence_into_blocked_report_diagnostics_with_metadata(
                    {
                        "missing_prior_family_report_json": str(blocked_report.resolve()),
                        "missing_prior_family_report_exists": False,
                        "recovery_command_candidate_count": 1,
                        "recorded_recovery_command_count": 1,
                        "inferred_local_rebuild_command_count": 0,
                        "recorded_recovery_commands": [recorded_command],
                        "recorded_recovery_command_records": [recorded_command_record],
                        "inferred_local_rebuild_commands": [],
                        "dependency_chain_lines": [],
                    },
                    ("progress", progress),
                )
            )

        self.assertEqual(
            promoted["recorded_recovery_commands"],
            [recorded_command, later_recorded_command],
        )
        self.assertEqual(
            promoted["recorded_recovery_command_records"],
            [recorded_command_record, later_recorded_command_record],
        )
        self.assertEqual(
            promoted["inferred_local_rebuild_commands"],
            [inferred_command],
        )
        self.assertEqual(promoted["recorded_recovery_command_count"], 2)
        self.assertEqual(promoted["inferred_local_rebuild_command_count"], 1)
        self.assertEqual(promoted["recovery_command_candidate_count"], 3)
        self.assertEqual(
            contributed["progress"],
            {
                "inferred_local_rebuild_command_count",
                "inferred_local_rebuild_commands",
                "recorded_recovery_command_count",
                "recorded_recovery_command_records",
                "recorded_recovery_commands",
                "recovery_command_candidate_count",
            },
        )

    def test_promote_recovery_progress_command_evidence_into_blocked_report_diagnostics_continues_until_missing_metadata_is_filled(self) -> None:
        blocked_report = pathlib.Path("/tmp/sq-20260511T1354Z-live-refresh-family.json")
        next_output = pathlib.Path("/tmp/sq-20260511T1405Z-live-refresh")
        recorded_command = (
            "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
            f"{blocked_report} {next_output} --selection-mode require-command-capture-compatible"
        )
        recorded_command_record = {
            "command": recorded_command,
            "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
            "prior_family_report_json": str(blocked_report.resolve()),
            "output_prefix": str(next_output.resolve()),
            "target_family_report_json": str(blocked_report.resolve()),
            "source": "recorded",
        }
        progress_without_metadata = MODULE.annotate_recovery_progress(
            {
                "status": "blocked",
                "start_report_json": str(
                    pathlib.Path(
                        "/tmp/sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
                    ).resolve()
                ),
                "recovery_plan_steps": [
                    {
                        "command": recorded_command,
                        "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                        "prior_family_report_json": str(blocked_report.resolve()),
                        "output_prefix": str(next_output.resolve()),
                        "target_family_report_json": str(blocked_report.resolve()),
                        "source": "recorded",
                    }
                ],
            }
        )
        progress_with_metadata = MODULE.annotate_recovery_progress(
            {
                "status": "blocked",
                "start_report_json": str(
                    pathlib.Path(
                        "/tmp/sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
                    ).resolve()
                ),
                "blocked_report_json": str(blocked_report.resolve()),
                "recovery_plan_steps": [
                    {
                        "command": recorded_command,
                        "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                        "prior_family_report_json": str(blocked_report.resolve()),
                        "output_prefix": str(next_output.resolve()),
                        "target_family_report_json": str(blocked_report.resolve()),
                        "source": "recorded",
                    }
                ],
            }
        )

        with mock.patch.object(
            MODULE,
            "collect_recorded_recovery_command_records_for_recovery_progress",
            return_value=[recorded_command_record],
        ):
            promoted, contributed = (
                MODULE.promote_recovery_progress_command_evidence_into_blocked_report_diagnostics_with_metadata(
                    {
                        "recovery_command_candidate_count": 0,
                        "recorded_recovery_command_count": 0,
                        "inferred_local_rebuild_command_count": 0,
                        "recorded_recovery_commands": [],
                        "recorded_recovery_command_records": [],
                        "inferred_local_rebuild_commands": [],
                        "dependency_chain_lines": [],
                    },
                    ("progress_without_metadata", progress_without_metadata),
                    ("progress_with_metadata", progress_with_metadata),
                )
            )

        self.assertEqual(
            promoted["missing_prior_family_report_json"],
            str(blocked_report.resolve()),
        )
        self.assertFalse(promoted["missing_prior_family_report_exists"])
        self.assertEqual(
            contributed["progress_without_metadata"],
            {
                "recorded_recovery_command_count",
                "recorded_recovery_command_records",
                "recorded_recovery_commands",
                "recovery_command_candidate_count",
            },
        )
        self.assertEqual(
            contributed["progress_with_metadata"],
            {
                "missing_prior_family_report_exists",
                "missing_prior_family_report_json",
            },
        )

    def test_merge_blocked_report_diagnostics_candidates_for_summary_supplements_missing_record_provenance(self) -> None:
        blocked_report = pathlib.Path("/tmp/sq-20260511T1354Z-live-refresh-family.json")
        next_output = pathlib.Path("/tmp/sq-20260511T1405Z-live-refresh")
        summary_path = pathlib.Path("/tmp/sq-refresh-live-guard-summary.json")
        recovery_path = pathlib.Path(
            "/tmp/sq-20260528T2012Z-candidate-limit-live-refresh-next118-live-guard-recovery.md"
        )
        recorded_command = (
            "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
            f"{blocked_report} {next_output} --selection-mode require-command-capture-compatible"
        )
        recorded_command_record = {
            "command": recorded_command,
            "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
            "prior_family_report_json": str(blocked_report.resolve()),
            "output_prefix": str(next_output.resolve()),
            "target_family_report_json": str(
                pathlib.Path("/tmp/sq-20260511T1405Z-live-refresh-family.json").resolve()
            ),
            "source": "recorded",
            "search_path": str(summary_path.resolve()),
            "source_path": str(recovery_path.resolve()),
        }

        merged, merge_metadata = MODULE.merge_blocked_report_diagnostics_candidates_for_summary(
            "selected_recovery_progress.blocked_report_diagnostics",
            {
                "missing_prior_family_report_json": str(blocked_report.resolve()),
                "missing_prior_family_report_exists": False,
                "recovery_command_candidate_count": 1,
                "recorded_recovery_command_count": 1,
                "inferred_local_rebuild_command_count": 0,
                "recorded_recovery_commands": [recorded_command],
                "recorded_recovery_command_records": [],
                "inferred_local_rebuild_commands": [],
                "dependency_chain_lines": [],
            },
            [
                (
                    "inspection.blocked_report_diagnostics",
                    {
                        "missing_prior_family_report_json": str(blocked_report.resolve()),
                        "missing_prior_family_report_exists": False,
                        "recovery_command_candidate_count": 1,
                        "recorded_recovery_command_count": 1,
                        "inferred_local_rebuild_command_count": 0,
                        "recorded_recovery_commands": [recorded_command],
                        "recorded_recovery_command_records": [recorded_command_record],
                        "inferred_local_rebuild_commands": [],
                        "dependency_chain_lines": [],
                    },
                )
            ],
        )

        self.assertEqual(
            merged["recorded_recovery_command_records"],
            [recorded_command_record],
        )
        self.assertEqual(
            merge_metadata["merge_field_names_by_source"]["inspection.blocked_report_diagnostics"],
            ["recorded_recovery_command_records"],
        )

    def test_merge_blocked_report_diagnostics_candidates_for_summary_merges_partial_command_fields(self) -> None:
        blocked_report = pathlib.Path("/tmp/sq-20260511T1354Z-live-refresh-family.json")
        next_output = pathlib.Path("/tmp/sq-20260511T1405Z-live-refresh")
        later_output = pathlib.Path("/tmp/sq-20260511T1410Z-live-refresh")
        existing_root = pathlib.Path("/tmp/sq-20260510T2330Z-live-refresh-family.json")
        recorded_command = (
            "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
            f"{blocked_report} {next_output} --selection-mode require-command-capture-compatible"
        )
        later_recorded_command = (
            "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
            f"{next_output.with_name(next_output.name + '-family.json')} {later_output} --selection-mode require-command-capture-compatible"
        )
        inferred_command = (
            "python3 scripts/rebuild_query_expand_broader_family_reports.py "
            f"1778646876245304719-4143695 {existing_root} {next_output} "
            "--selection-mode require-command-capture-compatible"
        )

        merged, merge_metadata = MODULE.merge_blocked_report_diagnostics_candidates_for_summary(
            "selected_recovery_progress.blocked_report_diagnostics",
            {
                "missing_prior_family_report_json": str(blocked_report.resolve()),
                "missing_prior_family_report_exists": False,
                "recovery_command_candidate_count": 1,
                "recorded_recovery_command_count": 1,
                "inferred_local_rebuild_command_count": 0,
                "recorded_recovery_commands": [recorded_command],
                "recorded_recovery_command_records": [],
                "inferred_local_rebuild_commands": [],
                "dependency_chain_lines": ["  - existing blocker"],
            },
            [
                (
                    "inspection.blocked_report_diagnostics",
                    {
                        "missing_prior_family_report_json": str(blocked_report.resolve()),
                        "missing_prior_family_report_exists": False,
                        "recovery_command_candidate_count": 3,
                        "recorded_recovery_command_count": 2,
                        "inferred_local_rebuild_command_count": 1,
                        "recorded_recovery_commands": [recorded_command, later_recorded_command],
                        "recorded_recovery_command_records": [],
                        "inferred_local_rebuild_commands": [inferred_command],
                        "dependency_chain_lines": [
                            "  - existing blocker",
                            f"  - upstream blocker: {existing_root.resolve()}",
                        ],
                    },
                )
            ],
        )

        self.assertEqual(
            merged["recorded_recovery_commands"],
            [recorded_command, later_recorded_command],
        )
        self.assertEqual(
            merged["inferred_local_rebuild_commands"],
            [inferred_command],
        )
        self.assertEqual(
            merged["dependency_chain_lines"],
            ["  - existing blocker", f"  - upstream blocker: {existing_root.resolve()}"],
        )
        self.assertEqual(merged["recorded_recovery_command_count"], 2)
        self.assertEqual(merged["inferred_local_rebuild_command_count"], 1)
        self.assertEqual(merged["recovery_command_candidate_count"], 3)
        self.assertEqual(
            merge_metadata["merge_field_names_by_source"]["inspection.blocked_report_diagnostics"],
            [
                "dependency_chain_lines",
                "inferred_local_rebuild_command_count",
                "inferred_local_rebuild_commands",
                "recorded_recovery_command_count",
                "recorded_recovery_commands",
                "recovery_command_candidate_count",
            ],
        )

    def test_write_prior_family_recovery_failure_summary_promotes_preferred_progress_commands_into_blocked_report_fields(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            summary_path = root / "sq-refresh-live-guard-summary.json"
            prior_family_report_json = root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
            blocked_report = root / "sq-20260511T1354Z-live-refresh-family.json"
            existing_root = root / "sq-20260510T2330Z-live-refresh-family.json"
            recorded_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{existing_root} {root / 'sq-20260511T1405Z-live-refresh'} --selection-mode require-command-capture-compatible"
            )
            inferred_command = (
                "python3 scripts/rebuild_query_expand_broader_family_reports.py "
                f"1778646876245304719-4143695 {existing_root} {root / 'sq-20260511T1405Z-live-refresh'} "
                "--selection-mode require-command-capture-compatible"
            )
            diagnostics = {
                "inspection": MODULE.annotate_recovery_progress(
                    {
                        "status": "blocked",
                        "start_report_json": str(prior_family_report_json.resolve()),
                        "configured_max_depth": 1,
                        "blocked_report_json": str(blocked_report.resolve()),
                        "recovery_plan_steps": [
                            {
                                "command": recorded_command,
                                "target_family_report_json": str(blocked_report.resolve()),
                                "source": "recorded",
                            },
                            {
                                "command": inferred_command,
                                "target_family_report_json": str(blocked_report.resolve()),
                                "source": "inferred_local_split_bundle",
                            },
                        ],
                        "blocked_report_diagnostics": {
                            "missing_prior_family_report_json": str(blocked_report.resolve()),
                            "missing_prior_family_report_exists": False,
                            "recovery_command_candidate_count": 0,
                            "recorded_recovery_command_count": 0,
                            "inferred_local_rebuild_command_count": 0,
                            "recorded_recovery_commands": [],
                            "inferred_local_rebuild_commands": [],
                            "dependency_chain_lines": [],
                        },
                    }
                ),
            }

            with mock.patch.object(
                MODULE,
                "build_missing_prior_family_recovery_diagnostics",
                return_value=diagnostics,
            ):
                MODULE.write_prior_family_recovery_failure_summary(
                    summary_path=summary_path,
                    prior_family_report_json=prior_family_report_json,
                    restore_missing_prior_family_chain_requested=True,
                    restore_missing_prior_family_chain_max_depth=1,
                    restored_prior_family_recovery_steps=[],
                    error_message="missing prior family report json",
                )

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_diagnostics_source"],
                "inspection.blocked_report_diagnostics",
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_missing_prior_family_report_json"],
                str(blocked_report.resolve()),
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_command_candidate_count"],
                2,
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recorded_recovery_command_count"],
                1,
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_inferred_local_rebuild_command_count"],
                1,
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recorded_recovery_commands"],
                [recorded_command],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_inferred_local_rebuild_commands"],
                [inferred_command],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_selected_source_names"],
                [
                    "inspection.blocked_report_diagnostics",
                    "prior_family_recovery_progress.inspection",
                ],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_merge_status"],
                "mixed_source_command_handoff",
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_merge_field_names_by_source"][
                    "prior_family_recovery_progress.inspection"
                ],
                [
                    "inferred_local_rebuild_command_count",
                    "inferred_local_rebuild_commands",
                    "recorded_recovery_command_count",
                    "recorded_recovery_commands",
                    "recovery_command_candidate_count",
                ],
            )
            self.assertEqual(
                summary[
                    "prior_family_recovery_blocked_report_mixed_source_command_merge_sources"
                ],
                ["prior_family_recovery_progress.inspection"],
            )
            self.assertEqual(
                summary[
                    "prior_family_recovery_blocked_report_mixed_source_recovery_progress_merge_sources"
                ],
                [],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_merge_field_sources"],
                {
                    "inferred_local_rebuild_command_count": "prior_family_recovery_progress.inspection",
                    "inferred_local_rebuild_commands": "prior_family_recovery_progress.inspection",
                    "recorded_recovery_command_count": "prior_family_recovery_progress.inspection",
                    "recorded_recovery_commands": "prior_family_recovery_progress.inspection",
                    "recovery_command_candidate_count": "prior_family_recovery_progress.inspection",
                },
            )
            checkpoint_summary_path = pathlib.Path(
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_summary_path"
                ]
            )
            checkpoint_summary = json.loads(checkpoint_summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                checkpoint_summary["blocked_report_selected_source_names"],
                [
                    "inspection.blocked_report_diagnostics",
                    "prior_family_recovery_progress.inspection",
                ],
            )
            self.assertEqual(
                checkpoint_summary["blocked_report_merge_status"],
                "mixed_source_command_handoff",
            )
            self.assertEqual(
                checkpoint_summary["blocked_report_merge_field_names_by_source"][
                    "prior_family_recovery_progress.inspection"
                ],
                [
                    "inferred_local_rebuild_command_count",
                    "inferred_local_rebuild_commands",
                    "recorded_recovery_command_count",
                    "recorded_recovery_commands",
                    "recovery_command_candidate_count",
                ],
            )
            self.assertEqual(
                checkpoint_summary["blocked_report_mixed_source_command_merge_sources"],
                ["prior_family_recovery_progress.inspection"],
            )
            self.assertEqual(
                checkpoint_summary["blocked_report_mixed_source_recovery_progress_merge_sources"],
                [],
            )
            self.assertEqual(
                checkpoint_summary["blocked_report_merge_field_sources"],
                {
                    "inferred_local_rebuild_command_count": "prior_family_recovery_progress.inspection",
                    "inferred_local_rebuild_commands": "prior_family_recovery_progress.inspection",
                    "recorded_recovery_command_count": "prior_family_recovery_progress.inspection",
                    "recorded_recovery_commands": "prior_family_recovery_progress.inspection",
                    "recovery_command_candidate_count": "prior_family_recovery_progress.inspection",
                },
            )

    def test_write_prior_family_recovery_failure_summary_supplements_complete_primary_blocked_report_commands(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            summary_path = root / "sq-refresh-live-guard-summary.json"
            prior_family_report_json = root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
            blocked_report = root / "sq-20260511T1354Z-live-refresh-family.json"
            next_output = root / "sq-20260511T1405Z-live-refresh"
            later_output = root / "sq-20260511T1410Z-live-refresh"
            existing_root = root / "sq-20260510T2330Z-live-refresh-family.json"
            recorded_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{blocked_report} {next_output} --selection-mode require-command-capture-compatible"
            )
            later_recorded_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{next_output.with_name(next_output.name + '-family.json')} {later_output} --selection-mode require-command-capture-compatible"
            )
            inferred_command = (
                "python3 scripts/rebuild_query_expand_broader_family_reports.py "
                f"1778646876245304719-4143695 {existing_root} {next_output} "
                "--selection-mode require-command-capture-compatible"
            )
            recorded_command_record = {
                "command": recorded_command,
                "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                "prior_family_report_json": str(blocked_report.resolve()),
                "output_prefix": str(next_output.resolve()),
                "target_family_report_json": str(
                    pathlib.Path("/tmp/sq-20260511T1405Z-live-refresh-family.json").resolve()
                ),
                "source": "recorded",
            }
            later_recorded_command_record = {
                "command": later_recorded_command,
                "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                "prior_family_report_json": str(
                    pathlib.Path("/tmp/sq-20260511T1405Z-live-refresh-family.json").resolve()
                ),
                "output_prefix": str(later_output.resolve()),
                "target_family_report_json": str(
                    pathlib.Path("/tmp/sq-20260511T1410Z-live-refresh-family.json").resolve()
                ),
                "source": "recorded",
            }
            diagnostics = {
                "inspection": MODULE.annotate_recovery_progress(
                    {
                        "status": "blocked",
                        "start_report_json": str(prior_family_report_json.resolve()),
                        "configured_max_depth": 1,
                        "blocked_report_json": str(blocked_report.resolve()),
                        "recovery_plan_steps": [
                            {
                                "command": recorded_command,
                                "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                                "prior_family_report_json": str(blocked_report.resolve()),
                                "output_prefix": str(next_output.resolve()),
                                "target_family_report_json": str(blocked_report.resolve()),
                                "source": "recorded",
                            },
                            {
                                "command": later_recorded_command,
                                "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                                "prior_family_report_json": str(
                                    pathlib.Path("/tmp/sq-20260511T1405Z-live-refresh-family.json").resolve()
                                ),
                                "output_prefix": str(later_output.resolve()),
                                "target_family_report_json": str(blocked_report.resolve()),
                                "source": "recorded",
                            },
                            {
                                "command": inferred_command,
                                "helper_name": "scripts/rebuild_query_expand_broader_family_reports.py",
                                "prior_family_report_json": str(existing_root.resolve()),
                                "output_prefix": str(next_output.resolve()),
                                "target_family_report_json": str(blocked_report.resolve()),
                                "source": "inferred_local_split_bundle",
                            },
                        ],
                        "blocked_report_diagnostics": {
                            "missing_prior_family_report_json": str(blocked_report.resolve()),
                            "missing_prior_family_report_exists": False,
                            "recovery_command_candidate_count": 1,
                            "recorded_recovery_command_count": 1,
                            "inferred_local_rebuild_command_count": 0,
                            "recorded_recovery_commands": [recorded_command],
                            "recorded_recovery_command_records": [recorded_command_record],
                            "inferred_local_rebuild_commands": [],
                            "dependency_chain_lines": [],
                        },
                    }
                ),
            }

            with mock.patch.object(
                MODULE,
                "build_missing_prior_family_recovery_diagnostics",
                return_value=diagnostics,
            ), mock.patch.object(
                MODULE,
                "collect_recorded_recovery_command_records_for_recovery_progress",
                return_value=[recorded_command_record, later_recorded_command_record],
            ):
                MODULE.write_prior_family_recovery_failure_summary(
                    summary_path=summary_path,
                    prior_family_report_json=prior_family_report_json,
                    restore_missing_prior_family_chain_requested=True,
                    restore_missing_prior_family_chain_max_depth=1,
                    restored_prior_family_recovery_steps=[],
                    error_message="missing prior family report json",
                )

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recorded_recovery_commands"],
                [recorded_command, later_recorded_command],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recorded_recovery_command_records"],
                [recorded_command_record, later_recorded_command_record],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_inferred_local_rebuild_commands"],
                [inferred_command],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recorded_recovery_command_count"],
                2,
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_inferred_local_rebuild_command_count"],
                1,
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_command_candidate_count"],
                3,
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_selected_source_names"],
                [
                    "inspection.blocked_report_diagnostics",
                    "prior_family_recovery_progress.inspection",
                ],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_merge_status"],
                "mixed_source_command_handoff",
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_merge_field_names_by_source"][
                    "prior_family_recovery_progress.inspection"
                ],
                [
                    "inferred_local_rebuild_command_count",
                    "inferred_local_rebuild_commands",
                    "recorded_recovery_command_count",
                    "recorded_recovery_command_records",
                    "recorded_recovery_commands",
                    "recovery_command_candidate_count",
                ],
            )
            self.assertEqual(
                summary[
                    "prior_family_recovery_blocked_report_mixed_source_command_merge_sources"
                ],
                ["prior_family_recovery_progress.inspection"],
            )
            self.assertEqual(
                summary[
                    "prior_family_recovery_blocked_report_mixed_source_recovery_progress_merge_sources"
                ],
                [],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_merge_field_sources"],
                {
                    "inferred_local_rebuild_command_count": "prior_family_recovery_progress.inspection",
                    "inferred_local_rebuild_commands": "prior_family_recovery_progress.inspection",
                    "recorded_recovery_command_count": "prior_family_recovery_progress.inspection",
                    "recorded_recovery_command_records": "prior_family_recovery_progress.inspection",
                    "recorded_recovery_commands": "prior_family_recovery_progress.inspection",
                    "recovery_command_candidate_count": "prior_family_recovery_progress.inspection",
                },
            )
            checkpoint_summary_path = pathlib.Path(
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_summary_path"
                ]
            )
            checkpoint_summary = json.loads(checkpoint_summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                checkpoint_summary["blocked_report_selected_source_names"],
                [
                    "inspection.blocked_report_diagnostics",
                    "prior_family_recovery_progress.inspection",
                ],
            )
            self.assertEqual(
                checkpoint_summary["blocked_report_merge_status"],
                "mixed_source_command_handoff",
            )
            self.assertEqual(
                checkpoint_summary["blocked_report_merge_field_names_by_source"][
                    "prior_family_recovery_progress.inspection"
                ],
                [
                    "inferred_local_rebuild_command_count",
                    "inferred_local_rebuild_commands",
                    "recorded_recovery_command_count",
                    "recorded_recovery_command_records",
                    "recorded_recovery_commands",
                    "recovery_command_candidate_count",
                ],
            )
            self.assertEqual(
                checkpoint_summary["blocked_report_mixed_source_command_merge_sources"],
                ["prior_family_recovery_progress.inspection"],
            )
            self.assertEqual(
                checkpoint_summary["blocked_report_mixed_source_recovery_progress_merge_sources"],
                [],
            )
            self.assertEqual(
                checkpoint_summary["blocked_report_merge_field_sources"],
                {
                    "inferred_local_rebuild_command_count": "prior_family_recovery_progress.inspection",
                    "inferred_local_rebuild_commands": "prior_family_recovery_progress.inspection",
                    "recorded_recovery_command_count": "prior_family_recovery_progress.inspection",
                    "recorded_recovery_command_records": "prior_family_recovery_progress.inspection",
                    "recorded_recovery_commands": "prior_family_recovery_progress.inspection",
                    "recovery_command_candidate_count": "prior_family_recovery_progress.inspection",
                },
            )

    def test_write_prior_family_recovery_failure_summary_merges_partial_blocked_report_command_fields_from_fallback_source(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            summary_path = root / "sq-refresh-live-guard-summary.json"
            prior_family_report_json = root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
            blocked_report = root / "sq-20260511T1354Z-live-refresh-family.json"
            next_output = root / "sq-20260511T1405Z-live-refresh"
            later_output = root / "sq-20260511T1410Z-live-refresh"
            existing_root = root / "sq-20260510T2330Z-live-refresh-family.json"
            recorded_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{blocked_report} {next_output} --selection-mode require-command-capture-compatible"
            )
            later_recorded_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{next_output.with_name(next_output.name + '-family.json')} {later_output} --selection-mode require-command-capture-compatible"
            )
            inferred_command = (
                "python3 scripts/rebuild_query_expand_broader_family_reports.py "
                f"1778646876245304719-4143695 {existing_root} {next_output} "
                "--selection-mode require-command-capture-compatible"
            )
            diagnostics = {
                "inspection": {
                    "status": "blocked",
                    "start_report_json": str(prior_family_report_json.resolve()),
                    "configured_max_depth": 1,
                    "recovery_plan_steps": [],
                    "blocked_report_json": str(blocked_report.resolve()),
                    "blocked_report_diagnostics": {
                        "missing_prior_family_report_json": str(blocked_report.resolve()),
                        "missing_prior_family_report_exists": False,
                        "recovery_command_candidate_count": 3,
                        "recorded_recovery_command_count": 2,
                        "inferred_local_rebuild_command_count": 1,
                        "recorded_recovery_commands": [recorded_command, later_recorded_command],
                        "recorded_recovery_command_records": [],
                        "inferred_local_rebuild_commands": [inferred_command],
                        "dependency_chain_lines": [
                            f"  - upstream blocker: {existing_root.resolve()}"
                        ],
                    },
                },
                "selected_recovery_progress": {
                    "status": "blocked",
                    "start_report_json": str(prior_family_report_json.resolve()),
                    "configured_max_depth": 1,
                    "blocked_report_json": str(blocked_report.resolve()),
                    "recovery_plan_steps": [],
                    "blocked_report_diagnostics": {
                        "missing_prior_family_report_json": str(blocked_report.resolve()),
                        "missing_prior_family_report_exists": False,
                        "recovery_command_candidate_count": 1,
                        "recorded_recovery_command_count": 1,
                        "inferred_local_rebuild_command_count": 0,
                        "recorded_recovery_commands": [recorded_command],
                        "recorded_recovery_command_records": [],
                        "inferred_local_rebuild_commands": [],
                        "dependency_chain_lines": [],
                        "shared_candidate_prior_family_recovery_progress": {
                            "status": "existing_root",
                            "start_report_json": str(blocked_report.resolve()),
                            "configured_max_depth": 1,
                            "existing_root_report_json": str(existing_root.resolve()),
                            "recovery_plan_steps": [
                                {
                                    "command": recorded_command,
                                    "source": "recorded",
                                }
                            ],
                        },
                    },
                },
            }

            with mock.patch.object(
                MODULE,
                "build_missing_prior_family_recovery_diagnostics",
                return_value=diagnostics,
            ):
                MODULE.write_prior_family_recovery_failure_summary(
                    summary_path=summary_path,
                    prior_family_report_json=prior_family_report_json,
                    restore_missing_prior_family_chain_requested=True,
                    restore_missing_prior_family_chain_max_depth=1,
                    restored_prior_family_recovery_steps=[],
                    error_message="missing prior family report json",
                )

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_diagnostics_source"],
                "selected_recovery_progress.blocked_report_diagnostics",
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recorded_recovery_commands"],
                [recorded_command, later_recorded_command],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_inferred_local_rebuild_commands"],
                [inferred_command],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_dependency_chain_lines"],
                [f"  - upstream blocker: {existing_root.resolve()}"],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recorded_recovery_command_count"],
                2,
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_inferred_local_rebuild_command_count"],
                1,
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_command_candidate_count"],
                3,
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_selected_source_names"],
                [
                    "selected_recovery_progress.blocked_report_diagnostics",
                    "inspection.blocked_report_diagnostics",
                ],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_merge_status"],
                "mixed_source_command_handoff",
            )

    def test_write_prior_family_recovery_failure_summary_keeps_mixed_source_record_provenance_in_summary_and_checkpoint(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            summary_path = root / "sq-refresh-live-guard-summary.json"
            prior_family_report_json = root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
            blocked_report = root / "sq-20260511T1354Z-live-refresh-family.json"
            next_output = root / "sq-20260511T1405Z-live-refresh"
            recovery_path = root / "sq-20260528T2012Z-candidate-limit-live-refresh-next118-live-guard-recovery.md"
            recorded_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{blocked_report} {next_output} --selection-mode require-command-capture-compatible"
            )
            recorded_command_record = {
                "command": recorded_command,
                "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                "prior_family_report_json": str(blocked_report.resolve()),
                "output_prefix": str(next_output.resolve()),
                "target_family_report_json": str(
                    (root / 'sq-20260511T1405Z-live-refresh-family.json').resolve()
                ),
                "source": "recorded",
                "search_path": str(summary_path.resolve()),
                "source_path": str(recovery_path.resolve()),
            }
            diagnostics = {
                "inspection": {
                    "status": "blocked",
                    "start_report_json": str(prior_family_report_json.resolve()),
                    "configured_max_depth": 1,
                    "recovery_plan_steps": [],
                    "blocked_report_json": str(blocked_report.resolve()),
                    "blocked_report_diagnostics": {
                        "missing_prior_family_report_json": str(blocked_report.resolve()),
                        "missing_prior_family_report_exists": False,
                        "recovery_command_candidate_count": 1,
                        "recorded_recovery_command_count": 1,
                        "inferred_local_rebuild_command_count": 0,
                        "recorded_recovery_commands": [recorded_command],
                        "recorded_recovery_command_records": [recorded_command_record],
                        "inferred_local_rebuild_commands": [],
                        "dependency_chain_lines": [],
                    },
                },
                "selected_recovery_progress": {
                    "status": "blocked",
                    "start_report_json": str(prior_family_report_json.resolve()),
                    "configured_max_depth": 1,
                    "blocked_report_json": str(blocked_report.resolve()),
                    "recovery_plan_steps": [],
                    "blocked_report_diagnostics": {
                        "missing_prior_family_report_json": str(blocked_report.resolve()),
                        "missing_prior_family_report_exists": False,
                        "recovery_command_candidate_count": 1,
                        "recorded_recovery_command_count": 1,
                        "inferred_local_rebuild_command_count": 0,
                        "recorded_recovery_commands": [recorded_command],
                        "recorded_recovery_command_records": [],
                        "inferred_local_rebuild_commands": [],
                        "dependency_chain_lines": [],
                    },
                },
            }

            with mock.patch.object(
                MODULE,
                "build_missing_prior_family_recovery_diagnostics",
                return_value=diagnostics,
            ):
                MODULE.write_prior_family_recovery_failure_summary(
                    summary_path=summary_path,
                    prior_family_report_json=prior_family_report_json,
                    restore_missing_prior_family_chain_requested=True,
                    restore_missing_prior_family_chain_max_depth=1,
                    restored_prior_family_recovery_steps=[],
                    error_message="missing prior family report json",
                )

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recorded_recovery_command_records"],
                [recorded_command_record],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_selected_source_names"],
                [
                    "selected_recovery_progress.blocked_report_diagnostics",
                    "inspection.blocked_report_diagnostics",
                ],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_merge_field_names_by_source"][
                    "inspection.blocked_report_diagnostics"
                ],
                ["recorded_recovery_command_records"],
            )
            checkpoint_summary_path = pathlib.Path(
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_summary_path"
                ]
            )
            checkpoint_summary = json.loads(checkpoint_summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                checkpoint_summary["blocked_report_diagnostics"]["recorded_recovery_command_records"],
                [recorded_command_record],
            )
            self.assertEqual(
                checkpoint_summary["blocked_report_selected_source_names"],
                [
                    "selected_recovery_progress.blocked_report_diagnostics",
                    "inspection.blocked_report_diagnostics",
                ],
            )
            self.assertTrue(checkpoint_summary["blocked_report_mixed_source_merge_present"])

    def test_write_prior_family_recovery_failure_summary_keeps_metadata_only_mixed_source_handoff_in_summary_and_checkpoint(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            summary_path = root / "sq-refresh-live-guard-summary.json"
            prior_family_report_json = root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
            blocked_report = root / "sq-20260511T1354Z-live-refresh-family.json"
            next_output = root / "sq-20260511T1405Z-live-refresh"
            recovery_path = root / "sq-20260528T2012Z-candidate-limit-live-refresh-next118-live-guard-recovery.md"
            recorded_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{blocked_report} {next_output} --selection-mode require-command-capture-compatible"
            )
            recorded_command_record = {
                "command": recorded_command,
                "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                "prior_family_report_json": str(blocked_report.resolve()),
                "output_prefix": str(next_output.resolve()),
                "target_family_report_json": str(
                    (root / 'sq-20260511T1405Z-live-refresh-family.json').resolve()
                ),
                "source": "recorded",
                "search_path": str(summary_path.resolve()),
                "source_path": str(recovery_path.resolve()),
            }
            diagnostics = {
                "inspection": {
                    "status": "blocked",
                    "start_report_json": str(prior_family_report_json.resolve()),
                    "configured_max_depth": 1,
                    "recovery_plan_steps": [],
                    "blocked_report_diagnostics": {
                        "recovery_command_candidate_count": 1,
                        "recorded_recovery_command_count": 1,
                        "inferred_local_rebuild_command_count": 0,
                        "recorded_recovery_commands": [recorded_command],
                        "recorded_recovery_command_records": [recorded_command_record],
                        "inferred_local_rebuild_commands": [],
                        "dependency_chain_lines": [],
                    },
                },
                "selected_recovery_progress": {
                    "status": "blocked",
                    "start_report_json": str(prior_family_report_json.resolve()),
                    "configured_max_depth": 1,
                    "blocked_report_json": str(blocked_report.resolve()),
                    "recovery_plan_steps": [
                        {
                            "command": recorded_command,
                            "target_family_report_json": str(blocked_report.resolve()),
                            "source": "recorded",
                        }
                    ],
                },
            }

            with mock.patch.object(
                MODULE,
                "build_missing_prior_family_recovery_diagnostics",
                return_value=diagnostics,
            ):
                MODULE.write_prior_family_recovery_failure_summary(
                    summary_path=summary_path,
                    prior_family_report_json=prior_family_report_json,
                    restore_missing_prior_family_chain_requested=True,
                    restore_missing_prior_family_chain_max_depth=1,
                    restored_prior_family_recovery_steps=[],
                    error_message="missing prior family report json",
                )

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_missing_prior_family_report_json"],
                str(blocked_report.resolve()),
            )
            self.assertFalse(
                summary["prior_family_recovery_blocked_report_missing_prior_family_report_exists"]
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_selected_source_names"],
                [
                    "inspection.blocked_report_diagnostics",
                    "prior_family_recovery_progress.selected_recovery_progress",
                ],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_merge_status"],
                "mixed_source_metadata_handoff",
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_merge_field_names_by_source"][
                    "prior_family_recovery_progress.selected_recovery_progress"
                ],
                [
                    "missing_prior_family_report_exists",
                    "missing_prior_family_report_json",
                ],
            )
            self.assertEqual(
                summary[
                    "prior_family_recovery_blocked_report_mixed_source_command_merge_sources"
                ],
                [],
            )
            self.assertEqual(
                summary[
                    "prior_family_recovery_blocked_report_mixed_source_recovery_progress_merge_sources"
                ],
                [],
            )
            checkpoint_summary_path = pathlib.Path(
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_summary_path"
                ]
            )
            checkpoint_summary = json.loads(checkpoint_summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                checkpoint_summary["blocked_report_selected_source_names"],
                [
                    "inspection.blocked_report_diagnostics",
                    "prior_family_recovery_progress.selected_recovery_progress",
                ],
            )
            self.assertEqual(
                checkpoint_summary["blocked_report_merge_status"],
                "mixed_source_metadata_handoff",
            )
            self.assertEqual(
                checkpoint_summary["blocked_report_merge_field_names_by_source"][
                    "prior_family_recovery_progress.selected_recovery_progress"
                ],
                [
                    "missing_prior_family_report_exists",
                    "missing_prior_family_report_json",
                ],
            )

    def test_write_prior_family_recovery_failure_summary_keeps_recovery_progress_only_mixed_source_handoff_in_summary_and_skips_manual_checkpoint_when_auto_runnable(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            summary_path = root / "sq-refresh-live-guard-summary.json"
            prior_family_report_json = root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
            blocked_report = root / "sq-20260511T1354Z-live-refresh-family.json"
            existing_root = root / "sq-20260510T2330Z-live-refresh-family.json"
            next_output = root / "sq-20260511T1405Z-live-refresh"
            recorded_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{existing_root} {next_output} --selection-mode require-command-capture-compatible"
            )
            diagnostics = {
                "inspection": {
                    "status": "blocked",
                    "start_report_json": str(prior_family_report_json.resolve()),
                    "configured_max_depth": 1,
                    "recovery_plan_steps": [],
                    "blocked_report_json": str(blocked_report.resolve()),
                    "blocked_report_diagnostics": {
                        "missing_prior_family_report_json": str(blocked_report.resolve()),
                        "missing_prior_family_report_exists": False,
                        "recovery_command_candidate_count": 1,
                        "recorded_recovery_command_count": 1,
                        "inferred_local_rebuild_command_count": 0,
                        "recorded_recovery_commands": [recorded_command],
                        "inferred_local_rebuild_commands": [],
                        "dependency_chain_lines": [],
                    },
                },
                "selected_recovery_progress": {
                    "blocked_report_diagnostics": {
                        "selected_recovery_progress": {
                            "status": "existing_root",
                            "start_report_json": str(blocked_report.resolve()),
                            "configured_max_depth": 1,
                            "existing_root_report_json": str(existing_root.resolve()),
                            "recovery_report_json_chain": [
                                str(existing_root.resolve()),
                                str(blocked_report.resolve()),
                            ],
                            "recovery_plan_steps": [
                                {
                                    "command": recorded_command,
                                    "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                                    "prior_family_report_json": str(existing_root.resolve()),
                                    "output_prefix": str(next_output.resolve()),
                                    "target_family_report_json": str(blocked_report.resolve()),
                                    "source": "recorded",
                                }
                            ],
                        }
                    }
                },
            }

            with mock.patch.object(
                MODULE,
                "build_missing_prior_family_recovery_diagnostics",
                return_value=diagnostics,
            ):
                MODULE.write_prior_family_recovery_failure_summary(
                    summary_path=summary_path,
                    prior_family_report_json=prior_family_report_json,
                    restore_missing_prior_family_chain_requested=True,
                    restore_missing_prior_family_chain_max_depth=1,
                    restored_prior_family_recovery_steps=[],
                    error_message="missing prior family report json",
                )

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_diagnostics_candidate_sources"],
                [
                    "inspection.blocked_report_diagnostics",
                    "selected_recovery_progress.blocked_report_diagnostics",
                ],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_selected_source_names"],
                [
                    "inspection.blocked_report_diagnostics",
                    "selected_recovery_progress.blocked_report_diagnostics",
                ],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_merge_status"],
                "mixed_source_recovery_progress_handoff",
            )
            self.assertEqual(
                summary[
                    "prior_family_recovery_blocked_report_mixed_source_command_merge_sources"
                ],
                [],
            )
            self.assertEqual(
                summary[
                    "prior_family_recovery_blocked_report_mixed_source_recovery_progress_merge_sources"
                ],
                ["selected_recovery_progress.blocked_report_diagnostics"],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_merge_field_names_by_source"][
                    "selected_recovery_progress.blocked_report_diagnostics"
                ],
                ["selected_recovery_progress"],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_progress_candidate_sources"],
                ["selected_recovery_progress"],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_progress_source"],
                "selected_recovery_progress",
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_status"],
                "existing_root",
            )
            self.assertFalse(summary["prior_family_recovery_reconstruction_requires_manual_intervention"])
            self.assertFalse(summary["prior_family_recovery_reconstruction_requires_manual_choice"])
            self.assertEqual(summary["prior_family_recovery_reconstruction_auto_runnable_command_count"], 1)
            self.assertFalse(
                summary["prior_family_recovery_reconstruction_first_manual_intervention_summary_present"]
            )
            self.assertNotIn(
                "prior_family_recovery_reconstruction_first_manual_intervention_summary_path",
                summary,
            )

    def test_write_prior_family_recovery_failure_summary_ignores_empty_blocked_report_progress_placeholders(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            summary_path = root / "sq-refresh-live-guard-summary.json"
            prior_family_report_json = root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
            blocked_report = root / "sq-20260511T1354Z-live-refresh-family.json"
            diagnostics = {
                "inspection": {
                    "status": "blocked",
                    "start_report_json": str(prior_family_report_json.resolve()),
                    "configured_max_depth": 1,
                    "recovery_plan_steps": [],
                    "blocked_report_json": str(blocked_report.resolve()),
                    "blocked_report_diagnostics": {
                        "missing_prior_family_report_json": str(blocked_report.resolve()),
                        "missing_prior_family_report_exists": False,
                        "recovery_command_candidate_count": 0,
                        "recorded_recovery_command_count": 0,
                        "inferred_local_rebuild_command_count": 0,
                        "recorded_recovery_commands": [],
                        "inferred_local_rebuild_commands": [],
                        "dependency_chain_lines": [],
                        "selected_recovery_progress": {},
                        "shared_candidate_prior_family_recovery_progress": {},
                    },
                },
            }

            with mock.patch.object(
                MODULE,
                "build_missing_prior_family_recovery_diagnostics",
                return_value=diagnostics,
            ):
                MODULE.write_prior_family_recovery_failure_summary(
                    summary_path=summary_path,
                    prior_family_report_json=prior_family_report_json,
                    restore_missing_prior_family_chain_requested=True,
                    restore_missing_prior_family_chain_max_depth=1,
                    restored_prior_family_recovery_steps=[],
                    error_message="missing prior family report json",
                )

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_diagnostics_candidate_sources"],
                ["inspection.blocked_report_diagnostics"],
            )
            self.assertTrue(summary["prior_family_recovery_blocked_report_diagnostics_present"])
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_progress_candidate_sources"],
                [],
            )
            self.assertFalse(summary["prior_family_recovery_blocked_report_recovery_progress_present"])
            self.assertNotIn(
                "prior_family_recovery_blocked_report_recovery_progress_source",
                summary,
            )

    def test_write_prior_family_recovery_failure_summary_keeps_meaningful_zero_count_blocked_report_diagnostics_without_terminal_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            summary_path = root / "sq-refresh-live-guard-summary.json"
            prior_family_report_json = root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
            blocked_report = root / "sq-20260511T1354Z-live-refresh-family.json"
            diagnostics = {
                "inspection": {
                    "status": "blocked",
                    "start_report_json": str(prior_family_report_json.resolve()),
                    "configured_max_depth": 1,
                    "recovery_plan_steps": [],
                    "blocked_report_json": str(blocked_report.resolve()),
                    "blocked_report_diagnostics": {
                        "missing_prior_family_report_json": str(blocked_report.resolve()),
                        "missing_prior_family_report_exists": False,
                        "recovery_command_candidate_count": 0,
                        "recorded_recovery_command_count": 0,
                        "inferred_local_rebuild_command_count": 0,
                        "recorded_recovery_commands": [],
                        "inferred_local_rebuild_commands": [],
                        "dependency_chain_lines": [],
                        "selected_recovery_progress": None,
                        "shared_candidate_prior_family_recovery_progress": None,
                    },
                },
            }

            with mock.patch.object(
                MODULE,
                "build_missing_prior_family_recovery_diagnostics",
                return_value=diagnostics,
            ):
                MODULE.write_prior_family_recovery_failure_summary(
                    summary_path=summary_path,
                    prior_family_report_json=prior_family_report_json,
                    restore_missing_prior_family_chain_requested=True,
                    restore_missing_prior_family_chain_max_depth=1,
                    restored_prior_family_recovery_steps=[],
                    error_message="missing prior family report json",
                )

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_diagnostics_source"],
                "inspection.blocked_report_diagnostics",
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_diagnostics_candidate_sources"],
                ["inspection.blocked_report_diagnostics"],
            )
            self.assertTrue(summary["prior_family_recovery_blocked_report_diagnostics_present"])
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_missing_prior_family_report_json"],
                str(blocked_report.resolve()),
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_progress_candidate_sources"],
                [],
            )
            self.assertFalse(summary["prior_family_recovery_blocked_report_recovery_progress_present"])
            self.assertNotIn(
                "prior_family_recovery_blocked_report_recovery_progress_source",
                summary,
            )

    def test_write_prior_family_recovery_failure_summary_merges_blocked_report_commands_into_progress_selected_handoff(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            summary_path = root / "sq-refresh-live-guard-summary.json"
            prior_family_report_json = root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
            blocked_report = root / "sq-20260512T1025Z-candidate-limit-live-refresh-family.json"
            existing_root = root / "sq-20260511T1354Z-live-refresh-family.json"
            blocked_report_output = root / "sq-20260512T1025Z-candidate-limit-live-refresh"
            next_output = root / "sq-20260513T0433Z-candidate-limit-live-refresh"
            recorded_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{existing_root} {blocked_report_output} --selection-mode require-command-capture-compatible"
            )
            inferred_command = (
                "python3 scripts/rebuild_query_expand_broader_family_reports.py "
                f"1778584694994395389-2502563 {existing_root} {blocked_report_output} "
                "--selection-mode require-command-capture-compatible"
            )
            next_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{blocked_report} {next_output} --selection-mode require-command-capture-compatible"
            )
            diagnostics = {
                "inspection": {
                    "status": "blocked",
                    "start_report_json": str(prior_family_report_json.resolve()),
                    "configured_max_depth": 2,
                    "recovery_plan_steps": [],
                    "blocked_report_json": str(blocked_report.resolve()),
                    "blocked_report_diagnostics": {
                        "missing_prior_family_report_json": str(blocked_report.resolve()),
                        "missing_prior_family_report_exists": False,
                        "recovery_command_candidate_count": 2,
                        "recorded_recovery_command_count": 1,
                        "inferred_local_rebuild_command_count": 1,
                        "recorded_recovery_commands": [recorded_command],
                        "inferred_local_rebuild_commands": [inferred_command],
                        "dependency_chain_lines": [
                            f"  - upstream blocker: {existing_root.resolve()}"
                        ],
                    },
                },
                "selected_recovery_progress": {
                    "status": "blocked",
                    "start_report_json": str(prior_family_report_json.resolve()),
                    "configured_max_depth": 8,
                    "blocked_report_json": str(blocked_report.resolve()),
                    "recovery_plan_steps": [
                        {
                            "command": next_command,
                            "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                            "prior_family_report_json": str(blocked_report.resolve()),
                            "output_prefix": str(next_output.resolve()),
                            "target_family_report_json": str(prior_family_report_json.resolve()),
                            "source": "recorded",
                        }
                    ],
                    "blocked_report_diagnostics": {
                        "shared_candidate_prior_family_recovery_progress": {
                            "status": "existing_root",
                            "start_report_json": str(blocked_report.resolve()),
                            "configured_max_depth": 8,
                            "existing_root_report_json": str(existing_root.resolve()),
                            "recovery_plan_steps": [
                                {
                                    "command": recorded_command,
                                    "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                                    "prior_family_report_json": str(existing_root.resolve()),
                                    "output_prefix": str(blocked_report_output.resolve()),
                                    "target_family_report_json": str(blocked_report.resolve()),
                                    "source": "recorded",
                                }
                            ],
                        }
                    },
                },
            }

            with mock.patch.object(
                MODULE,
                "build_missing_prior_family_recovery_diagnostics",
                return_value=diagnostics,
            ):
                MODULE.write_prior_family_recovery_failure_summary(
                    summary_path=summary_path,
                    prior_family_report_json=prior_family_report_json,
                    restore_missing_prior_family_chain_requested=True,
                    restore_missing_prior_family_chain_max_depth=2,
                    restored_prior_family_recovery_steps=[],
                    error_message="missing prior family report json",
                )

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_diagnostics_source"],
                "selected_recovery_progress.blocked_report_diagnostics",
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_diagnostics_candidate_sources"],
                [
                    "selected_recovery_progress.blocked_report_diagnostics",
                    "inspection.blocked_report_diagnostics",
                ],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_missing_prior_family_report_json"],
                str(blocked_report.resolve()),
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_command_candidate_count"],
                2,
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recorded_recovery_commands"],
                [recorded_command],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_inferred_local_rebuild_commands"],
                [inferred_command],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_dependency_chain_lines"],
                [f"  - upstream blocker: {existing_root.resolve()}"],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_progress_candidate_sources"],
                ["shared_candidate_prior_family_recovery_progress"],
            )
            self.assertTrue(summary["prior_family_recovery_blocked_report_recovery_progress_present"])
            self.assertNotIn(
                "prior_family_recovery_blocked_report_recovery_progress_source",
                summary,
            )
            self.assertNotIn(
                "prior_family_recovery_blocked_report_recovery_status",
                summary,
            )
            self.assertEqual(
                [segment["source"] for segment in summary["prior_family_recovery_reconstruction_segments"]],
                [
                    "prior_family_recovery_blocked_report_command_candidates",
                    "prior_family_recovery",
                ],
            )
            self.assertEqual(summary["prior_family_recovery_reconstruction_command_count"], 3)
            self.assertEqual(
                summary["prior_family_recovery_reconstruction_commands"],
                [recorded_command, inferred_command, next_command],
            )

    def test_write_prior_family_recovery_failure_summary_marks_combined_command_and_recovery_progress_merge_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            summary_path = root / "sq-refresh-live-guard-summary.json"
            prior_family_report_json = root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
            blocked_report = root / "sq-20260512T1025Z-candidate-limit-live-refresh-family.json"
            existing_root = root / "sq-20260511T1354Z-live-refresh-family.json"
            blocked_report_output = root / "sq-20260512T1025Z-candidate-limit-live-refresh"
            later_output = root / "sq-20260512T1100Z-candidate-limit-live-refresh"
            recorded_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{existing_root} {blocked_report_output} --selection-mode require-command-capture-compatible"
            )
            later_recorded_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{blocked_report} {later_output} --selection-mode require-command-capture-compatible"
            )
            diagnostics = {
                "inspection": {
                    "status": "blocked",
                    "start_report_json": str(prior_family_report_json.resolve()),
                    "configured_max_depth": 2,
                    "recovery_plan_steps": [],
                    "blocked_report_json": str(blocked_report.resolve()),
                    "blocked_report_diagnostics": {
                        "missing_prior_family_report_json": str(blocked_report.resolve()),
                        "missing_prior_family_report_exists": False,
                        "recovery_command_candidate_count": 1,
                        "recorded_recovery_command_count": 1,
                        "inferred_local_rebuild_command_count": 0,
                        "recorded_recovery_commands": [recorded_command],
                        "inferred_local_rebuild_commands": [],
                        "dependency_chain_lines": [],
                    },
                },
                "selected_recovery_progress": {
                    "status": "blocked",
                    "start_report_json": str(prior_family_report_json.resolve()),
                    "configured_max_depth": 8,
                    "blocked_report_json": str(blocked_report.resolve()),
                    "recovery_plan_steps": [
                        {
                            "command": later_recorded_command,
                            "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                            "prior_family_report_json": str(blocked_report.resolve()),
                            "output_prefix": str(later_output.resolve()),
                            "target_family_report_json": str(blocked_report.resolve()),
                            "source": "recorded",
                        }
                    ],
                },
                "shared_candidate_prior_family_recovery_progress": {
                    "status": "blocked",
                    "start_report_json": str(prior_family_report_json.resolve()),
                    "configured_max_depth": 8,
                    "blocked_report_json": str(blocked_report.resolve()),
                    "blocked_report_diagnostics": {
                        "shared_candidate_prior_family_recovery_progress": {
                            "status": "existing_root",
                            "start_report_json": str(blocked_report.resolve()),
                            "configured_max_depth": 8,
                            "existing_root_report_json": str(existing_root.resolve()),
                            "recovery_plan_steps": [
                                {
                                    "command": recorded_command,
                                    "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                                    "prior_family_report_json": str(existing_root.resolve()),
                                    "output_prefix": str(blocked_report_output.resolve()),
                                    "target_family_report_json": str(blocked_report.resolve()),
                                    "source": "recorded",
                                }
                            ],
                        }
                    },
                },
            }

            with mock.patch.object(
                MODULE,
                "build_missing_prior_family_recovery_diagnostics",
                return_value=diagnostics,
            ):
                MODULE.write_prior_family_recovery_failure_summary(
                    summary_path=summary_path,
                    prior_family_report_json=prior_family_report_json,
                    restore_missing_prior_family_chain_requested=True,
                    restore_missing_prior_family_chain_max_depth=2,
                    restored_prior_family_recovery_steps=[],
                    error_message="missing prior family report json",
                )

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recorded_recovery_commands"],
                [recorded_command, later_recorded_command],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recovery_progress_candidate_sources"],
                ["shared_candidate_prior_family_recovery_progress"],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_selected_source_names"],
                [
                    "inspection.blocked_report_diagnostics",
                    "shared_candidate_prior_family_recovery_progress.blocked_report_diagnostics",
                    "prior_family_recovery_progress.selected_recovery_progress",
                ],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_merge_status"],
                "mixed_source_commands_and_recovery_progress",
            )
            self.assertEqual(
                summary[
                    "prior_family_recovery_blocked_report_mixed_source_command_merge_sources"
                ],
                ["prior_family_recovery_progress.selected_recovery_progress"],
            )
            self.assertEqual(
                summary[
                    "prior_family_recovery_blocked_report_mixed_source_recovery_progress_merge_sources"
                ],
                ["shared_candidate_prior_family_recovery_progress.blocked_report_diagnostics"],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_merge_field_names_by_source"][
                    "shared_candidate_prior_family_recovery_progress.blocked_report_diagnostics"
                ],
                ["shared_candidate_prior_family_recovery_progress"],
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_merge_field_names_by_source"][
                    "prior_family_recovery_progress.selected_recovery_progress"
                ],
                [
                    "recorded_recovery_command_count",
                    "recorded_recovery_commands",
                    "recovery_command_candidate_count",
                ],
            )
            checkpoint_summary_path = pathlib.Path(
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_summary_path"
                ]
            )
            checkpoint_summary = json.loads(checkpoint_summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                checkpoint_summary["blocked_report_selected_source_names"],
                [
                    "inspection.blocked_report_diagnostics",
                    "shared_candidate_prior_family_recovery_progress.blocked_report_diagnostics",
                    "prior_family_recovery_progress.selected_recovery_progress",
                ],
            )
            self.assertEqual(
                checkpoint_summary["blocked_report_merge_status"],
                "mixed_source_commands_and_recovery_progress",
            )
            self.assertEqual(
                checkpoint_summary["blocked_report_mixed_source_command_merge_sources"],
                ["prior_family_recovery_progress.selected_recovery_progress"],
            )
            self.assertEqual(
                checkpoint_summary["blocked_report_mixed_source_recovery_progress_merge_sources"],
                ["shared_candidate_prior_family_recovery_progress.blocked_report_diagnostics"],
            )

    def test_write_prior_family_recovery_failure_summary_keeps_recorded_command_records_in_summary_and_checkpoint(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            summary_path = root / "sq-refresh-live-guard-summary.json"
            prior_family_report_json = root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
            blocked_report = root / "sq-20260512T1025Z-candidate-limit-live-refresh-family.json"
            existing_root = root / "sq-20260511T1354Z-live-refresh-family.json"
            blocked_report_output = root / "sq-20260512T1025Z-candidate-limit-live-refresh"
            next_output = root / "sq-20260513T0433Z-candidate-limit-live-refresh"
            recovery_path = root / "sq-20260528T1945Z-candidate-limit-live-refresh-next117-live-guard-recovery.md"
            recorded_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{existing_root} {blocked_report_output} --selection-mode require-command-capture-compatible"
            )
            inferred_command = (
                "python3 scripts/rebuild_query_expand_broader_family_reports.py "
                f"1778584694994395389-2502563 {existing_root} {blocked_report_output} "
                "--selection-mode require-command-capture-compatible"
            )
            next_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{blocked_report} {next_output} --selection-mode require-command-capture-compatible"
            )
            recorded_command_record = {
                "command": recorded_command,
                "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                "prior_family_report_json": str(existing_root),
                "output_prefix": str(blocked_report_output),
                "target_family_report_json": str(blocked_report),
                "source": "recorded",
                "search_path": str(summary_path),
                "source_path": str(recovery_path),
            }
            diagnostics = {
                "inspection": {
                    "status": "blocked",
                    "start_report_json": str(prior_family_report_json.resolve()),
                    "configured_max_depth": 2,
                    "recovery_plan_steps": [],
                    "blocked_report_json": str(blocked_report.resolve()),
                    "blocked_report_diagnostics": {
                        "missing_prior_family_report_json": str(blocked_report.resolve()),
                        "missing_prior_family_report_exists": False,
                        "recovery_command_candidate_count": 2,
                        "recorded_recovery_command_count": 1,
                        "inferred_local_rebuild_command_count": 1,
                        "recorded_recovery_command_records": [recorded_command_record],
                        "recorded_recovery_commands": [recorded_command],
                        "inferred_local_rebuild_commands": [inferred_command],
                        "dependency_chain_lines": [
                            f"  - upstream blocker: {existing_root.resolve()}"
                        ],
                    },
                },
                "selected_recovery_progress": {
                    "status": "blocked",
                    "start_report_json": str(prior_family_report_json.resolve()),
                    "configured_max_depth": 8,
                    "blocked_report_json": str(blocked_report.resolve()),
                    "recovery_plan_steps": [
                        {
                            "command": next_command,
                            "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                            "prior_family_report_json": str(blocked_report.resolve()),
                            "output_prefix": str(next_output.resolve()),
                            "target_family_report_json": str(prior_family_report_json.resolve()),
                            "source": "recorded",
                        }
                    ],
                },
            }

            with mock.patch.object(
                MODULE,
                "build_missing_prior_family_recovery_diagnostics",
                return_value=diagnostics,
            ):
                MODULE.write_prior_family_recovery_failure_summary(
                    summary_path=summary_path,
                    prior_family_report_json=prior_family_report_json,
                    restore_missing_prior_family_chain_requested=True,
                    restore_missing_prior_family_chain_max_depth=2,
                    restored_prior_family_recovery_steps=[],
                    error_message="missing prior family report json",
                )

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recorded_recovery_command_records"],
                [
                    {
                        "command": recorded_command,
                        "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                        "prior_family_report_json": str(existing_root.resolve()),
                        "output_prefix": str(blocked_report_output.resolve()),
                        "target_family_report_json": str(blocked_report.resolve()),
                        "source": "recorded",
                        "search_path": str(summary_path.resolve()),
                        "source_path": str(recovery_path.resolve()),
                    }
                ],
            )
            checkpoint_summary_path = pathlib.Path(
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_summary_path"
                ]
            )
            checkpoint_summary = json.loads(checkpoint_summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                checkpoint_summary["blocked_report_diagnostics"]["recorded_recovery_command_records"],
                summary["prior_family_recovery_blocked_report_recorded_recovery_command_records"],
            )

    def test_write_prior_family_recovery_failure_summary_promotes_record_provenance_from_recovery_progress_when_blocked_report_is_empty(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            summary_path = root / "sq-refresh-live-guard-summary.json"
            prior_family_report_json = root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
            blocked_report = root / "sq-20260511T1354Z-live-refresh-family.json"
            next_output = root / "sq-20260511T1405Z-live-refresh"
            recovery_path = root / "sq-20260528T2012Z-candidate-limit-live-refresh-next118-live-guard-recovery.md"
            next_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{blocked_report} {next_output} --selection-mode require-command-capture-compatible"
            )
            recorded_command_record = {
                "command": next_command,
                "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                "prior_family_report_json": str(blocked_report.resolve()),
                "output_prefix": str(next_output.resolve()),
                "target_family_report_json": str((root / 'sq-20260511T1405Z-live-refresh-family.json').resolve()),
                "source": "recorded",
                "search_path": str(summary_path.resolve()),
                "source_path": str(recovery_path.resolve()),
            }
            diagnostics = {
                "inspection": {
                    "status": "blocked",
                    "start_report_json": str(prior_family_report_json.resolve()),
                    "configured_max_depth": 52,
                    "recovery_plan_steps": [],
                    "blocked_report_json": str(blocked_report.resolve()),
                    "blocked_report_diagnostics": {
                        "missing_prior_family_report_json": str(blocked_report.resolve()),
                        "missing_prior_family_report_exists": False,
                        "recovery_command_candidate_count": 0,
                        "recorded_recovery_command_count": 0,
                        "inferred_local_rebuild_command_count": 0,
                        "recorded_recovery_command_records": [],
                        "recorded_recovery_commands": [],
                        "inferred_local_rebuild_commands": [],
                        "dependency_chain_lines": [],
                    },
                },
                "selected_recovery_progress": {
                    "status": "blocked",
                    "start_report_json": str(prior_family_report_json.resolve()),
                    "configured_max_depth": 52,
                    "blocked_report_json": str(blocked_report.resolve()),
                    "recovery_plan_steps": [
                        {
                            "command": next_command,
                            "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                            "prior_family_report_json": str(blocked_report.resolve()),
                            "output_prefix": str(next_output.resolve()),
                            "target_family_report_json": str(
                                (root / 'sq-20260511T1405Z-live-refresh-family.json').resolve()
                            ),
                            "source": "recorded",
                        }
                    ],
                },
            }

            with mock.patch.object(
                MODULE,
                "build_missing_prior_family_recovery_diagnostics",
                return_value=diagnostics,
            ):
                with mock.patch.object(
                    MODULE,
                    "collect_recorded_recovery_command_records",
                    return_value=[recorded_command_record],
                ):
                    MODULE.write_prior_family_recovery_failure_summary(
                        summary_path=summary_path,
                        prior_family_report_json=prior_family_report_json,
                        restore_missing_prior_family_chain_requested=True,
                        restore_missing_prior_family_chain_max_depth=52,
                        restored_prior_family_recovery_steps=[],
                        error_message="missing prior family report json",
                    )

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_recorded_recovery_command_records"],
                [recorded_command_record],
            )
            checkpoint_summary_path = pathlib.Path(
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_summary_path"
                ]
            )
            checkpoint_summary = json.loads(checkpoint_summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                checkpoint_summary["blocked_report_diagnostics"]["recorded_recovery_command_records"],
                [recorded_command_record],
            )

    def test_write_prior_family_recovery_failure_summary_keeps_combined_source_names_in_same_target_first_manual_checkpoint(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            summary_path = root / "sq-refresh-live-guard-summary.json"
            prior_family_report_json = root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
            blocked_report = root / "sq-20260512T1025Z-candidate-limit-live-refresh-family.json"
            existing_root = root / "sq-20260511T1354Z-live-refresh-family.json"
            blocked_report_output = root / "sq-20260512T1025Z-candidate-limit-live-refresh"
            next_output = root / "sq-20260513T0433Z-candidate-limit-live-refresh"
            recorded_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{existing_root} {blocked_report_output} --selection-mode require-command-capture-compatible"
            )
            inferred_command = (
                "python3 scripts/rebuild_query_expand_broader_family_reports.py "
                f"1778584694994395389-2502563 {existing_root} {blocked_report_output} "
                "--selection-mode require-command-capture-compatible"
            )
            next_command = (
                "python3 scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{blocked_report} {next_output} --selection-mode require-command-capture-compatible"
            )
            diagnostics = {
                "inspection": {
                    "status": "blocked",
                    "start_report_json": str(prior_family_report_json.resolve()),
                    "configured_max_depth": 2,
                    "recovery_plan_steps": [],
                    "blocked_report_json": str(blocked_report.resolve()),
                    "blocked_report_diagnostics": {
                        "missing_prior_family_report_json": str(blocked_report.resolve()),
                        "missing_prior_family_report_exists": False,
                        "recovery_command_candidate_count": 2,
                        "recorded_recovery_command_count": 1,
                        "inferred_local_rebuild_command_count": 1,
                        "recorded_recovery_commands": [recorded_command],
                        "inferred_local_rebuild_commands": [inferred_command],
                        "dependency_chain_lines": [
                            f"  - upstream blocker: {existing_root.resolve()}"
                        ],
                    },
                },
                "selected_recovery_progress": {
                    "status": "blocked",
                    "start_report_json": str(prior_family_report_json.resolve()),
                    "configured_max_depth": 8,
                    "blocked_report_json": str(blocked_report.resolve()),
                    "recovery_plan_steps": [
                        {
                            "command": next_command,
                            "helper_name": "scripts/refresh_query_expand_broader_family_from_live_guard.py",
                            "prior_family_report_json": str(blocked_report.resolve()),
                            "output_prefix": str(next_output.resolve()),
                            "target_family_report_json": str(prior_family_report_json.resolve()),
                            "source": "recorded",
                        }
                    ],
                },
            }

            with mock.patch.object(
                MODULE,
                "build_missing_prior_family_recovery_diagnostics",
                return_value=diagnostics,
            ):
                MODULE.write_prior_family_recovery_failure_summary(
                    summary_path=summary_path,
                    prior_family_report_json=prior_family_report_json,
                    restore_missing_prior_family_chain_requested=True,
                    restore_missing_prior_family_chain_max_depth=2,
                    restored_prior_family_recovery_steps=[],
                    error_message="missing prior family report json",
                )

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                [segment["source"] for segment in summary["prior_family_recovery_reconstruction_segments"]],
                ["prior_family_recovery_blocked_report_command_candidates"],
            )
            self.assertEqual(
                summary["prior_family_recovery_reconstruction_segments"][0]["commands"],
                [recorded_command, next_command, inferred_command],
            )
            self.assertEqual(
                summary["prior_family_recovery_reconstruction_segments"][0]["source_names"],
                [
                    "prior_family_recovery_blocked_report_recorded_recovery_commands",
                    "prior_family_recovery_blocked_report_inferred_local_rebuild_commands",
                ],
            )
            self.assertEqual(
                summary["prior_family_recovery_reconstruction_first_manual_intervention_source"],
                "prior_family_recovery_blocked_report_command_candidates",
            )
            self.assertEqual(
                summary["prior_family_recovery_reconstruction_first_manual_intervention_source_names"],
                [
                    "prior_family_recovery_blocked_report_recorded_recovery_commands",
                    "prior_family_recovery_blocked_report_inferred_local_rebuild_commands",
                ],
            )
            checkpoint_summary_path = pathlib.Path(
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_summary_path"
                ]
            )
            checkpoint_summary = json.loads(checkpoint_summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                checkpoint_summary["source_names"],
                [
                    "prior_family_recovery_blocked_report_recorded_recovery_commands",
                    "prior_family_recovery_blocked_report_inferred_local_rebuild_commands",
                ],
            )
            reconstruction_script = pathlib.Path(
                summary["prior_family_recovery_reconstruction_script_path"]
            ).read_text(encoding="utf-8")
            self.assertIn(
                "# Combined source names: prior_family_recovery_blocked_report_recorded_recovery_commands, prior_family_recovery_blocked_report_inferred_local_rebuild_commands",
                reconstruction_script,
            )
            recovery_document = pathlib.Path(
                summary["prior_family_recovery_document_path"]
            ).read_text(encoding="utf-8")
            self.assertIn(
                "Combined source names: `prior_family_recovery_blocked_report_recorded_recovery_commands | prior_family_recovery_blocked_report_inferred_local_rebuild_commands`",
                recovery_document,
            )

    def test_write_prior_family_recovery_failure_summary_ignores_empty_blocked_report_diagnostics_placeholders(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            summary_path = root / "sq-refresh-live-guard-summary.json"
            prior_family_report_json = root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
            blocked_report = root / "sq-20260511T1354Z-live-refresh-family.json"
            diagnostics = {
                "inspection": {
                    "status": "depth_exhausted",
                    "start_report_json": str(prior_family_report_json.resolve()),
                    "configured_max_depth": 1,
                    "recovery_plan_steps": [],
                    "blocked_report_diagnostics": {},
                    "terminal_state": {
                        "status": "blocked",
                        "report_json": str(blocked_report.resolve()),
                        "blocked_report_diagnostics": {
                            "missing_prior_family_report_json": str(blocked_report.resolve()),
                            "missing_prior_family_report_exists": False,
                            "recovery_command_candidate_count": 0,
                            "recorded_recovery_command_count": 0,
                            "inferred_local_rebuild_command_count": 0,
                            "recorded_recovery_commands": [],
                            "inferred_local_rebuild_commands": [],
                            "dependency_chain_lines": [],
                        },
                    },
                },
            }

            with mock.patch.object(
                MODULE,
                "build_missing_prior_family_recovery_diagnostics",
                return_value=diagnostics,
            ):
                MODULE.write_prior_family_recovery_failure_summary(
                    summary_path=summary_path,
                    prior_family_report_json=prior_family_report_json,
                    restore_missing_prior_family_chain_requested=True,
                    restore_missing_prior_family_chain_max_depth=1,
                    restored_prior_family_recovery_steps=[],
                    error_message="missing prior family report json",
                )

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_diagnostics_source"],
                "inspection.terminal_state.blocked_report_diagnostics",
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_diagnostics_candidate_sources"],
                ["inspection.terminal_state.blocked_report_diagnostics"],
            )
            self.assertTrue(summary["prior_family_recovery_blocked_report_diagnostics_present"])
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_missing_prior_family_report_json"],
                str(blocked_report.resolve()),
            )

    def test_write_prior_family_recovery_failure_summary_ignores_empty_blocked_report_list_only_placeholders(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            summary_path = root / "sq-refresh-live-guard-summary.json"
            prior_family_report_json = root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
            blocked_report = root / "sq-20260511T1354Z-live-refresh-family.json"
            diagnostics = {
                "inspection": {
                    "status": "depth_exhausted",
                    "start_report_json": str(prior_family_report_json.resolve()),
                    "configured_max_depth": 1,
                    "recovery_plan_steps": [],
                    "blocked_report_diagnostics": {
                        "recorded_recovery_commands": [],
                    },
                    "terminal_state": {
                        "status": "blocked",
                        "report_json": str(blocked_report.resolve()),
                        "blocked_report_diagnostics": {
                            "missing_prior_family_report_json": str(blocked_report.resolve()),
                            "missing_prior_family_report_exists": False,
                            "recovery_command_candidate_count": 0,
                            "recorded_recovery_command_count": 0,
                            "inferred_local_rebuild_command_count": 0,
                            "recorded_recovery_commands": [],
                            "inferred_local_rebuild_commands": [],
                            "dependency_chain_lines": [],
                        },
                    },
                },
            }

            with mock.patch.object(
                MODULE,
                "build_missing_prior_family_recovery_diagnostics",
                return_value=diagnostics,
            ):
                MODULE.write_prior_family_recovery_failure_summary(
                    summary_path=summary_path,
                    prior_family_report_json=prior_family_report_json,
                    restore_missing_prior_family_chain_requested=True,
                    restore_missing_prior_family_chain_max_depth=1,
                    restored_prior_family_recovery_steps=[],
                    error_message="missing prior family report json",
                )

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_diagnostics_source"],
                "inspection.terminal_state.blocked_report_diagnostics",
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_diagnostics_candidate_sources"],
                ["inspection.terminal_state.blocked_report_diagnostics"],
            )
            self.assertTrue(summary["prior_family_recovery_blocked_report_diagnostics_present"])
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_missing_prior_family_report_json"],
                str(blocked_report.resolve()),
            )

    def test_write_prior_family_recovery_failure_summary_ignores_zero_count_blocked_report_placeholders(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            summary_path = root / "sq-refresh-live-guard-summary.json"
            prior_family_report_json = root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
            blocked_report = root / "sq-20260511T1354Z-live-refresh-family.json"
            diagnostics = {
                "inspection": {
                    "status": "depth_exhausted",
                    "start_report_json": str(prior_family_report_json.resolve()),
                    "configured_max_depth": 1,
                    "recovery_plan_steps": [],
                    "blocked_report_diagnostics": {
                        "missing_prior_family_report_exists": False,
                        "recovery_command_candidate_count": 0,
                        "recorded_recovery_command_count": 0,
                        "inferred_local_rebuild_command_count": 0,
                    },
                    "terminal_state": {
                        "status": "blocked",
                        "report_json": str(blocked_report.resolve()),
                        "blocked_report_diagnostics": {
                            "missing_prior_family_report_json": str(blocked_report.resolve()),
                            "missing_prior_family_report_exists": False,
                            "recovery_command_candidate_count": 0,
                            "recorded_recovery_command_count": 0,
                            "inferred_local_rebuild_command_count": 0,
                            "recorded_recovery_commands": [],
                            "inferred_local_rebuild_commands": [],
                            "dependency_chain_lines": [],
                        },
                    },
                },
            }

            with mock.patch.object(
                MODULE,
                "build_missing_prior_family_recovery_diagnostics",
                return_value=diagnostics,
            ):
                MODULE.write_prior_family_recovery_failure_summary(
                    summary_path=summary_path,
                    prior_family_report_json=prior_family_report_json,
                    restore_missing_prior_family_chain_requested=True,
                    restore_missing_prior_family_chain_max_depth=1,
                    restored_prior_family_recovery_steps=[],
                    error_message="missing prior family report json",
                )

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_diagnostics_source"],
                "inspection.terminal_state.blocked_report_diagnostics",
            )
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_diagnostics_candidate_sources"],
                ["inspection.terminal_state.blocked_report_diagnostics"],
            )
            self.assertTrue(summary["prior_family_recovery_blocked_report_diagnostics_present"])
            self.assertEqual(
                summary["prior_family_recovery_blocked_report_missing_prior_family_report_json"],
                str(blocked_report.resolve()),
            )

    def test_main_can_restore_missing_prior_family_chain_before_running_live_guard(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            existing_prior = root / "sq-20260513T0205Z-candidate-limit-live-refresh-family.json"
            existing_prior.write_text("{}\n", encoding="utf-8")
            nested_missing_prior = root / "sq-20260513T0345Z-candidate-limit-live-refresh-family.json"
            missing_prior = root / "sq-20260513T0433Z-candidate-limit-live-refresh-family.json"
            nested_output_prefix = root / "sq-20260513T0345Z-candidate-limit-live-refresh"
            missing_output_prefix = root / "sq-20260513T0433Z-candidate-limit-live-refresh"
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            docs_path = root / "STATUS.md"
            docs_path.write_text(
                "- Rebuild with `python3 scripts/rebuild_query_expand_broader_family_reports.py "
                f"1778646876245304719-4143695 {nested_missing_prior} {missing_output_prefix} "
                "--selection-mode require-command-capture-compatible`\n"
                "- Refresh with `python3 -m py_compile scripts/refresh_query_expand_broader_family_from_live_guard.py "
                "tests/test_refresh_query_expand_broader_family_from_live_guard.py && python3 "
                "scripts/refresh_query_expand_broader_family_from_live_guard.py "
                f"{existing_prior} {nested_output_prefix} --selection-mode require-command-capture-compatible`\n",
                encoding="utf-8",
            )
            output_prefix = root / "artifacts" / "sq-refresh"
            bundle_label = "1778529985228726963-1045239"

            live_guard = subprocess.CompletedProcess(
                args=["cargo"],
                returncode=0,
                stdout=(
                    f"replay-aware artifact bundle: /tmp/query-expand-side-by-side/{bundle_label}\n"
                ),
                stderr="",
            )
            rebuild = subprocess.CompletedProcess(args=["python3"], returncode=0, stdout="", stderr="")

            def run_side_effect(argv, **kwargs):
                if argv[:2] == ["bash", "-lc"]:
                    self.assertEqual(kwargs.get("cwd"), MODULE.REPO_ROOT)
                    command = argv[2]
                    if str(missing_output_prefix) in command:
                        write_stub_rebuilt_reports(missing_output_prefix)
                    elif str(nested_output_prefix) in command:
                        self.assertIn("--restore-missing-prior-family-chain", command)
                        write_stub_rebuilt_reports(nested_output_prefix)
                    else:
                        raise AssertionError(f"unexpected recovery command: {command}")
                    return subprocess.CompletedProcess(args=argv, returncode=0, stdout="", stderr="")

                if argv[:3] == ["cargo", "test", "-q"]:
                    return live_guard

                if len(argv) >= 2 and argv[1] == str(rebuild_script):
                    write_rebuilt_reports_with_evidence_claims(output_prefix, bundle_label)
                    return rebuild

                raise AssertionError(f"unexpected subprocess call: {argv}")

            stdout_buffer = io.StringIO()
            with mock.patch.object(MODULE, "PRIOR_FAMILY_RECOVERY_SEARCH_PATHS", (docs_path,)):
                with mock.patch.object(MODULE.subprocess, "run", side_effect=run_side_effect):
                    argv = [
                        "refresh",
                        str(missing_prior),
                        str(output_prefix),
                        "--rebuild-script",
                        str(rebuild_script),
                        "--restore-missing-prior-family-chain",
                    ]
                    with mock.patch.object(MODULE.sys, "argv", argv):
                        with contextlib.redirect_stdout(stdout_buffer):
                            exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            self.assertTrue(missing_prior.exists())
            summary = json.loads(
                (output_prefix.parent / "sq-refresh-live-guard-summary.json").read_text(encoding="utf-8")
            )
            self.assertEqual(summary["restored_prior_family_recovery_step_count"], 2)
            self.assertEqual(
                summary["restored_prior_family_recovery_targets"],
                [
                    str(nested_missing_prior.resolve()),
                    str(missing_prior.resolve()),
                ],
            )
            self.assertIn(
                "restored_prior_family_recovery_step_count=2",
                stdout_buffer.getvalue(),
            )

    def test_main_records_separate_pair_family_and_reread_claims_in_summary_and_reports(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_family = root / "prior-family.json"
            prior_family.write_text("{}", encoding="utf-8")
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            output_prefix = root / "artifacts" / "sq-refresh"
            bundle_label = "1778529985228726963-1045239"

            live_guard = subprocess.CompletedProcess(
                args=["cargo"],
                returncode=0,
                stdout=(
                    f"replay-aware artifact bundle: /tmp/query-expand-side-by-side/{bundle_label}\n"
                ),
                stderr="",
            )
            rebuild = subprocess.CompletedProcess(args=["python3"], returncode=0, stdout="", stderr="")

            def run_side_effect(*args, **kwargs):
                call_index = run_side_effect.call_count
                run_side_effect.call_count += 1
                if call_index == 0:
                    return live_guard
                write_rebuilt_reports_with_evidence_claims(output_prefix, bundle_label)
                return rebuild

            run_side_effect.call_count = 0

            stdout_buffer = io.StringIO()
            with mock.patch.object(MODULE.subprocess, "run", side_effect=run_side_effect):
                argv = [
                    "refresh",
                    str(prior_family),
                    str(output_prefix),
                    "--rebuild-script",
                    str(rebuild_script),
                ]
                with mock.patch.object(MODULE.sys, "argv", argv):
                    with contextlib.redirect_stdout(stdout_buffer):
                        exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)

            stdout_text = stdout_buffer.getvalue()
            self.assertIn(
                "shared_runtime_only_blockers=replay_order,query_two,later_query_drift",
                stdout_text,
            )
            self.assertIn(
                "after_reset_row_relation=matches_smart_query_default_only",
                stdout_text,
            )
            self.assertIn(
                "after_reset_row_relation_summary=after-reset matches smart-query default only",
                stdout_text,
            )
            self.assertIn(
                "after_reset_matching_smart_query_rows=smart_query_default",
                stdout_text,
            )
            self.assertIn(
                "after_reset_qmd_row_relation=matches_qmd_default_only",
                stdout_text,
            )
            self.assertIn(
                "after_reset_qmd_row_relation_summary=qmd after-reset matches qmd default only",
                stdout_text,
            )
            self.assertIn(
                "newest_local_pair_local_qmd_internal_buckets=replay_order",
                stdout_text,
            )
            self.assertIn(
                "newest_local_pair_local_default_alignment=exact_match",
                stdout_text,
            )
            self.assertIn(
                "newest_local_pair_local_replay_alignment=exact_match",
                stdout_text,
            )
            self.assertIn(
                "newest_local_pair_query_document_source=qmd-output-revealed-typed-query",
                stdout_text,
            )
            self.assertIn(
                "newest_local_pair_query_shape_summary=source=qmd-output-revealed-typed-query; query_signature=vec:release audit | lex:release audit; expansion_signature=expand:broader-notes+hyde=release audit | expand:release audit",
                stdout_text,
            )
            self.assertIn(
                "after_reset_matching_qmd_rows=qmd_default",
                stdout_text,
            )
            self.assertIn(
                "authoritative_only_runtime_only_blockers=",
                stdout_text,
            )
            self.assertIn(
                "authoritative_family_bundle_count_contract_review_status=pending_explicit_review",
                stdout_text,
            )
            self.assertIn(
                "authoritative_family_pending_explicit_review_bundle_count_drift_lines=default_order=default order (bundle count: 304 -> 315)",
                stdout_text,
            )
            self.assertIn(
                "matching_current_code_reread_bundle_count_contract_review_status=not_active",
                stdout_text,
            )
            self.assertIn(
                "matching_current_code_reread_pending_explicit_review_bundle_count_drift_lines=",
                stdout_text,
            )
            self.assertIn(
                "authoritative_family_active_latest_local_red_anchor_relation=older_than_newest_local_bundle",
                stdout_text,
            )
            self.assertIn(
                "authoritative_family_newest_emitted_vs_active_red_anchor_status=locally_green_newest_bundle_keeps_older_red_anchor_active",
                stdout_text,
            )
            self.assertIn(
                "authoritative_family_newest_emitted_transition_current_relation=locally_green_newest_bundle_keeps_older_red_anchor_active",
                stdout_text,
            )
            self.assertIn(
                "authoritative_family_newest_emitted_vs_active_red_anchor_summary=bundle 1777551016467431498-36417: relation=locally_green_newest_bundle_keeps_older_red_anchor_active; reopened_local=replay_order; qmd_internal=after_reset_order; qmd_default_replay=diverged; default_alignment=exact_match; replay_alignment=exact_match; after_reset_smart_query=matches_smart_query_default_only; after_reset_qmd=matches_qmd_default_only; query_source=qmd-output-revealed-typed-query; query_shape=[source=qmd-output-revealed-typed-query; query_signature=vec:release audit | lex:release audit; expansion_signature=expand:broader-notes+hyde=release audit | expand:release audit]; active_red_anchor=1777551016467431498-36416",
                stdout_text,
            )
            self.assertIn(
                "authoritative_family_newest_emitted_query_document_source=qmd-output-revealed-typed-query",
                stdout_text,
            )
            self.assertIn(
                "authoritative_family_newest_emitted_local_default_alignment=exact_match",
                stdout_text,
            )
            self.assertIn(
                "authoritative_family_newest_emitted_local_replay_alignment=exact_match",
                stdout_text,
            )
            self.assertIn(
                "authoritative_family_newest_emitted_qmd_default_replay_relation=diverged",
                stdout_text,
            )
            self.assertIn(
                "authoritative_family_newest_emitted_after_reset_row_relation=matches_smart_query_default_only",
                stdout_text,
            )
            self.assertIn(
                "authoritative_family_newest_emitted_after_reset_row_relation_summary=after-reset matches smart-query default only",
                stdout_text,
            )
            self.assertIn(
                "authoritative_family_newest_emitted_after_reset_qmd_row_relation=matches_qmd_default_only",
                stdout_text,
            )
            self.assertIn(
                "authoritative_family_newest_emitted_after_reset_qmd_row_relation_summary=qmd after-reset matches qmd default only",
                stdout_text,
            )
            self.assertIn(
                "authoritative_family_newest_emitted_query_shape_summary=source=qmd-output-revealed-typed-query; query_signature=vec:release audit | lex:release audit; expansion_signature=expand:broader-notes+hyde=release audit | expand:release audit",
                stdout_text,
            )
            self.assertIn(
                "authoritative_family_active_latest_local_red_anchor_summary=bundle 1777551016467431498-36416: relation=older_than_newest_local_bundle; reopened_local=default_order, replay_order; transition=active latest local red anchor moved 1777551016467431498-36415 -> 1777551016467431498-36416",
                stdout_text,
            )
            self.assertIn(
                "matching_current_code_reread_active_latest_local_red_anchor_relation=older_than_newest_local_bundle",
                stdout_text,
            )
            self.assertIn(
                "matching_current_code_reread_newest_emitted_vs_active_red_anchor_status=locally_green_newest_bundle_keeps_older_red_anchor_active",
                stdout_text,
            )
            self.assertIn(
                "matching_current_code_reread_newest_emitted_transition_current_relation=locally_green_newest_bundle_keeps_older_red_anchor_active",
                stdout_text,
            )
            self.assertIn(
                "matching_current_code_reread_newest_emitted_vs_active_red_anchor_summary=bundle 1777551016467431498-36417: relation=locally_green_newest_bundle_keeps_older_red_anchor_active; reopened_local=replay_order; qmd_internal=after_reset_order; qmd_default_replay=diverged; default_alignment=exact_match; replay_alignment=exact_match; after_reset_smart_query=matches_smart_query_default_only; after_reset_qmd=matches_qmd_default_only; query_source=qmd-output-revealed-typed-query; query_shape=[source=qmd-output-revealed-typed-query; query_signature=vec:release audit | lex:release audit; expansion_signature=expand:broader-notes+hyde=release audit | expand:release audit]; active_red_anchor=1777551016467431498-36416",
                stdout_text,
            )
            self.assertIn(
                "matching_current_code_reread_newest_emitted_query_document_source=qmd-output-revealed-typed-query",
                stdout_text,
            )
            self.assertIn(
                "matching_current_code_reread_newest_emitted_local_default_alignment=exact_match",
                stdout_text,
            )
            self.assertIn(
                "matching_current_code_reread_newest_emitted_local_replay_alignment=exact_match",
                stdout_text,
            )
            self.assertIn(
                "matching_current_code_reread_newest_emitted_qmd_default_replay_relation=diverged",
                stdout_text,
            )
            self.assertIn(
                "matching_current_code_reread_newest_emitted_after_reset_row_relation=matches_smart_query_default_only",
                stdout_text,
            )
            self.assertIn(
                "matching_current_code_reread_newest_emitted_after_reset_row_relation_summary=after-reset matches smart-query default only",
                stdout_text,
            )
            self.assertIn(
                "matching_current_code_reread_newest_emitted_after_reset_qmd_row_relation=matches_qmd_default_only",
                stdout_text,
            )
            self.assertIn(
                "matching_current_code_reread_newest_emitted_after_reset_qmd_row_relation_summary=qmd after-reset matches qmd default only",
                stdout_text,
            )
            self.assertIn(
                "matching_current_code_reread_newest_emitted_query_shape_summary=source=qmd-output-revealed-typed-query; query_signature=vec:release audit | lex:release audit; expansion_signature=expand:broader-notes+hyde=release audit | expand:release audit",
                stdout_text,
            )
            self.assertIn(
                "newest_local_pair_qmd_default_replay_relation=diverged",
                stdout_text,
            )
            self.assertIn(
                "latest_local_anchor_freeze_vs_runtime_relation_summary=latest_local_open=none; latest_local_default_alignment=exact_match; latest_local_replay_alignment=exact_match; latest_local_qmd_default_replay=diverged; latest_local_qmd_internal=replay_order; latest_local_after_reset_smart_query=matches_smart_query_default_only; latest_local_after_reset_qmd=matches_qmd_default_only; latest_local_query_shape=[source=qmd-output-revealed-typed-query; query_signature=vec:release audit | lex:release audit; expansion_signature=expand:broader-notes+hyde=release audit | expand:release audit]; family_runtime_only=replay_order, query_two, later_query_drift; family_status=freeze_narrower_target_runtime_blocked; newest_emitted_vs_active_red_anchor=bundle 1777551016467431498-36417: relation=locally_green_newest_bundle_keeps_older_red_anchor_active; reopened_local=replay_order; qmd_internal=after_reset_order; qmd_default_replay=diverged; default_alignment=exact_match; replay_alignment=exact_match; after_reset_smart_query=matches_smart_query_default_only; after_reset_qmd=matches_qmd_default_only; query_source=qmd-output-revealed-typed-query; query_shape=[source=qmd-output-revealed-typed-query; query_signature=vec:release audit | lex:release audit; expansion_signature=expand:broader-notes+hyde=release audit | expand:release audit]; active_red_anchor=1777551016467431498-36416; active_latest_local_red_anchor=bundle 1777551016467431498-36416: relation=older_than_newest_local_bundle; reopened_local=default_order, replay_order; transition=active latest local red anchor moved 1777551016467431498-36415 -> 1777551016467431498-36416",
                stdout_text,
            )

            _, _, summary_path = MODULE.build_transcript_paths(output_prefix)
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                summary["evidence_claims"]["newest_local_pair"]["status"],
                "green_on_default_and_replay_after_reset_closed",
            )
            self.assertEqual(
                summary["evidence_claims"]["authoritative_family"]["continuity_status"],
                "carried_forward_with_accepted_bundle_count_drift",
            )
            self.assertEqual(
                summary["evidence_claims"]["authoritative_family"]["prior_family_report_reference_status"],
                "comparable_family_refresh",
            )
            self.assertEqual(
                summary["evidence_claims"]["authoritative_family"]["prior_family_report_reference_summary"],
                "family uses the active comparable refresh",
            )
            self.assertEqual(
                summary["evidence_claims"]["matching_current_code_reread"]["continuity_status"],
                "carried_forward_exactly",
            )
            self.assertEqual(
                summary["evidence_claims"]["matching_current_code_reread"]["prior_family_report_reference_status"],
                "frozen_subset_reread",
            )
            self.assertEqual(
                summary["evidence_claims"]["matching_current_code_reread"]["prior_family_report_reference_summary"],
                "reread reuses the frozen selected bundle subset",
            )
            self.assertEqual(
                summary["evidence_claims"]["newest_local_pair"]["local_open_bucket_keys"],
                [],
            )
            self.assertEqual(
                summary["evidence_claims"]["newest_local_pair"]["local_closed_bucket_keys"],
                ["default_order", "replay_order", "after_reset_order"],
            )
            self.assertTrue(
                summary["evidence_claims"]["newest_local_pair"]["local_replay_exact_match"]
            )
            self.assertEqual(
                summary["evidence_claims"]["newest_local_pair"]["local_replay_alignment_status"],
                "exact_match",
            )
            self.assertEqual(
                summary["evidence_claims"]["newest_local_pair"]["local_replay_alignment_summary"],
                "smart-query replay already exact-matches qmd replay on this sibling",
            )
            self.assertEqual(
                summary["evidence_claims"]["newest_local_pair"]["local_qmd_internal_bucket_keys"],
                ["replay_order"],
            )
            self.assertEqual(
                summary["evidence_claims"]["newest_local_pair"]["local_qmd_internal_bucket_labels"],
                ["replay order"],
            )
            self.assertEqual(
                summary["evidence_claims"]["newest_local_pair"]["local_qmd_internal_shape_summary"],
                "qmd replay diverges from qmd default (#1: epsilon.md != beta.md); qmd after-reset matches qmd default only",
            )
            self.assertEqual(
                summary["evidence_claims"]["newest_local_pair"]["after_reset_row_relation"],
                "matches_smart_query_default_only",
            )
            self.assertEqual(
                summary["evidence_claims"]["newest_local_pair"]["after_reset_matching_smart_query_rows"],
                ["smart_query_default"],
            )
            self.assertEqual(
                summary["evidence_claims"]["newest_local_pair"]["after_reset_qmd_row_relation"],
                "matches_qmd_default_only",
            )
            self.assertEqual(
                summary["evidence_claims"]["newest_local_pair"]["after_reset_matching_qmd_rows"],
                ["qmd_default"],
            )
            self.assertEqual(
                summary["evidence_claims"]["authoritative_family"]["carried_drift_bucket_keys"],
                ["default_order", "after_reset_order"],
            )
            self.assertEqual(
                summary["evidence_claims"]["authoritative_family"]["runtime_blocking_bucket_keys"],
                ["default_order", "replay_order", "after_reset_order", "query_two", "later_query_drift"],
            )
            self.assertEqual(
                summary["evidence_claims"]["authoritative_family"]["runtime_only_blocking_bucket_keys"],
                ["replay_order", "query_two", "later_query_drift"],
            )
            self.assertEqual(
                summary["evidence_claims"]["authoritative_family"]["runtime_blocking_changed_bucket_keys"],
                ["default_order", "after_reset_order"],
            )
            self.assertEqual(
                summary["evidence_claims"]["authoritative_family"]["bundle_count_contract_review_status"],
                "pending_explicit_review",
            )
            self.assertEqual(
                summary["evidence_claims"]["authoritative_family"]["pending_explicit_review_bucket_keys"],
                ["default_order", "replay_order", "after_reset_order", "query_two", "later_query_drift"],
            )
            self.assertEqual(
                summary["evidence_claims"]["current_code_honesty_delta"]["status"],
                "current_code_reread_broader_runtime_only_blockers",
            )
            self.assertEqual(
                summary["evidence_claims"]["current_code_honesty_delta"]["current_code_only_runtime_only_blocking_bucket_keys"],
                ["default_order", "after_reset_order"],
            )
            self.assertEqual(
                summary["evidence_claims"]["current_code_honesty_delta"]["shared_runtime_only_blocking_bucket_keys"],
                ["replay_order", "query_two", "later_query_drift"],
            )
            self.assertEqual(
                summary["evidence_claims"]["current_code_honesty_delta"]["authoritative_only_runtime_only_blocking_bucket_keys"],
                [],
            )
            self.assertEqual(
                summary["evidence_claims"]["current_code_honesty_delta"]["authoritative_carried_but_current_code_runtime_only_bucket_keys"],
                ["default_order", "after_reset_order"],
            )
            self.assertEqual(summary["selected_bundle_label"], summary["bundle_label"])
            self.assertEqual(summary["selected_bundle_dir"], summary["bundle_path"])
            self.assertEqual(summary["pair_report_json"], summary["pair_json"])
            self.assertEqual(summary["family_report_json"], summary["family_json"])
            self.assertEqual(
                summary["current_code_reread_report_json"],
                summary["current_code_reread_json"],
            )
            self.assertEqual(
                summary["authoritative_family_continuity_status"],
                summary["evidence_claims"]["authoritative_family"]["continuity_status"],
            )
            self.assertEqual(
                summary["authoritative_family_freeze_gate_status"],
                summary["evidence_claims"]["authoritative_family"]["freeze_gate_status"],
            )
            self.assertEqual(
                summary["authoritative_family_runtime_retarget_gate_status"],
                summary["evidence_claims"]["authoritative_family"]["runtime_retarget_gate_status"],
            )
            self.assertEqual(
                summary["authoritative_family_prior_family_report_reference_status"],
                summary["evidence_claims"]["authoritative_family"]["prior_family_report_reference_status"],
            )
            self.assertEqual(
                summary["authoritative_family_prior_family_report_reference_summary"],
                summary["evidence_claims"]["authoritative_family"]["prior_family_report_reference_summary"],
            )
            self.assertEqual(
                summary["authoritative_family_runtime_blocking_bucket_keys"],
                summary["evidence_claims"]["authoritative_family"]["runtime_blocking_bucket_keys"],
            )
            self.assertEqual(
                summary["authoritative_family_runtime_blocking_changed_bucket_keys"],
                summary["evidence_claims"]["authoritative_family"]["runtime_blocking_changed_bucket_keys"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_prior_family_report_reference_status"],
                summary["evidence_claims"]["matching_current_code_reread"]["prior_family_report_reference_status"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_prior_family_report_reference_summary"],
                summary["evidence_claims"]["matching_current_code_reread"]["prior_family_report_reference_summary"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_runtime_blocking_bucket_keys"],
                summary["evidence_claims"]["matching_current_code_reread"]["runtime_blocking_bucket_keys"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_bundle_count_contract_review_status"],
                summary["evidence_claims"]["matching_current_code_reread"]["bundle_count_contract_review_status"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_pending_explicit_review_bucket_keys"],
                summary["evidence_claims"]["matching_current_code_reread"]["pending_explicit_review_bucket_keys"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_runtime_only_blocking_bucket_keys"],
                summary["evidence_claims"]["matching_current_code_reread"]["runtime_only_blocking_bucket_keys"],
            )
            self.assertEqual(
                summary["newest_local_pair_status"],
                "green_on_default_and_replay_after_reset_closed",
            )
            self.assertTrue(summary["newest_local_pair_local_default_exact_match"])
            self.assertEqual(
                summary["newest_local_pair_local_default_alignment_status"],
                "exact_match",
            )
            self.assertEqual(
                summary["newest_local_pair_local_default_alignment_summary"],
                "smart-query default already exact-matches qmd default on this sibling",
            )
            self.assertTrue(summary["newest_local_pair_local_replay_exact_match"])
            self.assertEqual(
                summary["newest_local_pair_local_replay_alignment_status"],
                "exact_match",
            )
            self.assertEqual(
                summary["newest_local_pair_local_replay_alignment_summary"],
                "smart-query replay already exact-matches qmd replay on this sibling",
            )
            self.assertFalse(
                summary["newest_local_pair_local_replay_lex_only_exact_match"]
            )
            self.assertFalse(
                summary["newest_local_pair_local_replay_vec_only_exact_match"]
            )
            self.assertIsNone(
                summary["newest_local_pair_local_replay_lex_only_divergence"]
            )
            self.assertIsNone(
                summary["newest_local_pair_local_replay_vec_only_divergence"]
            )
            self.assertEqual(
                summary["newest_local_pair_local_qmd_internal_bucket_keys"],
                ["replay_order"],
            )
            self.assertEqual(
                summary["newest_local_pair_local_qmd_internal_bucket_labels"],
                ["replay order"],
            )
            self.assertEqual(
                summary["newest_local_pair_local_qmd_internal_shape_summary"],
                "qmd replay diverges from qmd default (#1: epsilon.md != beta.md); qmd after-reset matches qmd default only",
            )
            self.assertEqual(
                summary["newest_local_pair_qmd_default_replay_relation_status"],
                "diverged",
            )
            self.assertEqual(
                summary["newest_local_pair_qmd_default_replay_relation_summary"],
                "qmd replay diverges from qmd default (#1: epsilon.md != beta.md)",
            )
            self.assertEqual(
                summary["newest_local_pair_query_document_source"],
                "qmd-output-revealed-typed-query",
            )
            self.assertEqual(
                summary["newest_local_pair_query_document_signature"],
                ["vec:release audit", "lex:release audit"],
            )
            self.assertEqual(
                summary["newest_local_pair_expansion_signature"],
                [
                    "expand:broader-notes+hyde=release audit",
                    "expand:release audit",
                ],
            )
            self.assertEqual(
                summary["newest_local_pair_query_shape_summary"],
                "source=qmd-output-revealed-typed-query; query_signature=vec:release audit | lex:release audit; expansion_signature=expand:broader-notes+hyde=release audit | expand:release audit",
            )
            self.assertEqual(summary["after_reset_row_relation"], "matches_smart_query_default_only")
            self.assertEqual(
                summary["after_reset_row_relation_summary"],
                "after-reset matches smart-query default only",
            )
            self.assertEqual(summary["after_reset_qmd_row_relation"], "matches_qmd_default_only")
            self.assertEqual(
                summary["after_reset_qmd_row_relation_summary"],
                "qmd after-reset matches qmd default only",
            )
            self.assertEqual(
                summary["order_vs_replay_first_divergence"],
                "#1: epsilon.md != beta.md",
            )
            self.assertEqual(summary["qmd_source_dist_root"], "/tmp/qmd-dist")
            self.assertIn(
                "open=none; closed=default_order, replay_order, after_reset_order; default_alignment=exact_match; replay_alignment=exact_match; qmd_default_replay=diverged; qmd_internal=replay_order; query_source=qmd-output-revealed-typed-query; query_shape=[source=qmd-output-revealed-typed-query; query_signature=vec:release audit | lex:release audit; expansion_signature=expand:broader-notes+hyde=release audit | expand:release audit]",
                summary["newest_local_pair_summary"],
            )
            self.assertIn(
                "after_reset_qmd=matches_qmd_default_only",
                summary["newest_local_pair_summary"],
            )
            self.assertIn(
                "selected_bundle_count=553; continuity=carried_forward_with_accepted_bundle_count_drift; freeze_gate=ready_to_freeze; freeze_vs_runtime=freeze_narrower_target_runtime_blocked; carried=default_order, after_reset_order; runtime_only=replay_order, query_two, later_query_drift; bundle_count_contract=pending_explicit_review=default_order, replay_order, after_reset_order, query_two, later_query_drift",
                summary["authoritative_family_summary"],
            )
            self.assertEqual(
                summary["authoritative_family_bundle_count_contract_review_status"],
                summary["evidence_claims"]["authoritative_family"]["bundle_count_contract_review_status"],
            )
            self.assertEqual(
                summary["authoritative_family_pending_explicit_review_bucket_keys"],
                summary["evidence_claims"]["authoritative_family"]["pending_explicit_review_bucket_keys"],
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_status"],
                summary["evidence_claims"]["authoritative_family"]["newest_emitted_split_bundle_status"],
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_summary"],
                summary["evidence_claims"]["authoritative_family"]["newest_emitted_split_bundle_summary"],
            )
            self.assertEqual(
                summary[
                    "authoritative_family_newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label"
                ],
                "1777551016467431498-36416",
            )
            self.assertEqual(
                summary["authoritative_family_active_latest_local_red_anchor_bundle_label"],
                "1777551016467431498-36416",
            )
            self.assertEqual(
                summary[
                    "authoritative_family_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys"
                ],
                ["default_order", "replay_order"],
            )
            self.assertEqual(
                summary[
                    "authoritative_family_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_labels"
                ],
                ["default order", "replay order"],
            )
            self.assertEqual(
                summary[
                    "authoritative_family_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_review_lines"
                ],
                [
                    "default_order=default order (#1: zeta.md != epsilon.md)",
                    "replay_order=replay order (#2: epsilon.md != beta.md)",
                ],
            )
            self.assertEqual(
                summary[
                    "authoritative_family_active_latest_local_red_anchor_reopened_local_bucket_keys"
                ],
                ["default_order", "replay_order"],
            )
            self.assertEqual(
                summary[
                    "authoritative_family_active_latest_local_red_anchor_reopened_local_bucket_labels"
                ],
                ["default order", "replay order"],
            )
            self.assertEqual(
                summary[
                    "authoritative_family_active_latest_local_red_anchor_reopened_local_review_lines"
                ],
                [
                    "default_order=default order (#1: zeta.md != epsilon.md)",
                    "replay_order=replay order (#2: epsilon.md != beta.md)",
                ],
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_reopened_local_bucket_keys"],
                ["replay_order"],
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_reopened_local_bucket_labels"],
                ["replay order"],
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_reopened_local_review_lines"],
                ["replay_order=replay order (#2: epsilon.md != beta.md)"],
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_local_qmd_internal_bucket_keys"],
                ["after_reset_order"],
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_local_qmd_internal_bucket_labels"],
                ["after-reset order"],
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_local_qmd_internal_review_lines"],
                ["after_reset_order=qmd after-reset vs replay (#1: epsilon.md != beta.md)"],
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_local_qmd_default_order"],
                ["epsilon.md", "beta.md", "zeta.md"],
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_local_qmd_replay_order"],
                ["beta.md", "epsilon.md", "zeta.md"],
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_local_qmd_after_reset_order"],
                ["epsilon.md", "beta.md", "zeta.md"],
            )
            self.assertEqual(
                summary[
                    "authoritative_family_newest_emitted_split_bundle_default_order_first_divergence"
                ],
                "none",
            )
            self.assertEqual(
                summary[
                    "authoritative_family_newest_emitted_split_bundle_replay_order_first_divergence"
                ],
                "none",
            )
            self.assertEqual(
                summary[
                    "authoritative_family_newest_emitted_split_bundle_order_vs_replay_first_divergence"
                ],
                "#1: epsilon.md != beta.md",
            )
            self.assertEqual(
                summary[
                    "authoritative_family_newest_emitted_split_bundle_after_reset_order_first_divergence"
                ],
                "none",
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_local_smart_query_default_order"],
                ["epsilon.md", "beta.md", "zeta.md"],
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_local_smart_query_replay_order"],
                ["beta.md", "epsilon.md", "zeta.md"],
            )
            self.assertTrue(
                summary["authoritative_family_newest_emitted_split_bundle_local_default_exact_match"]
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_local_default_alignment_status"],
                "exact_match",
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_local_default_alignment_summary"],
                "smart-query default already exact-matches qmd default on this anchor",
            )
            self.assertTrue(
                summary["authoritative_family_newest_emitted_split_bundle_local_replay_exact_match"]
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_local_replay_alignment_status"],
                "exact_match",
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_local_replay_alignment_summary"],
                "smart-query replay already exact-matches qmd replay on this anchor",
            )
            self.assertFalse(
                summary["authoritative_family_newest_emitted_split_bundle_local_replay_lex_only_exact_match"]
            )
            self.assertFalse(
                summary["authoritative_family_newest_emitted_split_bundle_local_replay_vec_only_exact_match"]
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_local_replay_lex_only_divergence"],
                "",
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_local_replay_vec_only_divergence"],
                "",
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_local_shape_summary"],
                "default matches smart-query; replay matches smart-query replay; after-reset matches smart-query default",
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_qmd_default_replay_relation_status"],
                "diverged",
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_qmd_default_replay_relation_summary"],
                "qmd replay diverges from qmd default (#1: epsilon.md != beta.md)",
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_after_reset_row_relation"],
                "matches_smart_query_default_only",
            )
            self.assertEqual(
                summary[
                    "authoritative_family_newest_emitted_split_bundle_after_reset_row_relation_summary"
                ],
                "after-reset matches smart-query default only",
            )
            self.assertEqual(
                summary[
                    "authoritative_family_newest_emitted_split_bundle_after_reset_matching_smart_query_rows"
                ],
                ["smart_query_default"],
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_after_reset_qmd_row_relation"],
                "matches_qmd_default_only",
            )
            self.assertEqual(
                summary[
                    "authoritative_family_newest_emitted_split_bundle_after_reset_qmd_row_relation_summary"
                ],
                "qmd after-reset matches qmd default only",
            )
            self.assertEqual(
                summary[
                    "authoritative_family_newest_emitted_split_bundle_after_reset_matching_qmd_rows"
                ],
                ["qmd_default"],
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_query_document_source"],
                "qmd-output-revealed-typed-query",
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_query_document_signature"],
                ["vec:release audit", "lex:release audit"],
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_expansion_signature"],
                [
                    "expand:broader-notes+hyde=release audit",
                    "expand:release audit",
                ],
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_query_shape_summary"],
                "source=qmd-output-revealed-typed-query; query_signature=vec:release audit | lex:release audit; expansion_signature=expand:broader-notes+hyde=release audit | expand:release audit",
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_authority_note"],
                "do not treat a greener newest emitted sibling as a runtime-retarget signal when the active latest local red anchor still lives on an older comparable bundle",
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_transition_status"],
                summary["evidence_claims"]["authoritative_family"]["newest_emitted_split_bundle_transition_status"],
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_transition_summary"],
                summary["evidence_claims"]["authoritative_family"]["newest_emitted_split_bundle_transition_summary"],
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_transition_previous_bundle_label"],
                "1777551016467431498-36415",
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_transition_current_bundle_label"],
                "1777551016467431498-36417",
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_status"],
                "active_red_anchor_changed",
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_summary"],
                "active latest local red anchor moved 1777551016467431498-36415 -> 1777551016467431498-36416",
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_transition_previous_reopened_local_bucket_keys"],
                ["default_order", "replay_order"],
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_transition_previous_reopened_local_review_lines"],
                [
                    "default_order=default order (#1: zeta.md != epsilon.md)",
                    "replay_order=replay order (#2: epsilon.md != beta.md)",
                ],
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_transition_previous_local_qmd_internal_review_lines"],
                [
                    "default_order=qmd default vs replay (#1: zeta.md != beta.md)",
                    "replay_order=qmd replay vs default (#2: epsilon.md != beta.md)",
                ],
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_transition_current_reopened_local_review_lines"],
                ["replay_order=replay order (#2: epsilon.md != beta.md)"],
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_labels"],
                ["after-reset order"],
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_transition_current_local_qmd_internal_review_lines"],
                ["after_reset_order=qmd after-reset vs replay (#1: epsilon.md != beta.md)"],
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_bucket_labels"],
                ["default order", "replay order"],
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_review_lines"],
                [
                    "default_order=default order (#1: zeta.md != epsilon.md)",
                    "replay_order=replay order (#2: epsilon.md != beta.md)",
                ],
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_review_lines"],
                [
                    "default_order=default order (#1: zeta.md != epsilon.md)",
                    "replay_order=replay order (#2: epsilon.md != beta.md)",
                ],
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_split_bundle_transition_local_qmd_internal_bucket_role_transition_summary"],
                "newly qmd-internal-only seams: after-reset order",
            )
            self.assertIn(
                "selected_bundle_count=553; continuity=carried_forward_exactly; freeze_gate=ready_to_freeze; freeze_vs_runtime=freeze_narrower_target_runtime_blocked; carried=none; runtime_only=default_order, replay_order, after_reset_order, query_two, later_query_drift",
                summary["matching_current_code_reread_summary"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_status"],
                summary["evidence_claims"]["matching_current_code_reread"]["newest_emitted_split_bundle_status"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_summary"],
                summary["evidence_claims"]["matching_current_code_reread"]["newest_emitted_split_bundle_summary"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_query_document_source"],
                "qmd-output-revealed-typed-query",
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_query_document_signature"],
                ["vec:release audit", "lex:release audit"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_expansion_signature"],
                [
                    "expand:broader-notes+hyde=release audit",
                    "expand:release audit",
                ],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_query_shape_summary"],
                "source=qmd-output-revealed-typed-query; query_signature=vec:release audit | lex:release audit; expansion_signature=expand:broader-notes+hyde=release audit | expand:release audit",
            )
            self.assertEqual(
                summary[
                    "matching_current_code_reread_newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label"
                ],
                "1777551016467431498-36416",
            )
            self.assertEqual(
                summary[
                    "matching_current_code_reread_active_latest_local_red_anchor_bundle_label"
                ],
                "1777551016467431498-36416",
            )
            self.assertEqual(
                summary[
                    "matching_current_code_reread_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys"
                ],
                ["default_order", "replay_order"],
            )
            self.assertEqual(
                summary[
                    "matching_current_code_reread_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_labels"
                ],
                ["default order", "replay order"],
            )
            self.assertEqual(
                summary[
                    "matching_current_code_reread_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_review_lines"
                ],
                [
                    "default_order=default order (#1: zeta.md != epsilon.md)",
                    "replay_order=replay order (#2: epsilon.md != beta.md)",
                ],
            )
            self.assertEqual(
                summary[
                    "matching_current_code_reread_active_latest_local_red_anchor_reopened_local_bucket_keys"
                ],
                ["default_order", "replay_order"],
            )
            self.assertEqual(
                summary[
                    "matching_current_code_reread_active_latest_local_red_anchor_reopened_local_bucket_labels"
                ],
                ["default order", "replay order"],
            )
            self.assertEqual(
                summary[
                    "matching_current_code_reread_active_latest_local_red_anchor_reopened_local_review_lines"
                ],
                [
                    "default_order=default order (#1: zeta.md != epsilon.md)",
                    "replay_order=replay order (#2: epsilon.md != beta.md)",
                ],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_reopened_local_bucket_keys"],
                ["replay_order"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_reopened_local_bucket_labels"],
                ["replay order"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_reopened_local_review_lines"],
                ["replay_order=replay order (#2: epsilon.md != beta.md)"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_local_qmd_internal_bucket_keys"],
                ["after_reset_order"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_local_qmd_internal_bucket_labels"],
                ["after-reset order"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_local_qmd_internal_review_lines"],
                ["after_reset_order=qmd after-reset vs replay (#1: epsilon.md != beta.md)"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_local_qmd_order_summary"],
                "default=epsilon.md, beta.md, zeta.md; replay=beta.md, epsilon.md, zeta.md; after-reset=epsilon.md, beta.md, zeta.md",
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_local_qmd_default_order"],
                ["epsilon.md", "beta.md", "zeta.md"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_local_qmd_replay_order"],
                ["beta.md", "epsilon.md", "zeta.md"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_local_qmd_after_reset_order"],
                ["epsilon.md", "beta.md", "zeta.md"],
            )
            self.assertEqual(
                summary[
                    "matching_current_code_reread_newest_emitted_split_bundle_default_order_first_divergence"
                ],
                "none",
            )
            self.assertEqual(
                summary[
                    "matching_current_code_reread_newest_emitted_split_bundle_replay_order_first_divergence"
                ],
                "none",
            )
            self.assertEqual(
                summary[
                    "matching_current_code_reread_newest_emitted_split_bundle_order_vs_replay_first_divergence"
                ],
                "#1: epsilon.md != beta.md",
            )
            self.assertEqual(
                summary[
                    "matching_current_code_reread_newest_emitted_split_bundle_after_reset_order_first_divergence"
                ],
                "none",
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_local_smart_query_default_order"],
                ["epsilon.md", "beta.md", "zeta.md"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_local_smart_query_replay_order"],
                ["beta.md", "epsilon.md", "zeta.md"],
            )
            self.assertTrue(
                summary["matching_current_code_reread_newest_emitted_split_bundle_local_default_exact_match"]
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_local_default_alignment_status"],
                "exact_match",
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_local_default_alignment_summary"],
                "smart-query default already exact-matches qmd default on this anchor",
            )
            self.assertTrue(
                summary["matching_current_code_reread_newest_emitted_split_bundle_local_replay_exact_match"]
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_local_replay_alignment_status"],
                "exact_match",
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_local_replay_alignment_summary"],
                "smart-query replay already exact-matches qmd replay on this anchor",
            )
            self.assertFalse(
                summary["matching_current_code_reread_newest_emitted_split_bundle_local_replay_lex_only_exact_match"]
            )
            self.assertFalse(
                summary["matching_current_code_reread_newest_emitted_split_bundle_local_replay_vec_only_exact_match"]
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_local_replay_lex_only_divergence"],
                "",
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_local_replay_vec_only_divergence"],
                "",
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_local_qmd_internal_shape_summary"],
                "qmd replay diverges from qmd default; qmd after-reset matches qmd default",
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_transition_previous_reopened_local_review_lines"],
                [
                    "default_order=default order (#1: zeta.md != epsilon.md)",
                    "replay_order=replay order (#2: epsilon.md != beta.md)",
                ],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_transition_previous_local_qmd_internal_review_lines"],
                [
                    "default_order=qmd default vs replay (#1: zeta.md != beta.md)",
                    "replay_order=qmd replay vs default (#2: epsilon.md != beta.md)",
                ],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_transition_current_reopened_local_review_lines"],
                ["replay_order=replay order (#2: epsilon.md != beta.md)"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_transition_current_local_qmd_internal_review_lines"],
                ["after_reset_order=qmd after-reset vs replay (#1: epsilon.md != beta.md)"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_review_lines"],
                [
                    "default_order=default order (#1: zeta.md != epsilon.md)",
                    "replay_order=replay order (#2: epsilon.md != beta.md)",
                ],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_review_lines"],
                [
                    "default_order=default order (#1: zeta.md != epsilon.md)",
                    "replay_order=replay order (#2: epsilon.md != beta.md)",
                ],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_qmd_default_replay_relation_status"],
                "diverged",
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_qmd_default_replay_relation_summary"],
                "qmd replay diverges from qmd default (#1: epsilon.md != beta.md)",
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_after_reset_row_relation"],
                "matches_smart_query_default_only",
            )
            self.assertEqual(
                summary[
                    "matching_current_code_reread_newest_emitted_split_bundle_after_reset_row_relation_summary"
                ],
                "after-reset matches smart-query default only",
            )
            self.assertEqual(
                summary[
                    "matching_current_code_reread_newest_emitted_split_bundle_after_reset_matching_smart_query_rows"
                ],
                ["smart_query_default"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_after_reset_qmd_row_relation"],
                "matches_qmd_default_only",
            )
            self.assertEqual(
                summary[
                    "matching_current_code_reread_newest_emitted_split_bundle_after_reset_qmd_row_relation_summary"
                ],
                "qmd after-reset matches qmd default only",
            )
            self.assertEqual(
                summary[
                    "matching_current_code_reread_newest_emitted_split_bundle_after_reset_matching_qmd_rows"
                ],
                ["qmd_default"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_authority_note"],
                "do not treat a greener newest emitted sibling as a runtime-retarget signal when the active latest local red anchor still lives on an older comparable bundle",
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_transition_status"],
                summary["evidence_claims"]["matching_current_code_reread"]["newest_emitted_split_bundle_transition_status"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_transition_summary"],
                summary["evidence_claims"]["matching_current_code_reread"]["newest_emitted_split_bundle_transition_summary"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_transition_previous_relation_status"],
                "locally_red_newest_bundle_is_active_red_anchor",
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_transition_current_relation_status"],
                "locally_green_newest_bundle_keeps_older_red_anchor_active",
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_bundle_label"],
                "1777551016467431498-36416",
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_keys"],
                ["default_order", "replay_order"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_transition_current_reopened_local_bucket_labels"],
                ["replay order"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_bucket_keys"],
                ["default_order", "replay_order"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_split_bundle_transition_latest_local_anchor_bucket_role_transition_summary"],
                "local reopened seams no longer present: default order",
            )
            self.assertEqual(
                summary["current_code_honesty_delta_status"],
                summary["evidence_claims"]["current_code_honesty_delta"]["status"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_current_code_honesty_delta_status"],
                summary["current_code_honesty_delta_status"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_current_code_honesty_delta_summary"],
                summary["current_code_honesty_delta_summary"],
            )
            self.assertEqual(
                summary["shared_runtime_only_blocking_bucket_keys"],
                summary["evidence_claims"]["current_code_honesty_delta"]["shared_runtime_only_blocking_bucket_keys"],
            )
            self.assertEqual(
                summary["matching_current_code_reread_shared_runtime_only_blocking_bucket_keys"],
                summary["shared_runtime_only_blocking_bucket_keys"],
            )
            self.assertEqual(
                summary["authoritative_runtime_only_blocking_bucket_keys"],
                summary["evidence_claims"]["current_code_honesty_delta"]["authoritative_runtime_only_blocking_bucket_keys"],
            )
            self.assertEqual(
                summary["authoritative_only_runtime_only_blocking_bucket_keys"],
                summary["evidence_claims"]["current_code_honesty_delta"]["authoritative_only_runtime_only_blocking_bucket_keys"],
            )
            self.assertEqual(
                summary["authoritative_carried_but_current_code_runtime_only_bucket_keys"],
                summary["evidence_claims"]["current_code_honesty_delta"]["authoritative_carried_but_current_code_runtime_only_bucket_keys"],
            )
            self.assertIn(
                "shared=replay_order, query_two, later_query_drift; current_code_only=default_order, after_reset_order",
                summary["current_code_honesty_delta_summary"],
            )
            self.assertEqual(
                summary["authoritative_family_active_latest_local_red_anchor_relation_status"],
                "older_than_newest_local_bundle",
            )
            self.assertEqual(
                summary["authoritative_family_active_latest_local_red_anchor_relation_summary"],
                f"active latest local red anchor remains on older bundle 1777551016467431498-36416 while newest local bundle is {bundle_label}",
            )
            self.assertEqual(
                summary["authoritative_family_active_latest_local_red_anchor_summary"],
                "bundle 1777551016467431498-36416: relation=older_than_newest_local_bundle; reopened_local=default_order, replay_order; transition=active latest local red anchor moved 1777551016467431498-36415 -> 1777551016467431498-36416",
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_vs_active_red_anchor_status"],
                "locally_green_newest_bundle_keeps_older_red_anchor_active",
            )
            self.assertEqual(
                summary["authoritative_family_newest_emitted_vs_active_red_anchor_summary"],
                "bundle 1777551016467431498-36417: relation=locally_green_newest_bundle_keeps_older_red_anchor_active; reopened_local=replay_order; qmd_internal=after_reset_order; qmd_default_replay=diverged; default_alignment=exact_match; replay_alignment=exact_match; after_reset_smart_query=matches_smart_query_default_only; after_reset_qmd=matches_qmd_default_only; query_source=qmd-output-revealed-typed-query; query_shape=[source=qmd-output-revealed-typed-query; query_signature=vec:release audit | lex:release audit; expansion_signature=expand:broader-notes+hyde=release audit | expand:release audit]; active_red_anchor=1777551016467431498-36416",
            )
            self.assertEqual(
                summary["matching_current_code_reread_active_latest_local_red_anchor_relation_status"],
                "older_than_newest_local_bundle",
            )
            self.assertEqual(
                summary["matching_current_code_reread_active_latest_local_red_anchor_relation_summary"],
                f"active latest local red anchor remains on older bundle 1777551016467431498-36416 while newest local bundle is {bundle_label}",
            )
            self.assertEqual(
                summary["matching_current_code_reread_active_latest_local_red_anchor_summary"],
                "bundle 1777551016467431498-36416: relation=older_than_newest_local_bundle; reopened_local=default_order, replay_order; transition=active latest local red anchor moved 1777551016467431498-36415 -> 1777551016467431498-36416",
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_vs_active_red_anchor_status"],
                "locally_green_newest_bundle_keeps_older_red_anchor_active",
            )
            self.assertEqual(
                summary["matching_current_code_reread_newest_emitted_vs_active_red_anchor_summary"],
                "bundle 1777551016467431498-36417: relation=locally_green_newest_bundle_keeps_older_red_anchor_active; reopened_local=replay_order; qmd_internal=after_reset_order; qmd_default_replay=diverged; default_alignment=exact_match; replay_alignment=exact_match; after_reset_smart_query=matches_smart_query_default_only; after_reset_qmd=matches_qmd_default_only; query_source=qmd-output-revealed-typed-query; query_shape=[source=qmd-output-revealed-typed-query; query_signature=vec:release audit | lex:release audit; expansion_signature=expand:broader-notes+hyde=release audit | expand:release audit]; active_red_anchor=1777551016467431498-36416",
            )
            self.assertEqual(
                summary["latest_local_anchor_freeze_vs_runtime_relation_summary"],
                "latest_local_open=none; latest_local_default_alignment=exact_match; latest_local_replay_alignment=exact_match; latest_local_qmd_default_replay=diverged; latest_local_qmd_internal=replay_order; latest_local_after_reset_smart_query=matches_smart_query_default_only; latest_local_after_reset_qmd=matches_qmd_default_only; latest_local_query_shape=[source=qmd-output-revealed-typed-query; query_signature=vec:release audit | lex:release audit; expansion_signature=expand:broader-notes+hyde=release audit | expand:release audit]; family_runtime_only=replay_order, query_two, later_query_drift; family_status=freeze_narrower_target_runtime_blocked; newest_emitted_vs_active_red_anchor=bundle 1777551016467431498-36417: relation=locally_green_newest_bundle_keeps_older_red_anchor_active; reopened_local=replay_order; qmd_internal=after_reset_order; qmd_default_replay=diverged; default_alignment=exact_match; replay_alignment=exact_match; after_reset_smart_query=matches_smart_query_default_only; after_reset_qmd=matches_qmd_default_only; query_source=qmd-output-revealed-typed-query; query_shape=[source=qmd-output-revealed-typed-query; query_signature=vec:release audit | lex:release audit; expansion_signature=expand:broader-notes+hyde=release audit | expand:release audit]; active_red_anchor=1777551016467431498-36416; active_latest_local_red_anchor=bundle 1777551016467431498-36416: relation=older_than_newest_local_bundle; reopened_local=default_order, replay_order; transition=active latest local red anchor moved 1777551016467431498-36415 -> 1777551016467431498-36416",
            )

            pair_json, family_json, reread_json = MODULE.build_report_paths(output_prefix)
            for report_path in MODULE.build_report_paths(output_prefix):
                report = json.loads(report_path.read_text(encoding="utf-8"))
                self.assertEqual(
                    report["live_guard_evidence_claims"]["newest_local_pair"]["status"],
                    "green_on_default_and_replay_after_reset_closed",
                )
                self.assertEqual(
                    report["live_guard_evidence_claims"]["newest_local_pair"]["after_reset_row_relation"],
                    "matches_smart_query_default_only",
                )
                self.assertEqual(
                    report["live_guard_evidence_claims"]["newest_local_pair"]["after_reset_row_relation_summary"],
                    "after-reset matches smart-query default only",
                )
                self.assertEqual(
                    report["live_guard_evidence_claims"]["newest_local_pair"]["after_reset_qmd_row_relation"],
                    "matches_qmd_default_only",
                )
                self.assertEqual(
                    report["live_guard_evidence_claims"]["newest_local_pair"]["after_reset_qmd_row_relation_summary"],
                    "qmd after-reset matches qmd default only",
                )
                self.assertTrue(
                    report["live_guard_evidence_claims"]["newest_local_pair"]["local_default_exact_match"]
                )
                self.assertTrue(
                    report["live_guard_evidence_claims"]["newest_local_pair"]["local_replay_exact_match"]
                )
                self.assertEqual(
                    report["newest_local_pair_local_default_alignment_status"],
                    summary["newest_local_pair_local_default_alignment_status"],
                )
                self.assertEqual(
                    report["newest_local_pair_local_default_alignment_summary"],
                    summary["newest_local_pair_local_default_alignment_summary"],
                )
                self.assertEqual(
                    report["newest_local_pair_local_replay_alignment_status"],
                    summary["newest_local_pair_local_replay_alignment_status"],
                )
                self.assertEqual(
                    report["newest_local_pair_local_replay_alignment_summary"],
                    summary["newest_local_pair_local_replay_alignment_summary"],
                )
                self.assertEqual(
                    report["newest_local_pair_query_document_source"],
                    summary["newest_local_pair_query_document_source"],
                )
                self.assertEqual(
                    report["newest_local_pair_query_document_signature"],
                    summary["newest_local_pair_query_document_signature"],
                )
                self.assertEqual(
                    report["newest_local_pair_expansion_signature"],
                    summary["newest_local_pair_expansion_signature"],
                )
                self.assertEqual(
                    report["newest_local_pair_query_shape_summary"],
                    summary["newest_local_pair_query_shape_summary"],
                )
                if report_path == pair_json:
                    self.assertEqual(
                        report["local_open_review_lines"],
                        summary["newest_local_pair_local_open_review_lines"],
                    )
                    self.assertEqual(
                        report["query_document_source"],
                        summary["newest_local_pair_query_document_source"],
                    )
                    self.assertEqual(
                        report["query_document_signature"],
                        summary["newest_local_pair_query_document_signature"],
                    )
                    self.assertEqual(
                        report["expansion_signature"],
                        summary["newest_local_pair_expansion_signature"],
                    )
                    self.assertEqual(
                        report["query_shape_summary"],
                        summary["newest_local_pair_query_shape_summary"],
                    )
                    self.assertEqual(
                        report["local_default_alignment_status"],
                        summary["newest_local_pair_local_default_alignment_status"],
                    )
                    self.assertEqual(
                        report["local_default_alignment_summary"],
                        summary["newest_local_pair_local_default_alignment_summary"],
                    )
                    self.assertEqual(
                        report["local_qmd_internal_review_lines"],
                        summary["newest_local_pair_local_qmd_internal_review_lines"],
                    )
                    self.assertEqual(
                        report["local_qmd_order_summary"],
                        summary["newest_local_pair_local_qmd_order_summary"],
                    )
                    self.assertEqual(
                        report["local_smart_query_order_summary"],
                        summary["newest_local_pair_local_smart_query_order_summary"],
                    )
                    self.assertEqual(
                        report["local_default_first_divergence"],
                        summary["default_order_first_divergence"],
                    )
                    self.assertEqual(
                        report["local_replay_first_divergence"],
                        summary["replay_order_first_divergence"],
                    )
                    self.assertEqual(
                        report["qmd_default_replay_first_divergence"],
                        summary["order_vs_replay_first_divergence"],
                    )
                    self.assertEqual(
                        report["local_after_reset_first_divergence"],
                        summary["after_reset_order_first_divergence"],
                    )
                    self.assertEqual(
                        report["local_qmd_default_order"],
                        summary["newest_local_pair_local_qmd_default_order"],
                    )
                    self.assertEqual(
                        report["local_qmd_replay_order"],
                        summary["newest_local_pair_local_qmd_replay_order"],
                    )
                    self.assertEqual(
                        report["local_qmd_after_reset_order"],
                        summary["newest_local_pair_local_qmd_after_reset_order"],
                    )
                    self.assertEqual(
                        report["local_smart_query_default_order"],
                        summary["newest_local_pair_local_smart_query_default_order"],
                    )
                    self.assertEqual(
                        report["local_smart_query_replay_order"],
                        summary["newest_local_pair_local_smart_query_replay_order"],
                    )
                    self.assertEqual(
                        report["local_smart_query_replay_lex_only_order"],
                        summary["newest_local_pair_local_smart_query_replay_lex_only_order"],
                    )
                    self.assertEqual(
                        report["local_smart_query_replay_vec_only_order"],
                        summary["newest_local_pair_local_smart_query_replay_vec_only_order"],
                    )
                    self.assertEqual(
                        report["qmd_default_replay_relation_status"],
                        summary["newest_local_pair_qmd_default_replay_relation_status"],
                    )
                    self.assertEqual(
                        report["qmd_default_replay_relation_summary"],
                        summary["newest_local_pair_qmd_default_replay_relation_summary"],
                    )
                else:
                    report_summary_prefix = (
                        "authoritative_family"
                        if report_path == family_json
                        else "matching_current_code_reread"
                    )
                    self.assertEqual(
                        report["newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label"
                        ],
                    )
                    self.assertEqual(
                        report["active_latest_local_red_anchor_bundle_label"],
                        summary[f"{report_summary_prefix}_active_latest_local_red_anchor_bundle_label"],
                    )
                    self.assertEqual(
                        report["newest_emitted_vs_active_red_anchor_status"],
                        summary[f"{report_summary_prefix}_newest_emitted_vs_active_red_anchor_status"],
                    )
                    self.assertEqual(
                        report["newest_emitted_vs_active_red_anchor_summary"],
                        summary[f"{report_summary_prefix}_newest_emitted_vs_active_red_anchor_summary"],
                    )
                    self.assertEqual(
                        report[
                            "newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys"
                        ],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys"
                        ],
                    )
                    self.assertEqual(
                        report[
                            "active_latest_local_red_anchor_reopened_local_review_lines"
                        ],
                        summary[
                            f"{report_summary_prefix}_active_latest_local_red_anchor_reopened_local_review_lines"
                        ],
                    )
                    self.assertEqual(
                        report["previous_active_latest_local_red_anchor_bundle_label"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_bundle_label"
                        ],
                    )
                    self.assertEqual(
                        report["current_active_latest_local_red_anchor_bundle_label"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_bundle_label"
                        ],
                    )
                    self.assertEqual(
                        report[
                            "previous_active_latest_local_red_anchor_reopened_local_bucket_keys"
                        ],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_bucket_keys"
                        ],
                    )
                    self.assertEqual(
                        report[
                            "previous_active_latest_local_red_anchor_reopened_local_bucket_labels"
                        ],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_bucket_labels"
                        ],
                    )
                    self.assertEqual(
                        report[
                            "previous_active_latest_local_red_anchor_reopened_local_review_lines"
                        ],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_review_lines"
                        ],
                    )
                    self.assertEqual(
                        report[
                            "current_active_latest_local_red_anchor_reopened_local_bucket_keys"
                        ],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_bucket_keys"
                        ],
                    )
                    self.assertEqual(
                        report[
                            "current_active_latest_local_red_anchor_reopened_local_bucket_labels"
                        ],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_bucket_labels"
                        ],
                    )
                    self.assertEqual(
                        report[
                            "current_active_latest_local_red_anchor_reopened_local_review_lines"
                        ],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_review_lines"
                        ],
                    )
                    self.assertEqual(
                        report["active_latest_local_red_anchor_transition_status"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_status"
                        ],
                    )
                    self.assertEqual(
                        report["active_latest_local_red_anchor_transition_summary"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_summary"
                        ],
                    )
                    self.assertEqual(
                        report[
                            "newest_emitted_split_bundle_transition_latest_local_anchor_bucket_role_transition_summary"
                        ],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_transition_latest_local_anchor_bucket_role_transition_summary"
                        ],
                    )
                    self.assertEqual(
                        report["latest_local_anchor_bucket_role_transition_previous_bucket_keys"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_transition_previous_reopened_local_bucket_keys"
                        ],
                    )
                    self.assertEqual(
                        report["latest_local_anchor_bucket_role_transition_previous_bucket_labels"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_transition_previous_reopened_local_bucket_labels"
                        ],
                    )
                    self.assertEqual(
                        report["latest_local_anchor_bucket_role_transition_previous_review_lines"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_transition_previous_reopened_local_review_lines"
                        ],
                    )
                    self.assertEqual(
                        report["latest_local_anchor_bucket_role_transition_current_bucket_keys"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_transition_current_reopened_local_bucket_keys"
                        ],
                    )
                    self.assertEqual(
                        report["latest_local_anchor_bucket_role_transition_current_bucket_labels"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_transition_current_reopened_local_bucket_labels"
                        ],
                    )
                    self.assertEqual(
                        report["latest_local_anchor_bucket_role_transition_current_review_lines"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_transition_current_reopened_local_review_lines"
                        ],
                    )
                    self.assertEqual(
                        report["latest_local_anchor_bucket_role_transition_summary"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_transition_latest_local_anchor_bucket_role_transition_summary"
                        ],
                    )
                    self.assertEqual(
                        report[
                            "newest_emitted_split_bundle_transition_local_qmd_internal_bucket_role_transition_summary"
                        ],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_transition_local_qmd_internal_bucket_role_transition_summary"
                        ],
                    )
                    self.assertEqual(
                        report["local_qmd_internal_bucket_role_transition_previous_bucket_keys"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_keys"
                        ],
                    )
                    self.assertEqual(
                        report["local_qmd_internal_bucket_role_transition_previous_bucket_labels"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_labels"
                        ],
                    )
                    self.assertEqual(
                        report["local_qmd_internal_bucket_role_transition_previous_review_lines"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_transition_previous_local_qmd_internal_review_lines"
                        ],
                    )
                    self.assertEqual(
                        report["local_qmd_internal_bucket_role_transition_current_bucket_keys"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_keys"
                        ],
                    )
                    self.assertEqual(
                        report["local_qmd_internal_bucket_role_transition_current_bucket_labels"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_labels"
                        ],
                    )
                    self.assertEqual(
                        report["local_qmd_internal_bucket_role_transition_current_review_lines"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_transition_current_local_qmd_internal_review_lines"
                        ],
                    )
                    self.assertEqual(
                        report["local_qmd_internal_bucket_role_transition_summary"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_transition_local_qmd_internal_bucket_role_transition_summary"
                        ],
                    )
                    self.assertEqual(
                        report["newest_emitted_split_bundle_local_qmd_internal_review_lines"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_local_qmd_internal_review_lines"
                        ],
                    )
                    self.assertEqual(
                        report["newest_emitted_split_bundle_local_replay_lex_only_divergence"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_local_replay_lex_only_divergence"
                        ],
                    )
                    self.assertEqual(
                        report["newest_emitted_split_bundle_local_replay_vec_only_divergence"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_local_replay_vec_only_divergence"
                        ],
                    )
                    self.assertEqual(
                        report["newest_emitted_split_bundle_query_document_source"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_query_document_source"
                        ],
                    )
                    self.assertEqual(
                        report["newest_emitted_split_bundle_query_shape_summary"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_query_shape_summary"
                        ],
                    )
                    self.assertTrue(report["local_default_exact_match"])
                    self.assertEqual(
                        report["local_default_alignment_status"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_local_default_alignment_status"
                        ],
                    )
                    self.assertEqual(
                        report["local_default_alignment_summary"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_local_default_alignment_summary"
                        ],
                    )
                    self.assertTrue(report["local_replay_exact_match"])
                    self.assertEqual(
                        report["local_replay_alignment_status"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_local_replay_alignment_status"
                        ],
                    )
                    self.assertEqual(
                        report["local_replay_alignment_summary"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_local_replay_alignment_summary"
                        ],
                    )
                    self.assertEqual(
                        report["local_qmd_internal_bucket_keys"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_local_qmd_internal_bucket_keys"
                        ],
                    )
                    self.assertEqual(
                        report["local_qmd_internal_bucket_labels"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_local_qmd_internal_bucket_labels"
                        ],
                    )
                    self.assertEqual(
                        report["local_qmd_internal_review_lines"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_local_qmd_internal_review_lines"
                        ],
                    )
                    self.assertEqual(
                        report["local_qmd_internal_shape_summary"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_local_qmd_internal_shape_summary"
                        ],
                    )
                    self.assertEqual(
                        report["local_qmd_order_summary"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_local_qmd_order_summary"
                        ],
                    )
                    self.assertEqual(
                        report["local_smart_query_order_summary"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_local_smart_query_order_summary"
                        ],
                    )
                    self.assertEqual(
                        report["local_qmd_default_order"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_local_qmd_default_order"
                        ],
                    )
                    self.assertEqual(
                        report["local_qmd_replay_order"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_local_qmd_replay_order"
                        ],
                    )
                    self.assertEqual(
                        report["local_qmd_after_reset_order"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_local_qmd_after_reset_order"
                        ],
                    )
                    self.assertEqual(
                        report["newest_emitted_split_bundle_default_order_first_divergence"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_default_order_first_divergence"
                        ],
                    )
                    self.assertEqual(
                        report["newest_emitted_split_bundle_replay_order_first_divergence"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_replay_order_first_divergence"
                        ],
                    )
                    self.assertEqual(
                        report["newest_emitted_split_bundle_order_vs_replay_first_divergence"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_order_vs_replay_first_divergence"
                        ],
                    )
                    self.assertEqual(
                        report["newest_emitted_split_bundle_after_reset_order_first_divergence"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_after_reset_order_first_divergence"
                        ],
                    )
                    self.assertEqual(
                        report["local_default_first_divergence"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_default_order_first_divergence"
                        ],
                    )
                    self.assertEqual(
                        report["local_replay_first_divergence"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_replay_order_first_divergence"
                        ],
                    )
                    self.assertEqual(
                        report["qmd_default_replay_first_divergence"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_order_vs_replay_first_divergence"
                        ],
                    )
                    self.assertEqual(
                        report["local_after_reset_first_divergence"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_after_reset_order_first_divergence"
                        ],
                    )
                    self.assertEqual(
                        report["local_smart_query_default_order"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_local_smart_query_default_order"
                        ],
                    )
                    self.assertEqual(
                        report["local_smart_query_replay_order"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_local_smart_query_replay_order"
                        ],
                    )
                    self.assertEqual(
                        report["local_smart_query_replay_lex_only_order"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_local_smart_query_replay_lex_only_order"
                        ],
                    )
                    self.assertEqual(
                        report["local_smart_query_replay_vec_only_order"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_local_smart_query_replay_vec_only_order"
                        ],
                    )
                    self.assertEqual(
                        report["after_reset_row_relation"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_after_reset_row_relation"
                        ],
                    )
                    self.assertEqual(
                        report["after_reset_row_relation_summary"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_after_reset_row_relation_summary"
                        ],
                    )
                    self.assertEqual(
                        report["after_reset_matching_smart_query_rows"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_after_reset_matching_smart_query_rows"
                        ],
                    )
                    self.assertEqual(
                        report["after_reset_qmd_row_relation"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_after_reset_qmd_row_relation"
                        ],
                    )
                    self.assertEqual(
                        report["after_reset_qmd_row_relation_summary"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_after_reset_qmd_row_relation_summary"
                        ],
                    )
                    self.assertEqual(
                        report["after_reset_matching_qmd_rows"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_after_reset_matching_qmd_rows"
                        ],
                    )
                    self.assertEqual(
                        report["query_document_source"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_query_document_source"
                        ],
                    )
                    self.assertEqual(
                        report["query_document_signature"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_query_document_signature"
                        ],
                    )
                    self.assertEqual(
                        report["expansion_signature"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_expansion_signature"
                        ],
                    )
                    self.assertEqual(
                        report["query_shape_summary"],
                        summary[
                            f"{report_summary_prefix}_newest_emitted_split_bundle_query_shape_summary"
                        ],
                    )
                self.assertEqual(
                    report["live_guard_evidence_claims"]["authoritative_family"]["freeze_gate_status"],
                    "ready_to_freeze",
                )
                self.assertEqual(
                    report["live_guard_evidence_claims"]["authoritative_family"]["runtime_only_blocking_bucket_keys"],
                    ["replay_order", "query_two", "later_query_drift"],
                )
                self.assertEqual(
                    report["live_guard_evidence_claims"]["authoritative_family"]["prior_family_report_reference_status"],
                    "comparable_family_refresh",
                )
                self.assertEqual(
                    report["authoritative_family_prior_family_report_reference_status"],
                    summary["authoritative_family_prior_family_report_reference_status"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_status"],
                    summary["authoritative_family_newest_emitted_split_bundle_status"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_summary"],
                    summary["authoritative_family_newest_emitted_split_bundle_summary"],
                )
                self.assertEqual(
                    report[
                        "authoritative_family_newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label"
                    ],
                    summary[
                        "authoritative_family_newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label"
                    ],
                )
                self.assertEqual(
                    report["authoritative_family_active_latest_local_red_anchor_bundle_label"],
                    summary["authoritative_family_active_latest_local_red_anchor_bundle_label"],
                )
                self.assertEqual(
                    report["authoritative_family_active_latest_local_red_anchor_relation_status"],
                    summary["authoritative_family_active_latest_local_red_anchor_relation_status"],
                )
                self.assertEqual(
                    report["authoritative_family_active_latest_local_red_anchor_relation_summary"],
                    summary["authoritative_family_active_latest_local_red_anchor_relation_summary"],
                )
                self.assertEqual(
                    report["authoritative_family_active_latest_local_red_anchor_summary"],
                    summary["authoritative_family_active_latest_local_red_anchor_summary"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_vs_active_red_anchor_status"],
                    summary["authoritative_family_newest_emitted_vs_active_red_anchor_status"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_vs_active_red_anchor_summary"],
                    summary["authoritative_family_newest_emitted_vs_active_red_anchor_summary"],
                )
                self.assertEqual(
                    report[
                        "authoritative_family_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys"
                    ],
                    summary[
                        "authoritative_family_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys"
                    ],
                )
                self.assertEqual(
                    report[
                        "authoritative_family_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_labels"
                    ],
                    summary[
                        "authoritative_family_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_labels"
                    ],
                )
                self.assertEqual(
                    report[
                        "authoritative_family_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_review_lines"
                    ],
                    summary[
                        "authoritative_family_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_review_lines"
                    ],
                )
                self.assertEqual(
                    report[
                        "authoritative_family_active_latest_local_red_anchor_reopened_local_bucket_keys"
                    ],
                    summary[
                        "authoritative_family_active_latest_local_red_anchor_reopened_local_bucket_keys"
                    ],
                )
                self.assertEqual(
                    report[
                        "authoritative_family_active_latest_local_red_anchor_reopened_local_bucket_labels"
                    ],
                    summary[
                        "authoritative_family_active_latest_local_red_anchor_reopened_local_bucket_labels"
                    ],
                )
                self.assertEqual(
                    report[
                        "authoritative_family_active_latest_local_red_anchor_reopened_local_review_lines"
                    ],
                    summary[
                        "authoritative_family_active_latest_local_red_anchor_reopened_local_review_lines"
                    ],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_reopened_local_bucket_keys"],
                    summary["authoritative_family_newest_emitted_split_bundle_reopened_local_bucket_keys"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_reopened_local_bucket_labels"],
                    summary["authoritative_family_newest_emitted_split_bundle_reopened_local_bucket_labels"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_reopened_local_review_lines"],
                    summary["authoritative_family_newest_emitted_split_bundle_reopened_local_review_lines"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_local_qmd_internal_bucket_labels"],
                    summary["authoritative_family_newest_emitted_split_bundle_local_qmd_internal_bucket_labels"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_local_qmd_internal_review_lines"],
                    summary["authoritative_family_newest_emitted_split_bundle_local_qmd_internal_review_lines"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_local_qmd_order_summary"],
                    summary["authoritative_family_newest_emitted_split_bundle_local_qmd_order_summary"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_local_qmd_default_order"],
                    summary["authoritative_family_newest_emitted_split_bundle_local_qmd_default_order"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_local_smart_query_replay_order"],
                    summary["authoritative_family_newest_emitted_split_bundle_local_smart_query_replay_order"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_local_default_alignment_status"],
                    summary["authoritative_family_newest_emitted_split_bundle_local_default_alignment_status"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_local_replay_alignment_status"],
                    summary["authoritative_family_newest_emitted_split_bundle_local_replay_alignment_status"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_qmd_default_replay_relation_status"],
                    summary["authoritative_family_newest_emitted_split_bundle_qmd_default_replay_relation_status"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_qmd_default_replay_relation_summary"],
                    summary["authoritative_family_newest_emitted_split_bundle_qmd_default_replay_relation_summary"],
                )
                self.assertEqual(
                    report["qmd_default_replay_relation_status"],
                    summary["authoritative_family_newest_emitted_split_bundle_qmd_default_replay_relation_status"],
                )
                self.assertEqual(
                    report["qmd_default_replay_relation_summary"],
                    summary["authoritative_family_newest_emitted_split_bundle_qmd_default_replay_relation_summary"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_after_reset_row_relation"],
                    summary["authoritative_family_newest_emitted_split_bundle_after_reset_row_relation"],
                )
                self.assertEqual(
                    report[
                        "authoritative_family_newest_emitted_split_bundle_after_reset_row_relation_summary"
                    ],
                    summary[
                        "authoritative_family_newest_emitted_split_bundle_after_reset_row_relation_summary"
                    ],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_after_reset_qmd_row_relation"],
                    summary["authoritative_family_newest_emitted_split_bundle_after_reset_qmd_row_relation"],
                )
                self.assertEqual(
                    report[
                        "authoritative_family_newest_emitted_split_bundle_after_reset_qmd_row_relation_summary"
                    ],
                    summary[
                        "authoritative_family_newest_emitted_split_bundle_after_reset_qmd_row_relation_summary"
                    ],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_local_replay_lex_only_divergence"],
                    summary["authoritative_family_newest_emitted_split_bundle_local_replay_lex_only_divergence"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_query_document_source"],
                    summary["authoritative_family_newest_emitted_split_bundle_query_document_source"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_query_document_signature"],
                    summary["authoritative_family_newest_emitted_split_bundle_query_document_signature"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_expansion_signature"],
                    summary["authoritative_family_newest_emitted_split_bundle_expansion_signature"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_query_shape_summary"],
                    summary["authoritative_family_newest_emitted_split_bundle_query_shape_summary"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_authority_note"],
                    summary["authoritative_family_newest_emitted_split_bundle_authority_note"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_transition_status"],
                    summary["authoritative_family_newest_emitted_split_bundle_transition_status"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_transition_current_bundle_label"],
                    summary["authoritative_family_newest_emitted_split_bundle_transition_current_bundle_label"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_summary"],
                    summary["authoritative_family_newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_summary"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_transition_previous_reopened_local_bucket_keys"],
                    summary["authoritative_family_newest_emitted_split_bundle_transition_previous_reopened_local_bucket_keys"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_transition_previous_reopened_local_review_lines"],
                    summary["authoritative_family_newest_emitted_split_bundle_transition_previous_reopened_local_review_lines"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_transition_previous_local_qmd_internal_review_lines"],
                    summary["authoritative_family_newest_emitted_split_bundle_transition_previous_local_qmd_internal_review_lines"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_transition_current_reopened_local_review_lines"],
                    summary["authoritative_family_newest_emitted_split_bundle_transition_current_reopened_local_review_lines"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_labels"],
                    summary["authoritative_family_newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_labels"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_transition_current_local_qmd_internal_review_lines"],
                    summary["authoritative_family_newest_emitted_split_bundle_transition_current_local_qmd_internal_review_lines"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_review_lines"],
                    summary["authoritative_family_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_review_lines"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_review_lines"],
                    summary["authoritative_family_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_review_lines"],
                )
                self.assertEqual(
                    report["authoritative_family_newest_emitted_split_bundle_transition_latest_local_anchor_bucket_role_transition_summary"],
                    summary["authoritative_family_newest_emitted_split_bundle_transition_latest_local_anchor_bucket_role_transition_summary"],
                )
                self.assertEqual(
                    report["authoritative_family_bundle_count_contract_review_status"],
                    summary["authoritative_family_bundle_count_contract_review_status"],
                )
                self.assertEqual(
                    report["authoritative_family_pending_explicit_review_bundle_count_drift_lines"],
                    summary["authoritative_family_pending_explicit_review_bundle_count_drift_lines"],
                )
                self.assertEqual(
                    report["live_guard_evidence_claims"]["matching_current_code_reread"]["status"],
                    "freeze_narrower_target_runtime_blocked",
                )
                self.assertEqual(
                    report["live_guard_evidence_claims"]["matching_current_code_reread"]["prior_family_report_reference_status"],
                    "frozen_subset_reread",
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_query_document_source"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_query_document_source"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_query_document_signature"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_query_document_signature"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_expansion_signature"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_expansion_signature"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_query_shape_summary"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_query_shape_summary"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_qmd_default_replay_relation_status"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_qmd_default_replay_relation_status"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_qmd_default_replay_relation_summary"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_qmd_default_replay_relation_summary"],
                )
                self.assertEqual(
                    report["qmd_default_replay_relation_status"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_qmd_default_replay_relation_status"],
                )
                self.assertEqual(
                    report["qmd_default_replay_relation_summary"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_qmd_default_replay_relation_summary"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_after_reset_row_relation"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_after_reset_row_relation"],
                )
                self.assertEqual(
                    report[
                        "matching_current_code_reread_newest_emitted_split_bundle_after_reset_row_relation_summary"
                    ],
                    summary[
                        "matching_current_code_reread_newest_emitted_split_bundle_after_reset_row_relation_summary"
                    ],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_after_reset_qmd_row_relation"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_after_reset_qmd_row_relation"],
                )
                self.assertEqual(
                    report[
                        "matching_current_code_reread_newest_emitted_split_bundle_after_reset_qmd_row_relation_summary"
                    ],
                    summary[
                        "matching_current_code_reread_newest_emitted_split_bundle_after_reset_qmd_row_relation_summary"
                    ],
                )
                self.assertEqual(
                    report["matching_current_code_reread_prior_family_report_reference_status"],
                    summary["matching_current_code_reread_prior_family_report_reference_status"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_status"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_status"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_summary"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_summary"],
                )
                self.assertEqual(
                    report[
                        "matching_current_code_reread_newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label"
                    ],
                    summary[
                        "matching_current_code_reread_newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label"
                    ],
                )
                self.assertEqual(
                    report[
                        "matching_current_code_reread_active_latest_local_red_anchor_bundle_label"
                    ],
                    summary[
                        "matching_current_code_reread_active_latest_local_red_anchor_bundle_label"
                    ],
                )
                self.assertEqual(
                    report["matching_current_code_reread_active_latest_local_red_anchor_relation_status"],
                    summary["matching_current_code_reread_active_latest_local_red_anchor_relation_status"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_active_latest_local_red_anchor_relation_summary"],
                    summary["matching_current_code_reread_active_latest_local_red_anchor_relation_summary"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_active_latest_local_red_anchor_summary"],
                    summary["matching_current_code_reread_active_latest_local_red_anchor_summary"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_vs_active_red_anchor_status"],
                    summary["matching_current_code_reread_newest_emitted_vs_active_red_anchor_status"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_vs_active_red_anchor_summary"],
                    summary["matching_current_code_reread_newest_emitted_vs_active_red_anchor_summary"],
                )
                self.assertEqual(
                    report[
                        "matching_current_code_reread_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys"
                    ],
                    summary[
                        "matching_current_code_reread_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys"
                    ],
                )
                self.assertEqual(
                    report[
                        "matching_current_code_reread_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_labels"
                    ],
                    summary[
                        "matching_current_code_reread_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_labels"
                    ],
                )
                self.assertEqual(
                    report[
                        "matching_current_code_reread_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_review_lines"
                    ],
                    summary[
                        "matching_current_code_reread_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_review_lines"
                    ],
                )
                self.assertEqual(
                    report[
                        "matching_current_code_reread_active_latest_local_red_anchor_reopened_local_bucket_keys"
                    ],
                    summary[
                        "matching_current_code_reread_active_latest_local_red_anchor_reopened_local_bucket_keys"
                    ],
                )
                self.assertEqual(
                    report[
                        "matching_current_code_reread_active_latest_local_red_anchor_reopened_local_bucket_labels"
                    ],
                    summary[
                        "matching_current_code_reread_active_latest_local_red_anchor_reopened_local_bucket_labels"
                    ],
                )
                self.assertEqual(
                    report[
                        "matching_current_code_reread_active_latest_local_red_anchor_reopened_local_review_lines"
                    ],
                    summary[
                        "matching_current_code_reread_active_latest_local_red_anchor_reopened_local_review_lines"
                    ],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_reopened_local_bucket_labels"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_reopened_local_bucket_labels"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_reopened_local_review_lines"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_reopened_local_review_lines"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_local_qmd_internal_bucket_labels"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_local_qmd_internal_bucket_labels"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_local_qmd_internal_review_lines"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_local_qmd_internal_review_lines"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_local_qmd_internal_shape_summary"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_local_qmd_internal_shape_summary"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_local_qmd_replay_order"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_local_qmd_replay_order"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_local_smart_query_default_order"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_local_smart_query_default_order"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_local_default_alignment_status"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_local_default_alignment_status"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_local_replay_alignment_summary"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_local_replay_alignment_summary"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_local_replay_vec_only_divergence"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_local_replay_vec_only_divergence"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_authority_note"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_authority_note"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_transition_status"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_transition_status"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_transition_previous_bundle_label"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_transition_previous_bundle_label"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_transition_current_relation_summary"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_transition_current_relation_summary"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_keys"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_keys"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_transition_previous_reopened_local_review_lines"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_transition_previous_reopened_local_review_lines"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_transition_previous_local_qmd_internal_review_lines"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_transition_previous_local_qmd_internal_review_lines"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_transition_current_reopened_local_bucket_labels"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_transition_current_reopened_local_bucket_labels"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_transition_current_reopened_local_review_lines"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_transition_current_reopened_local_review_lines"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_transition_current_local_qmd_internal_review_lines"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_transition_current_local_qmd_internal_review_lines"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_transition_local_qmd_internal_bucket_role_transition_summary"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_transition_local_qmd_internal_bucket_role_transition_summary"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_review_lines"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_review_lines"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_review_lines"],
                    summary["matching_current_code_reread_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_review_lines"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_bundle_count_contract_review_status"],
                    summary["matching_current_code_reread_bundle_count_contract_review_status"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_pending_explicit_review_bundle_count_drift_lines"],
                    summary["matching_current_code_reread_pending_explicit_review_bundle_count_drift_lines"],
                )
                self.assertEqual(
                    report["live_guard_evidence_claims"]["current_code_honesty_delta"]["status"],
                    "current_code_reread_broader_runtime_only_blockers",
                )
                self.assertEqual(
                    report["matching_current_code_reread_current_code_honesty_delta_status"],
                    summary["matching_current_code_reread_current_code_honesty_delta_status"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_current_code_honesty_delta_summary"],
                    summary["matching_current_code_reread_current_code_honesty_delta_summary"],
                )
                self.assertEqual(
                    report["shared_runtime_only_blocking_bucket_keys"],
                    summary["shared_runtime_only_blocking_bucket_keys"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_shared_runtime_only_blocking_bucket_keys"],
                    summary["matching_current_code_reread_shared_runtime_only_blocking_bucket_keys"],
                )
                self.assertEqual(
                    report["live_guard_evidence_claims"]["current_code_honesty_delta"]["current_code_only_runtime_only_blocking_bucket_keys"],
                    ["default_order", "after_reset_order"],
                )
                self.assertEqual(
                    report["authoritative_runtime_only_blocking_bucket_keys"],
                    summary["authoritative_runtime_only_blocking_bucket_keys"],
                )
                self.assertEqual(
                    report["authoritative_only_runtime_only_blocking_bucket_keys"],
                    summary["authoritative_only_runtime_only_blocking_bucket_keys"],
                )
                self.assertEqual(
                    report["authoritative_carried_but_current_code_runtime_only_bucket_keys"],
                    summary["authoritative_carried_but_current_code_runtime_only_bucket_keys"],
                )
                self.assertEqual(report["selected_bundle_label"], summary["bundle_label"])
                self.assertEqual(report["selected_bundle_dir"], summary["bundle_path"])
                self.assertEqual(report["pair_report_json"], summary["pair_json"])
                self.assertEqual(report["family_report_json"], summary["family_json"])
                self.assertEqual(
                    report["current_code_reread_report_json"],
                    summary["current_code_reread_json"],
                )
                self.assertEqual(
                    report["default_order_first_divergence"],
                    "none",
                )
                self.assertEqual(
                    report["replay_order_first_divergence"],
                    "none",
                )
                self.assertEqual(
                    report["order_vs_replay_first_divergence"],
                    "#1: epsilon.md != beta.md",
                )
                self.assertEqual(
                    report["after_reset_order_first_divergence"],
                    "none",
                )
                self.assertEqual(
                    report["after_reset_vs_qmd_default_first_divergence"],
                    "none",
                )
                self.assertEqual(
                    report["after_reset_vs_qmd_replay_first_divergence"],
                    "#1: epsilon.md != beta.md",
                )
                self.assertEqual(
                    report["newest_local_pair_local_qmd_internal_bucket_keys"],
                    ["replay_order"],
                )
                self.assertEqual(
                    report["newest_local_pair_local_qmd_internal_bucket_labels"],
                    ["replay order"],
                )
                self.assertEqual(
                    report["newest_local_pair_local_qmd_internal_shape_summary"],
                    "qmd replay diverges from qmd default (#1: epsilon.md != beta.md); qmd after-reset matches qmd default only",
                )
                self.assertEqual(
                    report["newest_local_pair_qmd_default_replay_relation_status"],
                    summary["newest_local_pair_qmd_default_replay_relation_status"],
                )
                self.assertEqual(
                    report["newest_local_pair_qmd_default_replay_relation_summary"],
                    summary["newest_local_pair_qmd_default_replay_relation_summary"],
                )
                self.assertEqual(report["qmd_source_dist_root"], "/tmp/qmd-dist")
                self.assertEqual(
                    report["newest_local_pair_summary"],
                    summary["newest_local_pair_summary"],
                )
                self.assertEqual(
                    report["authoritative_family_summary"],
                    summary["authoritative_family_summary"],
                )
                self.assertEqual(
                    report["matching_current_code_reread_summary"],
                    summary["matching_current_code_reread_summary"],
                )
                self.assertEqual(
                    report["current_code_honesty_delta_summary"],
                    summary["current_code_honesty_delta_summary"],
                )
                self.assertEqual(
                    report["latest_local_anchor_freeze_vs_runtime_relation_summary"],
                    summary["latest_local_anchor_freeze_vs_runtime_relation_summary"],
                )

    def test_main_writes_active_vs_frozen_replay_sensitivity_artifact_when_frozen_pair_is_provided(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_family = root / "prior-family.json"
            prior_family.write_text("{}", encoding="utf-8")
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            frozen_pair_report = root / "frozen-pair.json"
            write_frozen_replay_sensitivity_pair_report(frozen_pair_report)
            output_prefix = root / "artifacts" / "sq-refresh"
            bundle_label = "1780078678729209623-3959418"

            live_guard = subprocess.CompletedProcess(
                args=["cargo"],
                returncode=0,
                stdout=(
                    f"replay-aware artifact bundle: /tmp/query-expand-side-by-side/{bundle_label}\n"
                ),
                stderr="",
            )
            rebuild = subprocess.CompletedProcess(args=["python3"], returncode=0, stdout="", stderr="")

            def run_side_effect(*args, **kwargs):
                call_index = run_side_effect.call_count
                run_side_effect.call_count += 1
                if call_index == 0:
                    return live_guard
                write_rebuilt_reports_with_active_replay_sensitivity_seam(output_prefix, bundle_label)
                return rebuild

            run_side_effect.call_count = 0

            stdout_buffer = io.StringIO()
            with mock.patch.object(MODULE.subprocess, "run", side_effect=run_side_effect):
                argv = [
                    "refresh",
                    str(prior_family),
                    str(output_prefix),
                    "--rebuild-script",
                    str(rebuild_script),
                    "--frozen-pair-report-json",
                    str(frozen_pair_report),
                ]
                with mock.patch.object(MODULE.sys, "argv", argv):
                    with contextlib.redirect_stdout(stdout_buffer):
                        exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)

            sensitivity_path = MODULE.build_active_vs_frozen_replay_sensitivity_json_path(output_prefix)
            sensitivity_payload = json.loads(sensitivity_path.read_text(encoding="utf-8"))
            _, _, summary_path = MODULE.build_transcript_paths(output_prefix)
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            pair_json, family_json, reread_json = MODULE.build_report_paths(output_prefix)
            pair_report = json.loads(pair_json.read_text(encoding="utf-8"))
            family_report = json.loads(family_json.read_text(encoding="utf-8"))
            reread_report = json.loads(reread_json.read_text(encoding="utf-8"))

            self.assertEqual(
                summary["active_vs_frozen_replay_sensitivity_json"],
                str(sensitivity_path.resolve()),
            )
            self.assertEqual(
                summary["active_vs_frozen_replay_sensitivity_status"],
                "qmd_changes_top_three_while_smart_query_branches_stay_fixed",
            )
            self.assertEqual(summary["active_vs_frozen_replay_sensitivity"], sensitivity_payload)
            self.assertEqual(
                sensitivity_payload["status"],
                "qmd_changes_top_three_while_smart_query_branches_stay_fixed",
            )
            self.assertEqual(
                sensitivity_payload["active"]["bundle_label"],
                bundle_label,
            )
            self.assertEqual(
                sensitivity_payload["frozen"]["bundle_label"],
                "1777543646516152741-4033114",
            )
            self.assertEqual(
                sensitivity_payload["active"]["qmd_replay_top_three"],
                ["epsilon.md", "beta.md", "zeta.md"],
            )
            self.assertEqual(
                sensitivity_payload["frozen"]["qmd_replay_top_three"],
                ["beta.md", "epsilon.md", "zeta.md"],
            )
            self.assertEqual(
                pair_report["active_vs_frozen_replay_sensitivity_json"],
                str(sensitivity_path.resolve()),
            )
            self.assertEqual(
                family_report["active_vs_frozen_replay_sensitivity_json"],
                str(sensitivity_path.resolve()),
            )
            self.assertEqual(
                reread_report["active_vs_frozen_replay_sensitivity_json"],
                str(sensitivity_path.resolve()),
            )
            stdout_text = stdout_buffer.getvalue()
            self.assertIn(
                f"active_vs_frozen_replay_sensitivity_json={sensitivity_path.resolve()}",
                stdout_text,
            )
            self.assertIn(
                "active_vs_frozen_replay_sensitivity_status=qmd_changes_top_three_while_smart_query_branches_stay_fixed",
                stdout_text,
            )

    def test_main_reuses_prior_report_annotated_frozen_pair_when_flag_is_omitted(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            frozen_pair_report = root / "known-frozen-pair.json"
            write_frozen_replay_sensitivity_pair_report(frozen_pair_report)
            prior_family = root / "prior-family.json"
            prior_family.write_text(
                json.dumps({"frozen_pair_report_json": str(frozen_pair_report)}),
                encoding="utf-8",
            )
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            output_prefix = root / "artifacts" / "sq-refresh"
            bundle_label = "1780078678729209623-3959418"

            live_guard = subprocess.CompletedProcess(
                args=["cargo"],
                returncode=0,
                stdout=(
                    f"replay-aware artifact bundle: /tmp/query-expand-side-by-side/{bundle_label}\n"
                ),
                stderr="",
            )
            rebuild = subprocess.CompletedProcess(args=["python3"], returncode=0, stdout="", stderr="")

            def run_side_effect(*args, **kwargs):
                call_index = run_side_effect.call_count
                run_side_effect.call_count += 1
                if call_index == 0:
                    return live_guard
                write_rebuilt_reports_with_active_replay_sensitivity_seam(output_prefix, bundle_label)
                return rebuild

            run_side_effect.call_count = 0

            with mock.patch.object(MODULE.subprocess, "run", side_effect=run_side_effect):
                argv = [
                    "refresh",
                    str(prior_family),
                    str(output_prefix),
                    "--rebuild-script",
                    str(rebuild_script),
                ]
                with mock.patch.object(MODULE.sys, "argv", argv):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            self.assertEqual(run_side_effect.call_count, 2)

            sensitivity_path = MODULE.build_active_vs_frozen_replay_sensitivity_json_path(output_prefix)
            summary = json.loads(
                MODULE.build_transcript_paths(output_prefix)[2].read_text(encoding="utf-8")
            )
            pair_json, family_json, reread_json = MODULE.build_report_paths(output_prefix)
            pair_report = json.loads(pair_json.read_text(encoding="utf-8"))
            family_report = json.loads(family_json.read_text(encoding="utf-8"))
            reread_report = json.loads(reread_json.read_text(encoding="utf-8"))

            self.assertEqual(summary["frozen_pair_report_json"], str(frozen_pair_report.resolve()))
            self.assertEqual(
                summary["frozen_pair_report_json_source"],
                "prior_family_report.frozen_pair_report_json",
            )
            self.assertEqual(
                summary["active_vs_frozen_replay_sensitivity_json"],
                str(sensitivity_path.resolve()),
            )
            self.assertTrue(sensitivity_path.exists())
            sensitivity_payload = json.loads(sensitivity_path.read_text(encoding="utf-8"))
            self.assertEqual(
                sensitivity_payload["status"],
                "qmd_changes_top_three_while_smart_query_branches_stay_fixed",
            )
            self.assertEqual(
                pair_report["frozen_pair_report_json_source"],
                "prior_family_report.frozen_pair_report_json",
            )
            self.assertEqual(
                family_report["frozen_pair_report_json_source"],
                "prior_family_report.frozen_pair_report_json",
            )
            self.assertEqual(
                reread_report["frozen_pair_report_json_source"],
                "prior_family_report.frozen_pair_report_json",
            )

    def test_main_reuses_prior_family_selection_mode_lane_roots_and_qmd_dist_root_when_flags_are_omitted(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            qmd_dist_root = root / "qmd-dist"
            qmd_dist_root.mkdir()
            maintained_report_dir = root / "maintained"
            maintained_report_dir.mkdir()
            split_root = root / "query-expand-side-by-side"
            prior_bundle = split_root / "1778485000000000000-1"
            split_root.mkdir()
            prior_bundle.mkdir()
            prior_family = root / "prior-family.json"
            prior_family.write_text(
                json.dumps(
                    {
                        "requested_selection_mode": "prefer-command-capture-compatible",
                        "maintained_report_dir": str(maintained_report_dir),
                        "selected_bundle_dirs": [str(prior_bundle)],
                        "qmd_dist_root": str(qmd_dist_root),
                    }
                ),
                encoding="utf-8",
            )
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            output_prefix = root / "artifacts" / "sq-refresh"

            live_guard = subprocess.CompletedProcess(
                args=["cargo"],
                returncode=101,
                stdout=(
                    "replay-aware artifact bundle: /tmp/query-expand-side-by-side/1778485829212727259-4064885\n"
                ),
                stderr="",
            )
            rebuild = subprocess.CompletedProcess(args=["python3"], returncode=0, stdout="", stderr="")

            def run_side_effect(*args, **kwargs):
                call_index = run_side_effect.call_count
                run_side_effect.call_count += 1
                if call_index == 0:
                    return live_guard
                write_stub_rebuilt_reports(output_prefix)
                return rebuild

            run_side_effect.call_count = 0

            with mock.patch.object(MODULE.subprocess, "run", side_effect=run_side_effect):
                argv = [
                    "refresh",
                    str(prior_family),
                    str(output_prefix),
                    "--rebuild-script",
                    str(rebuild_script),
                ]
                with mock.patch.object(MODULE.sys, "argv", argv):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            _, _, summary_path = MODULE.build_transcript_paths(output_prefix)
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(summary["selection_mode"], "prefer-command-capture-compatible")
            self.assertEqual(
                summary["selection_mode_source"],
                "prior_family_report.requested_selection_mode",
            )
            self.assertEqual(summary["maintained_report_dir"], str(maintained_report_dir.resolve()))
            self.assertEqual(
                summary["maintained_report_dir_source"],
                "prior_family_report.maintained_report_dir",
            )
            self.assertEqual(summary["split_root"], str(split_root.resolve()))
            self.assertEqual(
                summary["split_root_source"],
                "prior_family_report.selected_bundle_dirs_common_parent",
            )
            self.assertEqual(summary["qmd_dist_root"], str(qmd_dist_root.resolve()))
            self.assertEqual(
                summary["qmd_dist_root_source"],
                "prior_family_report.qmd_dist_root",
            )

            for report_path in MODULE.build_report_paths(output_prefix):
                report = json.loads(report_path.read_text(encoding="utf-8"))
                self.assertEqual(
                    report["live_guard_selection_mode"],
                    "prefer-command-capture-compatible",
                )
                self.assertEqual(
                    report["live_guard_selection_mode_source"],
                    "prior_family_report.requested_selection_mode",
                )
                self.assertEqual(report["live_guard_maintained_report_dir"], str(maintained_report_dir.resolve()))
                self.assertEqual(
                    report["live_guard_maintained_report_dir_source"],
                    "prior_family_report.maintained_report_dir",
                )
                self.assertEqual(report["live_guard_split_root"], str(split_root.resolve()))
                self.assertEqual(
                    report["live_guard_split_root_source"],
                    "prior_family_report.selected_bundle_dirs_common_parent",
                )
                self.assertEqual(report["live_guard_qmd_dist_root"], str(qmd_dist_root.resolve()))
                self.assertEqual(
                    report["live_guard_qmd_dist_root_source"],
                    "prior_family_report.qmd_dist_root",
                )
                self.assertEqual(
                    report["rebuild_command"],
                    [
                        MODULE.sys.executable,
                        str(rebuild_script),
                        "1778485829212727259-4064885",
                        str(prior_family.resolve()),
                        str(output_prefix),
                        "--maintained-report-dir",
                        str(maintained_report_dir.resolve()),
                        "--split-root",
                        str(split_root.resolve()),
                        "--selection-mode",
                        "prefer-command-capture-compatible",
                        "--qmd-dist-root",
                        str(qmd_dist_root.resolve()),
                    ],
                )

    def test_main_records_auto_detected_qmd_dist_root_in_summary_and_rebuild_command(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            qmd_dist_root = root / "qmd-dist"
            qmd_dist_root.mkdir()
            (qmd_dist_root / "store.js").write_text("// stub\n", encoding="utf-8")
            (qmd_dist_root / "llm.js").write_text("// stub\n", encoding="utf-8")
            prior_family = root / "prior-family.json"
            prior_family.write_text("{}", encoding="utf-8")
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            output_prefix = root / "artifacts" / "sq-refresh"

            live_guard = subprocess.CompletedProcess(
                args=["cargo"],
                returncode=101,
                stdout=(
                    "replay-aware artifact bundle: /tmp/query-expand-side-by-side/1778485829212727259-4064885\n"
                ),
                stderr="",
            )
            rebuild = subprocess.CompletedProcess(args=["python3"], returncode=0, stdout="", stderr="")

            def run_side_effect(*args, **kwargs):
                call_index = run_side_effect.call_count
                run_side_effect.call_count += 1
                if call_index == 0:
                    return live_guard
                write_stub_rebuilt_reports(output_prefix)
                return rebuild

            run_side_effect.call_count = 0

            with mock.patch.object(MODULE.subprocess, "run", side_effect=run_side_effect):
                with mock.patch.dict(os.environ, {"QMD_DIST_ROOT": str(qmd_dist_root)}, clear=False):
                    argv = [
                        "refresh",
                        str(prior_family),
                        str(output_prefix),
                        "--rebuild-script",
                        str(rebuild_script),
                    ]
                    with mock.patch.object(MODULE.sys, "argv", argv):
                        exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            _, _, summary_path = MODULE.build_transcript_paths(output_prefix)
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(summary["qmd_dist_root"], str(qmd_dist_root.resolve()))
            self.assertEqual(summary["qmd_dist_root_source"], "env:QMD_DIST_ROOT")
            self.assertIn("--qmd-dist-root", summary["rebuild_command"])
            self.assertEqual(summary["rebuild_command"][-1], str(qmd_dist_root.resolve()))

            for report_path in MODULE.build_report_paths(output_prefix):
                report = json.loads(report_path.read_text(encoding="utf-8"))
                self.assertEqual(report["live_guard_qmd_dist_root"], str(qmd_dist_root.resolve()))
                self.assertEqual(report["live_guard_qmd_dist_root_source"], "env:QMD_DIST_ROOT")

    def test_main_passes_archived_anchor_refresh_flags_through_to_rebuild_command(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_family = root / "prior-family.json"
            prior_family.write_text("{}", encoding="utf-8")
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            rerun_helper = root / "rerun-helper.py"
            rerun_helper.write_text("# stub\n", encoding="utf-8")
            smart_query_bin = root / "smart-query"
            smart_query_bin.write_text("#!/bin/sh\n", encoding="utf-8")
            smart_query_bin.chmod(0o755)
            output_prefix = root / "artifacts" / "sq-refresh"

            live_guard = subprocess.CompletedProcess(
                args=["cargo"],
                returncode=101,
                stdout=(
                    "replay-aware artifact bundle: /tmp/query-expand-side-by-side/1778485829212727259-4064885\n"
                ),
                stderr="",
            )
            rebuild = subprocess.CompletedProcess(args=["python3"], returncode=0, stdout="", stderr="")

            def run_side_effect(*args, **kwargs):
                call_index = run_side_effect.call_count
                run_side_effect.call_count += 1
                if call_index == 0:
                    return live_guard
                write_stub_rebuilt_reports(output_prefix)
                return rebuild

            run_side_effect.call_count = 0

            with mock.patch.object(MODULE.subprocess, "run", side_effect=run_side_effect):
                with mock.patch.dict(os.environ, {}, clear=True):
                    argv = [
                        "refresh",
                        str(prior_family),
                        str(output_prefix),
                        "--rebuild-script",
                        str(rebuild_script),
                        "--refresh-archived-anchor-bundle",
                        "--rerun-archived-helper",
                        str(rerun_helper),
                        "--smart-query-bin",
                        str(smart_query_bin),
                    ]
                    with mock.patch.object(MODULE.sys, "argv", argv):
                        exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            _, _, summary_path = MODULE.build_transcript_paths(output_prefix)
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertTrue(summary["refresh_archived_anchor_bundle"])
            self.assertEqual(summary["rerun_archived_helper"], str(rerun_helper))
            self.assertEqual(summary["smart_query_bin"], str(smart_query_bin))
            self.assertEqual(
                summary["rebuild_command"][:11],
                [
                    MODULE.sys.executable,
                    str(rebuild_script),
                    "1778485829212727259-4064885",
                    str(prior_family.resolve()),
                    str(output_prefix),
                    "--maintained-report-dir",
                    str(MODULE.DEFAULT_MAINTAINED_REPORT_DIR.resolve()),
                    "--split-root",
                    str(MODULE.DEFAULT_SPLIT_ROOT.resolve()),
                    "--selection-mode",
                    MODULE.DEFAULT_SELECTION_MODE,
                ],
            )
            self.assertEqual(
                summary["rebuild_command"][-5:],
                [
                    "--refresh-archived-anchor-bundle",
                    "--rerun-archived-helper",
                    str(rerun_helper),
                    "--smart-query-bin",
                    str(smart_query_bin),
                ],
            )

            for report_path in MODULE.build_report_paths(output_prefix):
                report = json.loads(report_path.read_text(encoding="utf-8"))
                self.assertTrue(report["live_guard_refresh_archived_anchor_bundle"])
                self.assertEqual(report["live_guard_rerun_archived_helper"], str(rerun_helper))
                self.assertEqual(report["live_guard_smart_query_bin"], str(smart_query_bin))

    def test_main_writes_direct_variability_summary_when_inputs_are_provided(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_family = root / "prior-family.json"
            prior_family.write_text("{}", encoding="utf-8")
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            output_prefix = root / "artifacts" / "sq-refresh"
            run_a = write_direct_variability_summary(
                root,
                "run-a",
                label="broader standalone expand candidate-limit",
                qmd_order=["epsilon.md", "alpha.md"],
                smart_query_order=["epsilon.md", "beta.md"],
            )
            run_b = write_direct_variability_summary(
                root,
                "run-b",
                label="broader standalone expand candidate-limit",
                qmd_order=["epsilon.md", "beta.md"],
                smart_query_order=["epsilon.md", "beta.md"],
            )

            live_guard = subprocess.CompletedProcess(
                args=["cargo"],
                returncode=0,
                stdout=(
                    "replay-aware artifact bundle: /tmp/query-expand-side-by-side/1778485829212727259-4064885\n"
                ),
                stderr="",
            )
            rebuild = subprocess.CompletedProcess(args=["python3"], returncode=0, stdout="", stderr="")

            def run_side_effect(*args, **kwargs):
                argv = args[0]
                if argv and argv[0] == "cargo":
                    return live_guard
                if argv and len(argv) > 1 and str(argv[1]).endswith("summarize_query_expand_direct_variability.py"):
                    write_json_target = pathlib.Path(argv[argv.index("--write-json") + 1])
                    direct_payload = {
                        "status": "qmd_order_changes_flip_direct_parity_against_stable_smart_query_order",
                        "run_count": 2,
                        "report_source_kinds": ["bundle_summary_json"],
                        "report_source_kind_counts": [
                            {"report_source_kind": "bundle_summary_json", "count": 2}
                        ],
                        "saved_summary_inputs": [],
                        "saved_summary_input_count": 0,
                        "qmd_default_order_relation": "changed",
                        "smart_query_default_order_relation": "stable",
                        "exact_match_count": 1,
                        "qmd_default_order_variant_frequencies": [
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
                        "smart_query_default_order_variant_frequencies": [
                            {
                                "order": ["epsilon.md", "beta.md"],
                                "count": 2,
                                "bundle_labels": ["run-a", "run-b"],
                                "default_exact_match_count": 1,
                            }
                        ],
                        "qmd_expansion_prelude_variants": [
                            ["expand: retrieval", "lex: definition of retrieval in data"],
                            ["expand: retrieval"],
                        ],
                        "smart_query_expansion_prelude_variants": [
                            ["lex: definition of retrieval in data"],
                            [],
                        ],
                        "qmd_default_document_pool": ["epsilon.md", "alpha.md", "beta.md"],
                        "smart_query_default_document_pool": ["epsilon.md", "beta.md"],
                        "shared_default_document_pool": ["epsilon.md", "beta.md"],
                        "qmd_replay_matches_qmd_default_count": 1,
                        "qmd_after_llm_cache_reset_matches_qmd_default_count": 1,
                        "smart_query_after_llm_cache_reset_matches_qmd_default_count": 1,
                        "smart_query_replay_matches_qmd_default_count": 0,
                        "smart_query_replay_lex_only_matches_qmd_default_count": 1,
                        "smart_query_replay_vec_only_matches_qmd_default_count": 0,
                        "runtime_retarget_posture": "qmd_default_instability_keep_runtime_fixed",
                        "runtime_retarget_justified": False,
                        "safe_to_call_slice_stable": False,
                        "qmd_vs_stable_smart_query_default_relation": {
                            "diagnosis": "qmd_variants_escape_stable_smart_query_default_pool"
                        },
                        "report_ordering_strategy": "bundle_label_sequence_ascending",
                        "latest_run_effect": {
                            "bundle_label": "run-b",
                            "default_exact_match": True,
                            "qmd_order": ["epsilon.md", "beta.md"],
                            "smart_query_order": ["epsilon.md", "beta.md"],
                            "qmd_replay_order": ["epsilon.md", "beta.md"],
                            "smart_query_replay_order": ["zeta.md", "beta.md"],
                            "smart_query_replay_lex_only_order": ["epsilon.md", "beta.md"],
                            "smart_query_replay_vec_only_order": ["epsilon.md", "beta.md"],
                            "qmd_after_llm_cache_reset_order": ["epsilon.md", "beta.md"],
                            "smart_query_after_llm_cache_reset_order": ["epsilon.md", "beta.md"],
                            "qmd_expansion_prelude": ["expand: retrieval"],
                            "smart_query_expansion_prelude": [],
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
                            "smart_query_replay_lex_only_matches_qmd_default": True,
                            "smart_query_replay_vec_only_matches_qmd_default": True,
                            "qmd_replay_match_increases_qmd_default_count": True,
                            "qmd_after_llm_cache_reset_match_increases_qmd_default_count": True,
                            "smart_query_after_llm_cache_reset_match_increases_qmd_default_count": True,
                            "smart_query_replay_match_increases_qmd_default_count": False,
                            "smart_query_replay_lex_only_match_increases_qmd_default_count": True,
                            "smart_query_replay_vec_only_match_increases_qmd_default_count": True,
                            "classification": "new_qmd_default_variant_against_existing_smart_query_default",
                            "discussion_value": "widens_qmd_branch_family",
                        },
                        "latest_run_bundle_label": "   ",
                        "latest_run_default_exact_match": None,
                        "latest_run_report_source_kind": "bundle_summary_json",
                        "latest_run_source_summary_input": None,
                        "latest_run_qmd_order": [],
                        "latest_run_smart_query_order": [],
                        "latest_run_qmd_replay_order": [],
                        "latest_run_smart_query_replay_order": [],
                        "latest_run_smart_query_replay_lex_only_order": [],
                        "latest_run_smart_query_replay_vec_only_order": [],
                        "latest_run_qmd_after_llm_cache_reset_order": [],
                        "latest_run_smart_query_after_llm_cache_reset_order": [],
                        "latest_run_qmd_expansion_prelude": [],
                        "latest_run_smart_query_expansion_prelude": [],
                        "latest_run_qmd_default_variant_seen_before_latest_run": None,
                        "latest_run_smart_query_default_variant_seen_before_latest_run": None,
                        "latest_run_default_pair_seen_before_latest_run": None,
                        "latest_run_qmd_replay_matches_qmd_default": True,
                        "latest_run_qmd_after_llm_cache_reset_matches_qmd_default": True,
                        "latest_run_smart_query_after_llm_cache_reset_matches_qmd_default": True,
                        "latest_run_smart_query_replay_matches_qmd_default": None,
                        "latest_run_smart_query_replay_lex_only_matches_qmd_default": None,
                        "latest_run_smart_query_replay_vec_only_matches_qmd_default": None,
                        "latest_run_qmd_replay_variant_seen_before_latest_run": None,
                        "latest_run_qmd_after_llm_cache_reset_variant_seen_before_latest_run": None,
                        "latest_run_smart_query_after_llm_cache_reset_variant_seen_before_latest_run": None,
                        "latest_run_smart_query_replay_variant_seen_before_latest_run": None,
                        "latest_run_smart_query_replay_lex_only_variant_seen_before_latest_run": None,
                        "latest_run_smart_query_replay_vec_only_variant_seen_before_latest_run": None,
                        "latest_run_qmd_replay_match_increases_qmd_default_count": True,
                        "latest_run_qmd_after_llm_cache_reset_match_increases_qmd_default_count": True,
                        "latest_run_smart_query_after_llm_cache_reset_match_increases_qmd_default_count": True,
                        "latest_run_smart_query_replay_match_increases_qmd_default_count": None,
                        "latest_run_smart_query_replay_lex_only_match_increases_qmd_default_count": None,
                        "latest_run_smart_query_replay_vec_only_match_increases_qmd_default_count": None,
                        "latest_run_classification": "   ",
                        "latest_run_discussion_value": "   ",
                        "recommended_next_step": "Keep runtime fixed; reuse this summary first and only rerun if a genuinely new qmd branch shape appears.",
                        "future_guardrail_note": "saved-summary-first direct variability rerereads still own this slice",
                        "summary": "status=qmd_order_changes_flip_direct_parity_against_stable_smart_query_order; qmd_default=changed (2 variants); smart_query_default=stable (1 variants); exact_matches=1/2; latest_run_discussion_value=widens_qmd_branch_family; latest_run_smart_query_replay_match_increase=False; runtime_retarget_posture=qmd_default_instability_keep_runtime_fixed",
                        "reports": [
                            {"bundle_label": "run-a"},
                            {"bundle_label": "run-b"},
                        ],
                    }
                    write_json_target.parent.mkdir(parents=True, exist_ok=True)
                    write_json_target.write_text(json.dumps(direct_payload) + "\n", encoding="utf-8")
                    return subprocess.CompletedProcess(
                        args=argv,
                        returncode=0,
                        stdout=json.dumps(direct_payload),
                        stderr="",
                    )
                write_stub_rebuilt_reports(output_prefix)
                return rebuild

            stdout_buffer = io.StringIO()
            with mock.patch.object(MODULE.subprocess, "run", side_effect=run_side_effect):
                argv = [
                    "refresh",
                    str(prior_family),
                    str(output_prefix),
                    "--rebuild-script",
                    str(rebuild_script),
                    "--direct-variability-summaries",
                    str(run_a.parent),
                    str(run_b.parent),
                ]
                with mock.patch.object(MODULE.sys, "argv", argv):
                    with contextlib.redirect_stdout(stdout_buffer):
                        exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            _, _, summary_path = MODULE.build_transcript_paths(output_prefix)
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            direct_variability_path = MODULE.build_direct_variability_summary_json_path(output_prefix)
            payload = json.loads(direct_variability_path.read_text(encoding="utf-8"))
            pair_json, family_json, reread_json = MODULE.build_report_paths(output_prefix)
            pair_report = json.loads(pair_json.read_text(encoding="utf-8"))
            family_report = json.loads(family_json.read_text(encoding="utf-8"))
            reread_report = json.loads(reread_json.read_text(encoding="utf-8"))

            self.assertEqual(
                summary["direct_variability_inputs"],
                [str(run_a.parent), str(run_b.parent)],
            )
            self.assertEqual(summary["direct_variability_inputs_source"], "explicit")
            self.assertEqual(
                summary["direct_variability_summary_json"],
                str(direct_variability_path),
            )
            self.assertEqual(
                summary["direct_variability_report_source_kinds"],
                ["bundle_summary_json"],
            )
            self.assertEqual(
                summary["direct_variability_report_source_kind_counts"],
                [{"report_source_kind": "bundle_summary_json", "count": 2}],
            )
            self.assertEqual(summary["direct_variability_saved_summary_inputs"], [])
            self.assertEqual(summary["direct_variability_saved_summary_input_count"], 0)
            self.assertEqual(summary["direct_variability_unique_bundle_label_count"], 2)
            self.assertEqual(
                summary["direct_variability_bundle_label_counts"],
                [
                    {"bundle_label": "run-a", "count": 1},
                    {"bundle_label": "run-b", "count": 1},
                ],
            )
            self.assertEqual(summary["direct_variability_repeated_bundle_labels"], [])
            self.assertEqual(
                summary["direct_variability_latest_run_report_source_kind"],
                "bundle_summary_json",
            )
            self.assertIsNone(summary["direct_variability_latest_run_source_summary_input"])
            self.assertEqual(summary["direct_variability_latest_run_source_summary_inputs"], [])
            self.assertEqual(
                summary["direct_variability_status"],
                "qmd_order_changes_flip_direct_parity_against_stable_smart_query_order",
            )
            self.assertEqual(summary["direct_variability_run_count"], 2)
            self.assertEqual(summary["direct_variability_qmd_default_order_relation"], "changed")
            self.assertEqual(summary["direct_variability_smart_query_default_order_relation"], "stable")
            self.assertEqual(summary["direct_variability_exact_match_count"], 1)
            self.assertEqual(
                summary["direct_variability_qmd_default_order_variant_frequencies"][0]["order"],
                ["epsilon.md", "alpha.md"],
            )
            self.assertEqual(
                summary["direct_variability_smart_query_default_order_variant_frequencies"],
                [
                    {
                        "order": ["epsilon.md", "beta.md"],
                        "count": 2,
                        "bundle_labels": ["run-a", "run-b"],
                        "default_exact_match_count": 1,
                    }
                ],
            )
            self.assertEqual(
                summary["direct_variability_qmd_expansion_prelude_variants"],
                [
                    ["expand: retrieval", "lex: definition of retrieval in data"],
                    ["expand: retrieval"],
                ],
            )
            self.assertEqual(
                summary["direct_variability_smart_query_expansion_prelude_variants"],
                [
                    ["lex: definition of retrieval in data"],
                    [],
                ],
            )
            self.assertEqual(
                summary["direct_variability_qmd_default_document_pool"],
                ["epsilon.md", "alpha.md", "beta.md"],
            )
            self.assertEqual(
                summary["direct_variability_smart_query_default_document_pool"],
                ["epsilon.md", "beta.md"],
            )
            self.assertEqual(
                summary["direct_variability_shared_default_document_pool"],
                ["epsilon.md", "beta.md"],
            )
            self.assertEqual(
                summary["direct_variability_future_guardrail_note"],
                "saved-summary-first direct variability rerereads still own this slice",
            )
            self.assertEqual(summary["direct_variability_qmd_replay_matches_qmd_default_count"], 1)
            self.assertEqual(
                summary["direct_variability_qmd_after_llm_cache_reset_matches_qmd_default_count"],
                1,
            )
            self.assertEqual(
                summary[
                    "direct_variability_smart_query_after_llm_cache_reset_matches_qmd_default_count"
                ],
                1,
            )
            self.assertEqual(
                summary["direct_variability_smart_query_replay_matches_qmd_default_count"],
                0,
            )
            self.assertEqual(
                summary[
                    "direct_variability_smart_query_replay_lex_only_matches_qmd_default_count"
                ],
                1,
            )
            self.assertEqual(
                summary[
                    "direct_variability_smart_query_replay_vec_only_matches_qmd_default_count"
                ],
                0,
            )
            self.assertEqual(
                summary["direct_variability_runtime_retarget_posture"],
                "qmd_default_instability_keep_runtime_fixed",
            )
            self.assertFalse(summary["direct_variability_runtime_retarget_justified"])
            self.assertFalse(summary["direct_variability_safe_to_call_slice_stable"])
            self.assertEqual(
                summary["direct_variability_stable_pool_diagnosis"],
                "qmd_variants_escape_stable_smart_query_default_pool",
            )
            self.assertEqual(
                summary["direct_variability_stable_pool_relation"]["diagnosis"],
                "qmd_variants_escape_stable_smart_query_default_pool",
            )
            self.assertEqual(
                summary["direct_variability_report_ordering_strategy"],
                "bundle_label_sequence_ascending",
            )
            self.assertEqual(summary["direct_variability_latest_run_bundle_label"], "run-b")
            self.assertTrue(summary["direct_variability_latest_run_default_exact_match"])
            self.assertEqual(summary["direct_variability_latest_run_qmd_order"], ["epsilon.md", "beta.md"])
            self.assertEqual(summary["direct_variability_latest_run_smart_query_order"], ["epsilon.md", "beta.md"])
            self.assertEqual(summary["direct_variability_latest_run_qmd_replay_order"], ["epsilon.md", "beta.md"])
            self.assertEqual(summary["direct_variability_latest_run_smart_query_replay_order"], ["zeta.md", "beta.md"])
            self.assertTrue(summary["direct_variability_latest_run_qmd_replay_matches_qmd_default"])
            self.assertTrue(
                summary[
                    "direct_variability_latest_run_qmd_replay_match_increases_qmd_default_count"
                ]
            )
            self.assertTrue(
                summary[
                    "direct_variability_latest_run_qmd_after_llm_cache_reset_matches_qmd_default"
                ]
            )
            self.assertTrue(
                summary[
                    "direct_variability_latest_run_smart_query_after_llm_cache_reset_matches_qmd_default"
                ]
            )
            self.assertTrue(
                summary[
                    "direct_variability_latest_run_qmd_after_llm_cache_reset_match_increases_qmd_default_count"
                ]
            )
            self.assertTrue(
                summary[
                    "direct_variability_latest_run_smart_query_after_llm_cache_reset_match_increases_qmd_default_count"
                ]
            )
            self.assertFalse(
                summary["direct_variability_latest_run_smart_query_replay_matches_qmd_default"]
            )
            self.assertFalse(
                summary[
                    "direct_variability_latest_run_smart_query_replay_match_increases_qmd_default_count"
                ]
            )
            self.assertTrue(
                summary[
                    "direct_variability_latest_run_smart_query_replay_lex_only_matches_qmd_default"
                ]
            )
            self.assertTrue(
                summary[
                    "direct_variability_latest_run_smart_query_replay_lex_only_match_increases_qmd_default_count"
                ]
            )
            self.assertTrue(
                summary[
                    "direct_variability_latest_run_smart_query_replay_vec_only_matches_qmd_default"
                ]
            )
            self.assertTrue(
                summary[
                    "direct_variability_latest_run_smart_query_replay_vec_only_match_increases_qmd_default_count"
                ]
            )
            self.assertEqual(
                summary["direct_variability_latest_run_qmd_expansion_prelude"],
                ["expand: retrieval"],
            )
            self.assertEqual(
                summary["direct_variability_latest_run_smart_query_expansion_prelude"],
                [],
            )
            self.assertFalse(
                summary["direct_variability_latest_run_qmd_default_variant_seen_before_latest_run"]
            )
            self.assertTrue(
                summary[
                    "direct_variability_latest_run_smart_query_default_variant_seen_before_latest_run"
                ]
            )
            self.assertFalse(
                summary["direct_variability_latest_run_default_pair_seen_before_latest_run"]
            )
            self.assertFalse(
                summary["direct_variability_latest_run_qmd_replay_variant_seen_before_latest_run"]
            )
            self.assertFalse(
                summary[
                    "direct_variability_latest_run_qmd_after_llm_cache_reset_variant_seen_before_latest_run"
                ]
            )
            self.assertTrue(
                summary[
                    "direct_variability_latest_run_smart_query_after_llm_cache_reset_variant_seen_before_latest_run"
                ]
            )
            self.assertFalse(
                summary[
                    "direct_variability_latest_run_smart_query_replay_variant_seen_before_latest_run"
                ]
            )
            self.assertFalse(
                summary[
                    "direct_variability_latest_run_smart_query_replay_lex_only_variant_seen_before_latest_run"
                ]
            )
            self.assertTrue(
                summary[
                    "direct_variability_latest_run_smart_query_replay_vec_only_variant_seen_before_latest_run"
                ]
            )
            self.assertEqual(
                summary["direct_variability_latest_run_classification"],
                "new_qmd_default_variant_against_existing_smart_query_default",
            )
            self.assertEqual(
                summary["direct_variability_latest_run_discussion_value"],
                "widens_qmd_branch_family",
            )
            self.assertEqual(
                summary["direct_variability_latest_run_effect"]["classification"],
                "new_qmd_default_variant_against_existing_smart_query_default",
            )
            self.assertIn(
                "genuinely new qmd branch shape appears",
                summary["direct_variability_recommended_next_step"],
            )
            self.assertEqual(
                payload["status"],
                "qmd_order_changes_flip_direct_parity_against_stable_smart_query_order",
            )
            self.assertEqual(
                summary["direct_variability_summary"]["status"],
                payload["status"],
            )
            self.assertEqual(
                summary["direct_variability_summary"]["unique_bundle_label_count"],
                2,
            )
            self.assertEqual(
                summary["direct_variability_summary"]["bundle_label_counts"],
                [
                    {"bundle_label": "run-a", "count": 1},
                    {"bundle_label": "run-b", "count": 1},
                ],
            )
            self.assertEqual(
                summary["direct_variability_summary"]["latest_run_source_summary_inputs"],
                [],
            )
            for report in (pair_report, family_report, reread_report):
                self.assertEqual(
                    report["direct_variability_inputs"],
                    [str(run_a.parent), str(run_b.parent)],
                )
                self.assertEqual(report["direct_variability_inputs_source"], "explicit")
                self.assertEqual(report["direct_variability_command"], summary["direct_variability_command"])
                self.assertEqual(
                    report["direct_variability_summary_json"],
                    str(direct_variability_path),
                )
                self.assertEqual(
                    report["direct_variability_report_source_kinds"],
                    ["bundle_summary_json"],
                )
                self.assertEqual(
                    report["direct_variability_report_source_kind_counts"],
                    [{"report_source_kind": "bundle_summary_json", "count": 2}],
                )
                self.assertEqual(report["direct_variability_saved_summary_inputs"], [])
                self.assertEqual(report["direct_variability_saved_summary_input_count"], 0)
                self.assertEqual(report["direct_variability_unique_bundle_label_count"], 2)
                self.assertEqual(
                    report["direct_variability_bundle_label_counts"],
                    [
                        {"bundle_label": "run-a", "count": 1},
                        {"bundle_label": "run-b", "count": 1},
                    ],
                )
                self.assertEqual(report["direct_variability_repeated_bundle_labels"], [])
                self.assertEqual(
                    report["direct_variability_latest_run_report_source_kind"],
                    "bundle_summary_json",
                )
                self.assertIsNone(report["direct_variability_latest_run_source_summary_input"])
                self.assertEqual(report["direct_variability_latest_run_source_summary_inputs"], [])
                self.assertEqual(
                    report["direct_variability_run_count"],
                    2,
                )
                self.assertEqual(
                    report["direct_variability_qmd_default_order_relation"],
                    "changed",
                )
                self.assertEqual(
                    report["direct_variability_smart_query_default_order_relation"],
                    "stable",
                )
                self.assertEqual(
                    report["direct_variability_qmd_default_document_pool"],
                    ["epsilon.md", "alpha.md", "beta.md"],
                )
                self.assertEqual(
                    report["direct_variability_shared_default_document_pool"],
                    ["epsilon.md", "beta.md"],
                )
                self.assertEqual(
                    report["direct_variability_future_guardrail_note"],
                    "saved-summary-first direct variability rerereads still own this slice",
                )
                self.assertEqual(report["direct_variability_latest_run_bundle_label"], "run-b")
                self.assertTrue(report["direct_variability_latest_run_default_exact_match"])
                self.assertEqual(report["direct_variability_latest_run_qmd_order"], ["epsilon.md", "beta.md"])
                self.assertEqual(report["direct_variability_latest_run_smart_query_order"], ["epsilon.md", "beta.md"])
                self.assertEqual(
                    report["direct_variability_smart_query_expansion_prelude_variants"],
                    [["lex: definition of retrieval in data"], []],
                )
                self.assertEqual(
                    report["direct_variability_latest_run_smart_query_expansion_prelude"],
                    [],
                )
                self.assertFalse(
                    report["direct_variability_latest_run_qmd_replay_variant_seen_before_latest_run"]
                )
                self.assertFalse(
                    report[
                        "direct_variability_latest_run_qmd_after_llm_cache_reset_variant_seen_before_latest_run"
                    ]
                )
                self.assertTrue(
                    report[
                        "direct_variability_latest_run_smart_query_after_llm_cache_reset_variant_seen_before_latest_run"
                    ]
                )
                self.assertFalse(
                    report["direct_variability_latest_run_smart_query_replay_matches_qmd_default"]
                )
                self.assertFalse(
                    report[
                        "direct_variability_latest_run_smart_query_replay_variant_seen_before_latest_run"
                    ]
                )
                self.assertTrue(
                    report[
                        "direct_variability_latest_run_smart_query_replay_lex_only_matches_qmd_default"
                    ]
                )
                self.assertFalse(
                    report[
                        "direct_variability_latest_run_smart_query_replay_lex_only_variant_seen_before_latest_run"
                    ]
                )
                self.assertTrue(
                    report[
                        "direct_variability_latest_run_smart_query_replay_vec_only_matches_qmd_default"
                    ]
                )
                self.assertTrue(
                    report[
                        "direct_variability_latest_run_smart_query_replay_vec_only_variant_seen_before_latest_run"
                    ]
                )
                self.assertEqual(
                    report["direct_variability_qmd_replay_matches_qmd_default_count"],
                    1,
                )
                self.assertEqual(
                    report["direct_variability_smart_query_replay_lex_only_matches_qmd_default_count"],
                    1,
                )
            self.assertIn(
                "direct_variability_inputs_source=explicit",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                f"direct_variability_summary_json={direct_variability_path}",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                f"direct_variability_command={json.dumps(summary['direct_variability_command'])}",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_status=qmd_order_changes_flip_direct_parity_against_stable_smart_query_order",
                stdout_buffer.getvalue(),
            )
            self.assertIn("direct_variability_run_count=2", stdout_buffer.getvalue())
            self.assertIn(
                "direct_variability_qmd_default_order_relation=changed",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_smart_query_default_order_relation=stable",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_exact_match_count=1",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                'direct_variability_qmd_default_order_variant_frequencies=[{"order": ["epsilon.md", "alpha.md"], "count": 1, "bundle_labels": ["run-a"], "default_exact_match_count": 0}, {"order": ["epsilon.md", "beta.md"], "count": 1, "bundle_labels": ["run-b"], "default_exact_match_count": 1}]',
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                'direct_variability_smart_query_default_order_variant_frequencies=[{"order": ["epsilon.md", "beta.md"], "count": 2, "bundle_labels": ["run-a", "run-b"], "default_exact_match_count": 1}]',
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                'direct_variability_qmd_expansion_prelude_variants=[["expand: retrieval", "lex: definition of retrieval in data"], ["expand: retrieval"]]',
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                'direct_variability_smart_query_expansion_prelude_variants=[["lex: definition of retrieval in data"], []]',
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_qmd_default_document_pool=epsilon.md,alpha.md,beta.md",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_smart_query_default_document_pool=epsilon.md,beta.md",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_shared_default_document_pool=epsilon.md,beta.md",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_qmd_replay_matches_qmd_default_count=1",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_qmd_after_llm_cache_reset_matches_qmd_default_count=1",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_smart_query_after_llm_cache_reset_matches_qmd_default_count=1",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_smart_query_replay_matches_qmd_default_count=0",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_smart_query_replay_lex_only_matches_qmd_default_count=1",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_smart_query_replay_vec_only_matches_qmd_default_count=0",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_runtime_retarget_posture=qmd_default_instability_keep_runtime_fixed",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_runtime_retarget_justified=False",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_safe_to_call_slice_stable=False",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_stable_pool_diagnosis=qmd_variants_escape_stable_smart_query_default_pool",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_report_ordering_strategy=bundle_label_sequence_ascending",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_bundle_label=run-b",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_default_exact_match=True",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_qmd_order=epsilon.md,beta.md",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_smart_query_order=epsilon.md,beta.md",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                'direct_variability_latest_run_smart_query_expansion_prelude=[]',
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_qmd_replay_order=epsilon.md,beta.md",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_smart_query_replay_order=zeta.md,beta.md",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_qmd_replay_matches_qmd_default=True",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_qmd_after_llm_cache_reset_matches_qmd_default=True",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_smart_query_after_llm_cache_reset_matches_qmd_default=True",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_smart_query_replay_matches_qmd_default=False",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_smart_query_replay_lex_only_matches_qmd_default=True",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_smart_query_replay_vec_only_matches_qmd_default=True",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_qmd_replay_match_increases_qmd_default_count=True",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_qmd_after_llm_cache_reset_match_increases_qmd_default_count=True",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_smart_query_after_llm_cache_reset_match_increases_qmd_default_count=True",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_smart_query_replay_match_increases_qmd_default_count=False",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_smart_query_replay_lex_only_match_increases_qmd_default_count=True",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_smart_query_replay_vec_only_match_increases_qmd_default_count=True",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                'direct_variability_latest_run_qmd_expansion_prelude=["expand: retrieval"]',
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_qmd_default_variant_seen_before_latest_run=False",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_smart_query_default_variant_seen_before_latest_run=True",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_default_pair_seen_before_latest_run=False",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_qmd_replay_variant_seen_before_latest_run=False",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_qmd_after_llm_cache_reset_variant_seen_before_latest_run=False",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_smart_query_after_llm_cache_reset_variant_seen_before_latest_run=True",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_smart_query_replay_variant_seen_before_latest_run=False",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_smart_query_replay_lex_only_variant_seen_before_latest_run=False",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_smart_query_replay_vec_only_variant_seen_before_latest_run=True",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_classification=new_qmd_default_variant_against_existing_smart_query_default",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_discussion_value=widens_qmd_branch_family",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_report_source_kinds=bundle_summary_json",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                'direct_variability_report_source_kind_counts=[{"report_source_kind": "bundle_summary_json", "count": 2}]',
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_saved_summary_input_count=0",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_unique_bundle_label_count=2",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                'direct_variability_bundle_label_counts=[{"bundle_label": "run-a", "count": 1}, {"bundle_label": "run-b", "count": 1}]',
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_latest_run_report_source=bundle_summary_json",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_recommended_next_step=Keep runtime fixed; reuse this summary first and only rerun if a genuinely new qmd branch shape appears.",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_summary_text=status=qmd_order_changes_flip_direct_parity_against_stable_smart_query_order; qmd_default=changed (2 variants); smart_query_default=stable (1 variants); exact_matches=1/2; latest_run_discussion_value=widens_qmd_branch_family; latest_run_smart_query_replay_match_increase=False; runtime_retarget_posture=qmd_default_instability_keep_runtime_fixed",
                stdout_buffer.getvalue(),
            )

    def test_main_reuses_prior_family_saved_direct_variability_summary_when_inputs_are_omitted(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            saved_direct_summary = root / "saved-direct-variability-summary.json"
            saved_direct_summary.write_text(json.dumps({"reports": []}) + "\n", encoding="utf-8")
            prior_family = root / "prior-family.json"
            prior_family.write_text(
                json.dumps({"direct_variability_summary_json": str(saved_direct_summary)}),
                encoding="utf-8",
            )
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            output_prefix = root / "artifacts" / "sq-refresh"

            live_guard = subprocess.CompletedProcess(
                args=["cargo"],
                returncode=0,
                stdout=(
                    "replay-aware artifact bundle: /tmp/query-expand-side-by-side/1778485829212727259-4064885\n"
                ),
                stderr="",
            )
            rebuild = subprocess.CompletedProcess(args=["python3"], returncode=0, stdout="", stderr="")
            observed_direct_variability_argv: list[str] = []

            def run_side_effect(*args, **kwargs):
                argv = args[0]
                if argv and argv[0] == "cargo":
                    return live_guard
                if argv and len(argv) > 1 and str(argv[1]).endswith("summarize_query_expand_direct_variability.py"):
                    observed_direct_variability_argv[:] = argv
                    write_json_target = pathlib.Path(argv[argv.index("--write-json") + 1])
                    direct_payload = {
                        "status": "qmd_order_changes_flip_direct_parity_against_stable_smart_query_order",
                        "run_count": 1,
                        "report_source_kinds": ["saved_direct_variability_summary_report"],
                        "report_source_kind_counts": [
                            {
                                "report_source_kind": "saved_direct_variability_summary_report",
                                "count": 1,
                            }
                        ],
                        "saved_summary_inputs": [str(saved_direct_summary)],
                        "saved_summary_input_count": 1,
                        "latest_run_report_source_kind": "   ",
                        "latest_run_source_summary_input": "   ",
                        "latest_run_source_summary_inputs": ["   ", str(saved_direct_summary), ""],
                        "recommended_next_step": "Keep runtime fixed; reuse this summary first.",
                        "summary": "status=qmd_order_changes_flip_direct_parity_against_stable_smart_query_order; exact_matches=0/1",
                        "reports": [
                            {
                                "bundle_label": "saved-run",
                                "report_source_kind": "saved_direct_variability_summary_report",
                                "source_summary_input": str(saved_direct_summary),
                                "source_summary_inputs": ["   ", str(saved_direct_summary)],
                            }
                        ],
                    }
                    write_json_target.parent.mkdir(parents=True, exist_ok=True)
                    write_json_target.write_text(json.dumps(direct_payload) + "\n", encoding="utf-8")
                    return subprocess.CompletedProcess(
                        args=argv,
                        returncode=0,
                        stdout=json.dumps(direct_payload),
                        stderr="",
                    )
                write_stub_rebuilt_reports(output_prefix)
                return rebuild

            stdout_buffer = io.StringIO()
            with mock.patch.object(MODULE.subprocess, "run", side_effect=run_side_effect):
                argv = [
                    "refresh",
                    str(prior_family),
                    str(output_prefix),
                    "--rebuild-script",
                    str(rebuild_script),
                ]
                with mock.patch.object(MODULE.sys, "argv", argv):
                    with contextlib.redirect_stdout(stdout_buffer):
                        exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            self.assertIn(str(saved_direct_summary), observed_direct_variability_argv)
            self.assertNotIn("--direct-variability-summaries", observed_direct_variability_argv)

            _, _, summary_path = MODULE.build_transcript_paths(output_prefix)
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            pair_json, family_json, reread_json = MODULE.build_report_paths(output_prefix)

            self.assertEqual(summary["direct_variability_inputs"], [str(saved_direct_summary)])
            self.assertEqual(
                summary["direct_variability_inputs_source"],
                "prior_family_report.direct_variability_summary_json",
            )
            self.assertEqual(
                summary["direct_variability_report_source_kinds"],
                ["saved_direct_variability_summary_report"],
            )
            self.assertEqual(
                summary["direct_variability_report_source_kind_counts"],
                [{"report_source_kind": "saved_direct_variability_summary_report", "count": 1}],
            )
            self.assertEqual(
                summary["direct_variability_saved_summary_inputs"],
                [str(saved_direct_summary)],
            )
            self.assertEqual(summary["direct_variability_saved_summary_input_count"], 1)
            self.assertEqual(summary["direct_variability_unique_bundle_label_count"], 1)
            self.assertEqual(
                summary["direct_variability_bundle_label_counts"],
                [{"bundle_label": "saved-run", "count": 1}],
            )
            self.assertEqual(summary["direct_variability_repeated_bundle_labels"], [])
            self.assertEqual(
                summary["direct_variability_latest_run_report_source_kind"],
                "saved_direct_variability_summary_report",
            )
            self.assertEqual(
                summary["direct_variability_latest_run_source_summary_input"],
                str(saved_direct_summary),
            )
            self.assertEqual(
                summary["direct_variability_latest_run_source_summary_inputs"],
                [str(saved_direct_summary)],
            )
            self.assertEqual(summary["direct_variability_command"], observed_direct_variability_argv)
            self.assertIn(
                "direct_variability_inputs_source=prior_family_report.direct_variability_summary_json",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                f"direct_variability_summary_json={MODULE.build_direct_variability_summary_json_path(output_prefix)}",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                f"direct_variability_command={json.dumps(observed_direct_variability_argv)}",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                f"direct_variability_latest_run_report_source=saved_direct_variability_summary_report via {saved_direct_summary}",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                "direct_variability_unique_bundle_label_count=1",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                'direct_variability_bundle_label_counts=[{"bundle_label": "saved-run", "count": 1}]',
                stdout_buffer.getvalue(),
            )
            for report_path in (pair_json, family_json, reread_json):
                report = json.loads(report_path.read_text(encoding="utf-8"))
                self.assertEqual(report["direct_variability_inputs"], [str(saved_direct_summary)])
                self.assertEqual(
                    report["direct_variability_inputs_source"],
                    "prior_family_report.direct_variability_summary_json",
                )
                self.assertEqual(
                    report["direct_variability_report_source_kinds"],
                    ["saved_direct_variability_summary_report"],
                )
                self.assertEqual(
                    report["direct_variability_report_source_kind_counts"],
                    [{"report_source_kind": "saved_direct_variability_summary_report", "count": 1}],
                )
                self.assertEqual(
                    report["direct_variability_saved_summary_inputs"],
                    [str(saved_direct_summary)],
                )
                self.assertEqual(report["direct_variability_saved_summary_input_count"], 1)
                self.assertEqual(report["direct_variability_unique_bundle_label_count"], 1)
                self.assertEqual(
                    report["direct_variability_bundle_label_counts"],
                    [{"bundle_label": "saved-run", "count": 1}],
                )
                self.assertEqual(report["direct_variability_repeated_bundle_labels"], [])
                self.assertEqual(
                    report["direct_variability_latest_run_report_source_kind"],
                    "saved_direct_variability_summary_report",
                )
                self.assertEqual(
                    report["direct_variability_latest_run_source_summary_input"],
                    str(saved_direct_summary),
                )
                self.assertEqual(
                    report["direct_variability_latest_run_source_summary_inputs"],
                    [str(saved_direct_summary)],
                )
                self.assertEqual(report["direct_variability_command"], observed_direct_variability_argv)

    def test_main_falls_back_to_prior_direct_variability_inputs_when_saved_summary_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            missing_saved_direct_summary = root / "missing-direct-variability-summary.json"
            run_a = write_direct_variability_summary(
                root,
                "run-a",
                label="broader standalone expand candidate-limit",
                qmd_order=["epsilon.md", "alpha.md"],
                smart_query_order=["epsilon.md", "beta.md"],
            )
            run_b = write_direct_variability_summary(
                root,
                "run-b",
                label="broader standalone expand candidate-limit",
                qmd_order=["epsilon.md", "beta.md"],
                smart_query_order=["epsilon.md", "beta.md"],
            )
            prior_family = root / "prior-family.json"
            prior_family.write_text(
                json.dumps(
                    {
                        "direct_variability_summary_json": str(missing_saved_direct_summary),
                        "direct_variability_inputs": [str(run_a.parent), str(run_b.parent)],
                    }
                ),
                encoding="utf-8",
            )
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            output_prefix = root / "artifacts" / "sq-refresh"

            live_guard = subprocess.CompletedProcess(
                args=["cargo"],
                returncode=0,
                stdout=(
                    "replay-aware artifact bundle: /tmp/query-expand-side-by-side/1778485829212727259-4064885\n"
                ),
                stderr="",
            )
            rebuild = subprocess.CompletedProcess(args=["python3"], returncode=0, stdout="", stderr="")
            observed_direct_variability_argv: list[str] = []

            def run_side_effect(*args, **kwargs):
                argv = args[0]
                if argv and argv[0] == "cargo":
                    return live_guard
                if argv and len(argv) > 1 and str(argv[1]).endswith("summarize_query_expand_direct_variability.py"):
                    observed_direct_variability_argv[:] = argv
                    write_json_target = pathlib.Path(argv[argv.index("--write-json") + 1])
                    direct_payload = {
                        "status": "qmd_order_changes_flip_direct_parity_against_stable_smart_query_order",
                        "run_count": 2,
                        "recommended_next_step": "Keep runtime fixed; reuse this summary first and only rerun if a genuinely new qmd branch shape appears.",
                        "summary": "status=qmd_order_changes_flip_direct_parity_against_stable_smart_query_order; exact_matches=1/2",
                        "reports": [{"bundle_label": "run-a"}, {"bundle_label": "run-b"}],
                    }
                    write_json_target.parent.mkdir(parents=True, exist_ok=True)
                    write_json_target.write_text(json.dumps(direct_payload) + "\n", encoding="utf-8")
                    return subprocess.CompletedProcess(
                        args=argv,
                        returncode=0,
                        stdout=json.dumps(direct_payload),
                        stderr="",
                    )
                write_stub_rebuilt_reports(output_prefix)
                return rebuild

            stdout_buffer = io.StringIO()
            with mock.patch.object(MODULE.subprocess, "run", side_effect=run_side_effect):
                argv = [
                    "refresh",
                    str(prior_family),
                    str(output_prefix),
                    "--rebuild-script",
                    str(rebuild_script),
                ]
                with mock.patch.object(MODULE.sys, "argv", argv):
                    with contextlib.redirect_stdout(stdout_buffer):
                        exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            self.assertNotIn(str(missing_saved_direct_summary), observed_direct_variability_argv)
            self.assertIn(str(run_a.parent), observed_direct_variability_argv)
            self.assertIn(str(run_b.parent), observed_direct_variability_argv)

            _, _, summary_path = MODULE.build_transcript_paths(output_prefix)
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            pair_json, family_json, reread_json = MODULE.build_report_paths(output_prefix)

            self.assertEqual(summary["direct_variability_inputs"], [str(run_a.parent), str(run_b.parent)])
            self.assertEqual(
                summary["direct_variability_inputs_source"],
                "prior_family_report.direct_variability_inputs_fallback_after_missing_direct_variability_summary_json",
            )
            self.assertEqual(summary["direct_variability_command"], observed_direct_variability_argv)
            self.assertIn(
                "direct_variability_inputs_source=prior_family_report.direct_variability_inputs_fallback_after_missing_direct_variability_summary_json",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                f"direct_variability_summary_json={MODULE.build_direct_variability_summary_json_path(output_prefix)}",
                stdout_buffer.getvalue(),
            )
            self.assertIn(
                f"direct_variability_command={json.dumps(observed_direct_variability_argv)}",
                stdout_buffer.getvalue(),
            )
            for report_path in (pair_json, family_json, reread_json):
                report = json.loads(report_path.read_text(encoding="utf-8"))
                self.assertEqual(report["direct_variability_inputs"], [str(run_a.parent), str(run_b.parent)])
                self.assertEqual(
                    report["direct_variability_inputs_source"],
                    "prior_family_report.direct_variability_inputs_fallback_after_missing_direct_variability_summary_json",
                )
                self.assertEqual(report["direct_variability_command"], observed_direct_variability_argv)

    def test_main_propagates_discovered_bundle_metadata_into_rebuilt_reports(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_family = root / "prior-family.json"
            prior_family.write_text(
                json.dumps(
                    {
                        "live_guard_command": MODULE.build_live_guard_command(
                            "query_expand_document_broader_query_shaped_corpus_candidate_limit_matches_live_qmd_order"
                        )
                    }
                ),
                encoding="utf-8",
            )
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            split_root = root / "query-expand-side-by-side"
            split_root.mkdir(parents=True)
            preexisting_bundle = split_root / "1778494525989976863-103736"
            preexisting_bundle.mkdir()
            output_prefix = root / "artifacts" / "sq-refresh"
            pair_json, family_json, reread_json = MODULE.build_report_paths(output_prefix)

            live_guard = subprocess.CompletedProcess(
                args=["cargo"],
                returncode=0,
                stdout="running 1 test\n.\n",
                stderr="",
            )
            rebuild = subprocess.CompletedProcess(args=["python3"], returncode=0, stdout="", stderr="")
            discovered_bundle = split_root / "1778494525989976863-103737"

            def run_side_effect(*args, **kwargs):
                call_index = run_side_effect.call_count
                run_side_effect.call_count += 1
                if call_index == 0:
                    discovered_bundle.mkdir()
                    return live_guard

                for path in (pair_json, family_json, reread_json):
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text('{"seed": true}\n', encoding="utf-8")
                return rebuild

            run_side_effect.call_count = 0

            with mock.patch.object(MODULE.subprocess, "run", side_effect=run_side_effect):
                with mock.patch.object(MODULE, "autodetect_qmd_dist_root", return_value=(None, None)):
                    argv = [
                        "refresh",
                        str(prior_family),
                        str(output_prefix),
                        "--rebuild-script",
                        str(rebuild_script),
                        "--split-root",
                        str(split_root),
                    ]
                    with mock.patch.object(MODULE.sys, "argv", argv):
                        exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)

            _, _, summary_path = MODULE.build_transcript_paths(output_prefix)
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(
                summary["test_name"],
                "query_expand_document_broader_query_shaped_corpus_candidate_limit_matches_live_qmd_order",
            )
            self.assertEqual(summary["test_name_source"], "prior_family_report.live_guard_command")

            for report_path in (pair_json, family_json, reread_json):
                report = json.loads(report_path.read_text(encoding="utf-8"))
                self.assertTrue(report["seed"])
                self.assertEqual(
                    report["live_guard_command"],
                    MODULE.build_live_guard_command(
                        "query_expand_document_broader_query_shaped_corpus_candidate_limit_matches_live_qmd_order"
                    ),
                )
                self.assertEqual(
                    report["live_guard_test_name"],
                    "query_expand_document_broader_query_shaped_corpus_candidate_limit_matches_live_qmd_order",
                )
                self.assertEqual(
                    report["live_guard_test_name_source"],
                    "prior_family_report.live_guard_command",
                )
                self.assertEqual(report["live_guard_status"], "passed")
                self.assertEqual(report["live_guard_exit_code"], 0)
                self.assertEqual(report["live_guard_bundle_label"], discovered_bundle.name)
                self.assertEqual(report["live_guard_bundle_path"], str(discovered_bundle.resolve()))
                self.assertEqual(report["bundle_discovery_method"], "split_root_scan")
                self.assertEqual(report["bundle_discovery_candidate_count"], 1)
                self.assertEqual(
                    report["bundle_discovery_candidates"],
                    [str(discovered_bundle.resolve())],
                )
                self.assertEqual(report["preexisting_split_bundle_count"], 1)
                self.assertEqual(
                    report["rebuild_command"],
                    [
                        MODULE.sys.executable,
                        str(rebuild_script),
                        discovered_bundle.name,
                        str(prior_family.resolve()),
                        str(output_prefix),
                        "--maintained-report-dir",
                        str(MODULE.DEFAULT_MAINTAINED_REPORT_DIR.expanduser().resolve()),
                        "--split-root",
                        str(split_root.resolve()),
                        "--selection-mode",
                        "require-command-capture-compatible",
                    ],
                )
                self.assertEqual(report["rebuild_status"], "passed")
                self.assertEqual(report["rebuild_exit_code"], 0)
                self.assertTrue(report["live_guard_stdout_path"].endswith("-live-guard.stdout.txt"))
                self.assertTrue(report["live_guard_stderr_path"].endswith("-live-guard.stderr.txt"))
                self.assertTrue(report["live_guard_summary_path"].endswith("-live-guard-summary.json"))

    def test_main_rebuilds_reports_after_failed_live_guard_when_bundle_is_present(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_family = root / "prior-family.json"
            prior_family.write_text("{}", encoding="utf-8")
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            output_prefix = root / "artifacts" / "sq-refresh"

            live_guard = subprocess.CompletedProcess(
                args=["cargo"],
                returncode=101,
                stdout=(
                    "running 1 test\n"
                    "replay-aware artifact bundle: /tmp/query-expand-side-by-side/1778485829212727259-4064885\n"
                ),
                stderr="qmd stderr\n",
            )
            rebuild = subprocess.CompletedProcess(args=["python3"], returncode=0, stdout="", stderr="")

            def run_side_effect(*args, **kwargs):
                call_index = run_side_effect.call_count
                run_side_effect.call_count += 1
                if call_index == 0:
                    return live_guard
                write_stub_rebuilt_reports(output_prefix)
                return rebuild

            run_side_effect.call_count = 0

            with mock.patch.object(MODULE.subprocess, "run", side_effect=run_side_effect) as run_mock:
                argv = [
                    "refresh",
                    str(prior_family),
                    str(output_prefix),
                    "--rebuild-script",
                    str(rebuild_script),
                ]
                with mock.patch.object(MODULE.sys, "argv", argv):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            self.assertEqual(run_mock.call_count, 2)

            stdout_path, stderr_path, summary_path = MODULE.build_transcript_paths(output_prefix)
            self.assertEqual(
                stdout_path.read_text(encoding="utf-8"),
                live_guard.stdout,
            )
            self.assertEqual(
                stderr_path.read_text(encoding="utf-8"),
                live_guard.stderr,
            )

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(summary["status"], "failed")
            self.assertEqual(summary["exit_code"], 101)
            self.assertTrue(summary["emitted_bundle_line_present"])
            self.assertEqual(summary["bundle_label"], "1778485829212727259-4064885")
            self.assertTrue(summary["pair_json"].endswith("sq-refresh-pair.json"))
            self.assertTrue(summary["family_json"].endswith("sq-refresh-family.json"))
            self.assertTrue(
                summary["current_code_reread_json"].endswith(
                    "sq-refresh-family-current-code-reread.json"
                )
            )

            for report_path in MODULE.build_report_paths(output_prefix):
                report = json.loads(report_path.read_text(encoding="utf-8"))
                self.assertEqual(
                    report["live_guard_command"],
                    MODULE.build_live_guard_command(MODULE.DEFAULT_TEST_NAME),
                )
                self.assertEqual(report["live_guard_status"], "failed")
                self.assertEqual(report["live_guard_exit_code"], 101)
                self.assertEqual(
                    report["live_guard_bundle_label"],
                    "1778485829212727259-4064885",
                )
                self.assertTrue(report["live_guard_emitted_bundle_line_present"])
                self.assertEqual(report["bundle_discovery_method"], "bundle_line_missing_path")
                self.assertEqual(report["bundle_discovery_candidate_count"], 0)
                self.assertEqual(report["bundle_discovery_candidates"], [])
                self.assertFalse(report["live_guard_emitted_bundle_matches_discovered_bundle"])
                self.assertEqual(report["rebuild_status"], "passed")
                self.assertEqual(report["rebuild_exit_code"], 0)
                self.assertTrue(report["rebuild_command"][0].endswith("python") or report["rebuild_command"][0].endswith("python3"))

    def test_main_raises_when_live_guard_emits_no_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_family = root / "prior-family.json"
            prior_family.write_text("{}", encoding="utf-8")
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            output_prefix = root / "artifacts" / "sq-refresh"

            live_guard = subprocess.CompletedProcess(
                args=["cargo"],
                returncode=101,
                stdout="running 1 test\n",
                stderr="error: test failed\n",
            )

            with mock.patch.object(MODULE.subprocess, "run", return_value=live_guard):
                argv = [
                    "refresh",
                    str(prior_family),
                    str(output_prefix),
                    "--rebuild-script",
                    str(rebuild_script),
                ]
                with mock.patch.object(MODULE.sys, "argv", argv):
                    with self.assertRaisesRegex(RuntimeError, "did not emit a replay-aware artifact bundle"):
                        MODULE.main()

            stdout_path, stderr_path, summary_path = MODULE.build_transcript_paths(output_prefix)
            self.assertEqual(stdout_path.read_text(encoding="utf-8"), live_guard.stdout)
            self.assertEqual(stderr_path.read_text(encoding="utf-8"), live_guard.stderr)
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertIsNone(summary["bundle_label"])
            self.assertEqual(summary["status"], "failed")

    def test_main_can_propagate_live_guard_failure_after_rebuild(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_family = root / "prior-family.json"
            prior_family.write_text("{}", encoding="utf-8")
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            output_prefix = root / "artifacts" / "sq-refresh"

            live_guard = subprocess.CompletedProcess(
                args=["cargo"],
                returncode=101,
                stdout=(
                    "replay-aware artifact bundle: /tmp/query-expand-side-by-side/1778485829212727259-4064885\n"
                ),
                stderr="",
            )
            rebuild = subprocess.CompletedProcess(args=["python3"], returncode=0, stdout="", stderr="")

            def run_side_effect(*args, **kwargs):
                call_index = run_side_effect.call_count
                run_side_effect.call_count += 1
                if call_index == 0:
                    return live_guard
                write_stub_rebuilt_reports(output_prefix)
                return rebuild

            run_side_effect.call_count = 0

            with mock.patch.object(MODULE.subprocess, "run", side_effect=run_side_effect):
                argv = [
                    "refresh",
                    str(prior_family),
                    str(output_prefix),
                    "--rebuild-script",
                    str(rebuild_script),
                    "--propagate-live-guard-failure",
                ]
                with mock.patch.object(MODULE.sys, "argv", argv):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 101)

    def test_main_discovers_only_new_bundle_from_split_root_after_green_live_guard(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_family = root / "prior-family.json"
            prior_family.write_text("{}", encoding="utf-8")
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            split_root = root / "query-expand-side-by-side"
            split_root.mkdir(parents=True)
            preexisting_bundle = split_root / "1778494525989976863-103736"
            preexisting_bundle.mkdir()
            output_prefix = root / "artifacts" / "sq-refresh"

            live_guard = subprocess.CompletedProcess(
                args=["cargo"],
                returncode=0,
                stdout="running 1 test\n.\n",
                stderr="",
            )
            rebuild = subprocess.CompletedProcess(args=["python3"], returncode=0, stdout="", stderr="")
            discovered_bundle = split_root / "1778494525989976863-103737"

            def run_side_effect(*args, **kwargs):
                call_index = run_side_effect.call_count
                run_side_effect.call_count += 1
                if call_index == 0:
                    os.utime(preexisting_bundle, None)
                    discovered_bundle.mkdir()
                    return live_guard
                write_stub_rebuilt_reports(output_prefix)
                return rebuild

            run_side_effect.call_count = 0

            with mock.patch.object(MODULE.subprocess, "run", side_effect=run_side_effect) as run_mock:
                argv = [
                    "refresh",
                    str(prior_family),
                    str(output_prefix),
                    "--rebuild-script",
                    str(rebuild_script),
                    "--split-root",
                    str(split_root),
                ]
                with mock.patch.object(MODULE.sys, "argv", argv):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            self.assertEqual(run_mock.call_count, 2)

            stdout_path, stderr_path, summary_path = MODULE.build_transcript_paths(output_prefix)
            self.assertEqual(stdout_path.read_text(encoding="utf-8"), live_guard.stdout)
            self.assertEqual(stderr_path.read_text(encoding="utf-8"), live_guard.stderr)

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(summary["status"], "passed")
            self.assertEqual(summary["exit_code"], 0)
            self.assertFalse(summary["emitted_bundle_line_present"])
            self.assertEqual(summary["bundle_label"], discovered_bundle.name)
            self.assertEqual(summary["bundle_path"], str(discovered_bundle.resolve()))
            self.assertEqual(summary["bundle_discovery_method"], "split_root_scan")
            self.assertEqual(summary["bundle_discovery_candidate_count"], 1)
            self.assertEqual(summary["bundle_discovery_candidates"], [str(discovered_bundle.resolve())])
            self.assertEqual(summary["preexisting_split_bundle_count"], 1)

    def test_main_discovers_only_new_bundle_from_split_root_after_failed_live_guard_without_bundle_line(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_family = root / "prior-family.json"
            prior_family.write_text("{}", encoding="utf-8")
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            split_root = root / "query-expand-side-by-side"
            split_root.mkdir(parents=True)
            preexisting_bundle = split_root / "1778494525989976863-103736"
            preexisting_bundle.mkdir()
            output_prefix = root / "artifacts" / "sq-refresh"

            live_guard = subprocess.CompletedProcess(
                args=["cargo"],
                returncode=101,
                stdout="running 1 test\n",
                stderr="error: test failed\n",
            )
            rebuild = subprocess.CompletedProcess(args=["python3"], returncode=0, stdout="", stderr="")
            discovered_bundle = split_root / "1778494525989976863-103737"

            def run_side_effect(*args, **kwargs):
                call_index = run_side_effect.call_count
                run_side_effect.call_count += 1
                if call_index == 0:
                    os.utime(preexisting_bundle, None)
                    discovered_bundle.mkdir()
                    return live_guard
                write_stub_rebuilt_reports(output_prefix)
                return rebuild

            run_side_effect.call_count = 0

            with mock.patch.object(MODULE.subprocess, "run", side_effect=run_side_effect) as run_mock:
                argv = [
                    "refresh",
                    str(prior_family),
                    str(output_prefix),
                    "--rebuild-script",
                    str(rebuild_script),
                    "--split-root",
                    str(split_root),
                ]
                with mock.patch.object(MODULE.sys, "argv", argv):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            self.assertEqual(run_mock.call_count, 2)

            stdout_path, stderr_path, summary_path = MODULE.build_transcript_paths(output_prefix)
            self.assertEqual(stdout_path.read_text(encoding="utf-8"), live_guard.stdout)
            self.assertEqual(stderr_path.read_text(encoding="utf-8"), live_guard.stderr)

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(summary["status"], "failed")
            self.assertEqual(summary["exit_code"], 101)
            self.assertFalse(summary["emitted_bundle_line_present"])
            self.assertEqual(summary["bundle_label"], discovered_bundle.name)
            self.assertEqual(summary["bundle_path"], str(discovered_bundle.resolve()))
            self.assertEqual(summary["bundle_discovery_method"], "split_root_scan")
            self.assertEqual(summary["bundle_discovery_candidate_count"], 1)
            self.assertEqual(summary["bundle_discovery_candidates"], [str(discovered_bundle.resolve())])
            self.assertEqual(summary["preexisting_split_bundle_count"], 1)

    def test_main_falls_back_to_new_split_bundle_when_emitted_bundle_path_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_family = root / "prior-family.json"
            prior_family.write_text("{}", encoding="utf-8")
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            split_root = root / "query-expand-side-by-side"
            split_root.mkdir(parents=True)
            output_prefix = root / "artifacts" / "sq-refresh"

            stale_bundle_label = "1778494525989976863-103700"
            stale_bundle_path = f"/tmp/query-expand-side-by-side/{stale_bundle_label}"
            discovered_bundle = split_root / "1778494525989976863-103737"

            live_guard = subprocess.CompletedProcess(
                args=["cargo"],
                returncode=101,
                stdout=(
                    f"replay-aware artifact bundle: {stale_bundle_path}\n"
                    "error: test failed\n"
                ),
                stderr="",
            )
            rebuild = subprocess.CompletedProcess(args=["python3"], returncode=0, stdout="", stderr="")

            def run_side_effect(*args, **kwargs):
                call_index = run_side_effect.call_count
                run_side_effect.call_count += 1
                if call_index == 0:
                    discovered_bundle.mkdir()
                    return live_guard
                write_stub_rebuilt_reports(output_prefix)
                return rebuild

            run_side_effect.call_count = 0

            with mock.patch.object(MODULE.subprocess, "run", side_effect=run_side_effect) as run_mock:
                argv = [
                    "refresh",
                    str(prior_family),
                    str(output_prefix),
                    "--rebuild-script",
                    str(rebuild_script),
                    "--split-root",
                    str(split_root),
                ]
                with mock.patch.object(MODULE.sys, "argv", argv):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            self.assertEqual(run_mock.call_count, 2)

            _, _, summary_path = MODULE.build_transcript_paths(output_prefix)
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(summary["status"], "failed")
            self.assertEqual(summary["exit_code"], 101)
            self.assertTrue(summary["emitted_bundle_line_present"])
            self.assertEqual(summary["bundle_label"], discovered_bundle.name)
            self.assertEqual(summary["bundle_path"], str(discovered_bundle.resolve()))
            self.assertEqual(summary["bundle_discovery_method"], "missing_emitted_bundle_path_split_root_scan")
            self.assertEqual(summary["bundle_discovery_candidate_count"], 1)
            self.assertEqual(summary["bundle_discovery_candidates"], [str(discovered_bundle.resolve())])
            self.assertEqual(summary["emitted_bundle_label"], stale_bundle_label)
            self.assertEqual(summary["emitted_bundle_path"], stale_bundle_path)
            self.assertFalse(summary["emitted_bundle_path_exists"])

            pair_json, family_json, reread_json = MODULE.build_report_paths(output_prefix)
            for report_path in (pair_json, family_json, reread_json):
                report = json.loads(report_path.read_text(encoding="utf-8"))
                self.assertEqual(report["live_guard_bundle_label"], discovered_bundle.name)
                self.assertEqual(report["live_guard_bundle_path"], str(discovered_bundle.resolve()))
                self.assertTrue(report["live_guard_emitted_bundle_line_present"])
                self.assertEqual(report["live_guard_emitted_bundle_label"], stale_bundle_label)
                self.assertEqual(report["live_guard_emitted_bundle_path"], stale_bundle_path)
                self.assertFalse(report["live_guard_emitted_bundle_path_exists"])
                self.assertFalse(report["live_guard_emitted_bundle_matches_discovered_bundle"])

    def test_main_falls_back_to_new_split_bundle_when_emitted_bundle_path_was_preexisting(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_family = root / "prior-family.json"
            prior_family.write_text("{}", encoding="utf-8")
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            split_root = root / "query-expand-side-by-side"
            split_root.mkdir(parents=True)
            output_prefix = root / "artifacts" / "sq-refresh"

            stale_bundle = split_root / "1778494525989976863-103700"
            stale_bundle.mkdir()
            discovered_bundle = split_root / "1778494525989976863-103737"

            live_guard = subprocess.CompletedProcess(
                args=["cargo"],
                returncode=0,
                stdout=(
                    f"replay-aware artifact bundle: {stale_bundle}\n"
                ),
                stderr="",
            )
            rebuild = subprocess.CompletedProcess(args=["python3"], returncode=0, stdout="", stderr="")

            def run_side_effect(*args, **kwargs):
                call_index = run_side_effect.call_count
                run_side_effect.call_count += 1
                if call_index == 0:
                    discovered_bundle.mkdir()
                    return live_guard
                write_stub_rebuilt_reports(output_prefix)
                return rebuild

            run_side_effect.call_count = 0

            with mock.patch.object(MODULE.subprocess, "run", side_effect=run_side_effect) as run_mock:
                argv = [
                    "refresh",
                    str(prior_family),
                    str(output_prefix),
                    "--rebuild-script",
                    str(rebuild_script),
                    "--split-root",
                    str(split_root),
                ]
                with mock.patch.object(MODULE.sys, "argv", argv):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            self.assertEqual(run_mock.call_count, 2)

            _, _, summary_path = MODULE.build_transcript_paths(output_prefix)
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(summary["status"], "passed")
            self.assertEqual(summary["exit_code"], 0)
            self.assertEqual(summary["bundle_label"], discovered_bundle.name)
            self.assertEqual(summary["bundle_path"], str(discovered_bundle.resolve()))
            self.assertEqual(
                summary["bundle_discovery_method"],
                "preexisting_emitted_bundle_path_split_root_scan",
            )
            self.assertTrue(summary["emitted_bundle_path_exists"])
            self.assertTrue(summary["emitted_bundle_was_preexisting"])
            self.assertFalse(summary["emitted_bundle_matches_discovered_bundle"])

            pair_json, family_json, reread_json = MODULE.build_report_paths(output_prefix)
            for report_path in (pair_json, family_json, reread_json):
                report = json.loads(report_path.read_text(encoding="utf-8"))
                self.assertEqual(report["live_guard_bundle_label"], discovered_bundle.name)
                self.assertEqual(report["live_guard_bundle_path"], str(discovered_bundle.resolve()))
                self.assertTrue(report["live_guard_emitted_bundle_path_exists"])
                self.assertTrue(report["live_guard_emitted_bundle_was_preexisting"])

    def test_main_raises_when_emitted_bundle_path_was_preexisting_and_no_new_split_bundle_appears(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_family = root / "prior-family.json"
            prior_family.write_text("{}", encoding="utf-8")
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            split_root = root / "query-expand-side-by-side"
            split_root.mkdir(parents=True)
            output_prefix = root / "artifacts" / "sq-refresh"

            stale_bundle = split_root / "1778494525989976863-103700"
            stale_bundle.mkdir()

            live_guard = subprocess.CompletedProcess(
                args=["cargo"],
                returncode=0,
                stdout=(
                    f"replay-aware artifact bundle: {stale_bundle}\n"
                ),
                stderr="",
            )

            with mock.patch.object(MODULE.subprocess, "run", return_value=live_guard) as run_mock:
                argv = [
                    "refresh",
                    str(prior_family),
                    str(output_prefix),
                    "--rebuild-script",
                    str(rebuild_script),
                    "--split-root",
                    str(split_root),
                ]
                with mock.patch.object(MODULE.sys, "argv", argv):
                    with self.assertRaisesRegex(RuntimeError, "emitted bundle path already existed before the rerun and no new split bundle appeared"):
                        MODULE.main()

            self.assertEqual(run_mock.call_count, 1)

            _, _, summary_path = MODULE.build_transcript_paths(output_prefix)
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertIsNone(summary["bundle_label"])
            self.assertIsNone(summary["bundle_path"])
            self.assertEqual(
                summary["bundle_discovery_method"],
                "preexisting_emitted_bundle_path_no_new_split_bundle",
            )
            self.assertTrue(summary["emitted_bundle_path_exists"])
            self.assertTrue(summary["emitted_bundle_was_preexisting"])

    def test_main_raises_when_emitted_bundle_path_is_missing_and_multiple_new_split_bundles_appear(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_family = root / "prior-family.json"
            prior_family.write_text("{}", encoding="utf-8")
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            split_root = root / "split-root"
            split_root.mkdir(parents=True)
            output_prefix = root / "artifacts" / "sq-refresh"

            stale_bundle_label = "1778494525989976863-103700"
            stale_bundle_path = f"/tmp/query-expand-side-by-side/{stale_bundle_label}"
            new_bundle_a = split_root / "1778494525989976863-103737"
            new_bundle_b = split_root / "1778494525989976863-103738"

            live_guard = subprocess.CompletedProcess(
                args=["cargo"],
                returncode=101,
                stdout=(
                    f"replay-aware artifact bundle: {stale_bundle_path}\n"
                    "error: test failed\n"
                ),
                stderr="",
            )

            def run_side_effect(*args, **kwargs):
                new_bundle_a.mkdir()
                new_bundle_b.mkdir()
                return live_guard

            with mock.patch.object(MODULE.subprocess, "run", side_effect=run_side_effect) as run_mock:
                argv = [
                    "refresh",
                    str(prior_family),
                    str(output_prefix),
                    "--rebuild-script",
                    str(rebuild_script),
                    "--split-root",
                    str(split_root),
                ]
                with mock.patch.object(MODULE.sys, "argv", argv):
                    with self.assertRaisesRegex(RuntimeError, "emitted a replay-aware artifact bundle line, but that emitted bundle path no longer exists and multiple new split bundles appeared"):
                        MODULE.main()

            self.assertEqual(run_mock.call_count, 1)

            _, _, summary_path = MODULE.build_transcript_paths(output_prefix)
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(summary["status"], "failed")
            self.assertEqual(summary["exit_code"], 101)
            self.assertTrue(summary["emitted_bundle_line_present"])
            self.assertIsNone(summary["bundle_label"])
            self.assertIsNone(summary["bundle_path"])
            self.assertEqual(
                summary["bundle_discovery_method"],
                "missing_emitted_bundle_path_ambiguous_split_root_scan",
            )
            self.assertEqual(summary["bundle_discovery_candidate_count"], 2)
            self.assertEqual(
                summary["bundle_discovery_candidates"],
                [str(new_bundle_a.resolve()), str(new_bundle_b.resolve())],
            )
            self.assertFalse(summary["emitted_bundle_matches_discovered_bundle"])

    def test_main_raises_when_emitted_bundle_line_conflicts_with_new_split_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_family = root / "prior-family.json"
            prior_family.write_text("{}", encoding="utf-8")
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            split_root = root / "query-expand-side-by-side"
            split_root.mkdir(parents=True)
            output_prefix = root / "artifacts" / "sq-refresh"

            emitted_bundle = root / "other-query-expand-side-by-side" / "1778494525989976863-103700"
            emitted_bundle.parent.mkdir(parents=True)
            emitted_bundle.mkdir()
            discovered_bundle = split_root / "1778494525989976863-103737"

            live_guard = subprocess.CompletedProcess(
                args=["cargo"],
                returncode=0,
                stdout=(
                    f"replay-aware artifact bundle: {emitted_bundle}\n"
                ),
                stderr="",
            )

            def run_side_effect(*args, **kwargs):
                if run_side_effect.call_count == 0:
                    discovered_bundle.mkdir()
                run_side_effect.call_count += 1
                return live_guard

            run_side_effect.call_count = 0

            with mock.patch.object(MODULE.subprocess, "run", side_effect=run_side_effect) as run_mock:
                argv = [
                    "refresh",
                    str(prior_family),
                    str(output_prefix),
                    "--rebuild-script",
                    str(rebuild_script),
                    "--split-root",
                    str(split_root),
                ]
                with mock.patch.object(MODULE.sys, "argv", argv):
                    with self.assertRaisesRegex(RuntimeError, "emitted a replay-aware artifact bundle line, but split_root recorded a different newly created split bundle"):
                        MODULE.main()

            self.assertEqual(run_mock.call_count, 1)

            _, _, summary_path = MODULE.build_transcript_paths(output_prefix)
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(summary["status"], "passed")
            self.assertEqual(summary["exit_code"], 0)
            self.assertIsNone(summary["bundle_label"])
            self.assertIsNone(summary["bundle_path"])
            self.assertEqual(
                summary["bundle_discovery_method"],
                "conflicting_emitted_bundle_line_split_root_scan",
            )
            self.assertEqual(summary["bundle_discovery_candidates"], [str(discovered_bundle.resolve())])
            self.assertFalse(summary["emitted_bundle_matches_discovered_bundle"])

    def test_main_records_when_emitted_bundle_line_matches_single_new_split_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_family = root / "prior-family.json"
            prior_family.write_text("{}", encoding="utf-8")
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            split_root = root / "query-expand-side-by-side"
            split_root.mkdir(parents=True)
            output_prefix = root / "artifacts" / "sq-refresh"

            bundle_label = "1778494525989976863-103737"
            bundle_dir = split_root / bundle_label
            live_guard = subprocess.CompletedProcess(
                args=["cargo"],
                returncode=0,
                stdout=(
                    f"replay-aware artifact bundle: {bundle_dir}\n"
                ),
                stderr="",
            )
            rebuild = subprocess.CompletedProcess(args=["python3"], returncode=0, stdout="", stderr="")

            def run_side_effect(*args, **kwargs):
                call_index = run_side_effect.call_count
                run_side_effect.call_count += 1
                if call_index == 0:
                    bundle_dir.mkdir()
                    return live_guard
                write_stub_rebuilt_reports(output_prefix)
                return rebuild

            run_side_effect.call_count = 0

            with mock.patch.object(MODULE.subprocess, "run", side_effect=run_side_effect) as run_mock:
                argv = [
                    "refresh",
                    str(prior_family),
                    str(output_prefix),
                    "--rebuild-script",
                    str(rebuild_script),
                    "--split-root",
                    str(split_root),
                ]
                with mock.patch.object(MODULE.sys, "argv", argv):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            self.assertEqual(run_mock.call_count, 2)

            _, _, summary_path = MODULE.build_transcript_paths(output_prefix)
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(summary["status"], "passed")
            self.assertEqual(summary["exit_code"], 0)
            self.assertEqual(summary["bundle_label"], bundle_label)
            self.assertEqual(summary["bundle_path"], str(bundle_dir.resolve()))
            self.assertEqual(summary["bundle_discovery_method"], "bundle_line_and_split_root_match")
            self.assertEqual(summary["bundle_discovery_candidates"], [str(bundle_dir.resolve())])
            self.assertTrue(summary["emitted_bundle_matches_discovered_bundle"])

    def test_main_raises_when_green_live_guard_creates_multiple_new_split_bundles_without_bundle_line(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_family = root / "prior-family.json"
            prior_family.write_text("{}", encoding="utf-8")
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            split_root = root / "query-expand-side-by-side"
            split_root.mkdir(parents=True)
            output_prefix = root / "artifacts" / "sq-refresh"

            live_guard = subprocess.CompletedProcess(
                args=["cargo"],
                returncode=0,
                stdout="running 1 test\n.\n",
                stderr="",
            )
            new_bundle_a = split_root / "1778494525989976863-103737"
            new_bundle_b = split_root / "1778494525989976863-103738"

            def run_side_effect(*args, **kwargs):
                new_bundle_a.mkdir()
                new_bundle_b.mkdir()
                return live_guard

            with mock.patch.object(MODULE.subprocess, "run", side_effect=run_side_effect):
                argv = [
                    "refresh",
                    str(prior_family),
                    str(output_prefix),
                    "--rebuild-script",
                    str(rebuild_script),
                    "--split-root",
                    str(split_root),
                ]
                with mock.patch.object(MODULE.sys, "argv", argv):
                    with self.assertRaisesRegex(RuntimeError, "did not emit a replay-aware artifact bundle line and created multiple new split bundles"):
                        MODULE.main()

            stdout_path, stderr_path, summary_path = MODULE.build_transcript_paths(output_prefix)
            self.assertEqual(stdout_path.read_text(encoding="utf-8"), live_guard.stdout)
            self.assertEqual(stderr_path.read_text(encoding="utf-8"), live_guard.stderr)

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(summary["status"], "passed")
            self.assertEqual(summary["exit_code"], 0)
            self.assertIsNone(summary["bundle_label"])
            self.assertEqual(summary["bundle_discovery_method"], "ambiguous_split_root_scan")
            self.assertEqual(summary["bundle_discovery_candidate_count"], 2)
            self.assertEqual(
                summary["bundle_discovery_candidates"],
                [str(new_bundle_a.resolve()), str(new_bundle_b.resolve())],
            )

    def test_main_writes_summary_before_raising_when_rebuild_fails(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_family = root / "prior-family.json"
            prior_family.write_text("{}", encoding="utf-8")
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            output_prefix = root / "artifacts" / "sq-refresh"

            live_guard = subprocess.CompletedProcess(
                args=["cargo"],
                returncode=101,
                stdout=(
                    "replay-aware artifact bundle: /tmp/query-expand-side-by-side/1778485829212727259-4064885\n"
                ),
                stderr="qmd stderr\n",
            )
            rebuild = subprocess.CompletedProcess(args=["python3"], returncode=23, stdout="", stderr="")

            with mock.patch.object(MODULE.subprocess, "run", side_effect=[live_guard, rebuild]):
                argv = [
                    "refresh",
                    str(prior_family),
                    str(output_prefix),
                    "--rebuild-script",
                    str(rebuild_script),
                ]
                with mock.patch.object(MODULE.sys, "argv", argv):
                    with self.assertRaises(subprocess.CalledProcessError) as raised:
                        MODULE.main()

            self.assertEqual(raised.exception.returncode, 23)
            stdout_path, stderr_path, summary_path = MODULE.build_transcript_paths(output_prefix)
            self.assertEqual(stdout_path.read_text(encoding="utf-8"), live_guard.stdout)
            self.assertEqual(stderr_path.read_text(encoding="utf-8"), live_guard.stderr)

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(summary["status"], "failed")
            self.assertEqual(summary["exit_code"], 101)
            self.assertEqual(summary["bundle_label"], "1778485829212727259-4064885")
            self.assertEqual(summary["rebuild_exit_code"], 23)
            self.assertEqual(summary["rebuild_status"], "failed")
            self.assertTrue(summary["pair_json"].endswith("sq-refresh-pair.json"))
            self.assertTrue(summary["family_json"].endswith("sq-refresh-family.json"))
            self.assertTrue(
                summary["current_code_reread_json"].endswith(
                    "sq-refresh-family-current-code-reread.json"
                )
            )


if __name__ == "__main__":
    unittest.main()
