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
        qmd_prelude: list[str] | None = None,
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
            "qmd_expansion_prelude": qmd_prelude or ["expand: retrieval"],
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
                "qmd_expansion_prelude": ["expand: retrieval", "lex: definition of retrieval in data"],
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
                "qmd_expansion_prelude": ["expand: retrieval", "lex: definition of retrieval"],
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
            summary["smart_query_replay_vec_only_matches_qmd_default_count"],
            1,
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


if __name__ == "__main__":
    unittest.main()
