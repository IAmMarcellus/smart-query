import importlib.util
import pathlib
import unittest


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


class SemanticCommandContextTests(unittest.TestCase):
    class _DummySnapshot:
        def __init__(self, *, models_target: str | None = None) -> None:
            self._models_target = models_target

        def canonicalize_text(self, text: str) -> str:
            return text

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

    def test_semantic_command_context_note_mentions_normalized_non_path_diff(self) -> None:
        note = MODULE.semantic_command_context_note(["qmd_env.shared_models_source"])
        self.assertIn("qmd_env.shared_models_source", note)
        self.assertIn("capture noise", note)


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


class RenderHumanReportTests(unittest.TestCase):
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
                },
                "family_summary": {
                    "split_reset_order_matches_any_maintained_run": True,
                    "split_reset_typed_plan_signature_matches_any_maintained_run": False,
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

        self.assertIn("maintained cache-reset order families: reset-order-family-1 [run-2]: epsilon.md, beta.md", rendered)
        self.assertIn("cache-reset exact maintained order match present: yes", rendered)
        self.assertIn("cache-reset exact maintained typed-plan-signature match present: no", rendered)
        self.assertIn(
            "cache-reset family note: the split reset order now matches a maintained reset family, but the split reset typed-plan signature is still its own family.",
            rendered,
        )


if __name__ == "__main__":
    unittest.main()
