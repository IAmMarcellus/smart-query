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
    / "summarize_query_expand_replay_sensitivity.py"
)
SPEC = importlib.util.spec_from_file_location(
    "summarize_query_expand_replay_sensitivity", MODULE_PATH
)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


class SummarizeQueryExpandReplaySensitivityTests(unittest.TestCase):
    def write_json_payload(self, root: pathlib.Path, name: str, payload: dict[str, object]) -> pathlib.Path:
        path = root / f"{name}.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def write_pair_report(self, root: pathlib.Path, name: str, payload: dict[str, object]) -> pathlib.Path:
        return self.write_json_payload(root, name, payload)

    def make_pair_report(
        self,
        *,
        bundle_label: str,
        query_signature: list[str],
        qmd_replay: list[str],
        smart_query_replay: list[str],
        smart_query_replay_lex_only: list[str],
        smart_query_replay_vec_only: list[str],
        replay_divergence: str = "none",
        replay_lex_only_divergence: str = "none",
        replay_vec_only_divergence: str = "none",
        replay_head_witness_summary: str = "head witness",
    ) -> dict[str, object]:
        return {
            "split_bundle_dir": f"/tmp/{bundle_label}",
            "split": {
                "query_document_source": "qmd-state-typed-plan",
                "query_document_signature": query_signature,
                "revealed_typed_query_signature": [
                    "lex:definition+retrieval",
                    "vec:definition+importance+retrieval",
                ],
            },
            "local_qmd_replay_order": qmd_replay,
            "local_smart_query_replay_order": smart_query_replay,
            "local_smart_query_replay_lex_only_order": smart_query_replay_lex_only,
            "local_smart_query_replay_vec_only_order": smart_query_replay_vec_only,
            "replay_vs_smart_query_replay_first_divergence": replay_divergence,
            "replay_vs_smart_query_replay_lex_only_first_divergence": replay_lex_only_divergence,
            "replay_vs_smart_query_replay_vec_only_first_divergence": replay_vec_only_divergence,
            "replay_vs_smart_query_replay_shared_prefix_length": 0,
            "replay_vs_smart_query_replay_lex_only_shared_prefix_length": 0,
            "replay_vs_smart_query_replay_vec_only_shared_prefix_length": 0,
            "replay_head_witness_status": "qmd_replay_head_present_but_not_first_across_replay_branches",
            "replay_head_witness_summary": replay_head_witness_summary,
        }

    def test_compare_pair_summaries_flags_qmd_only_top_three_shift(self) -> None:
        active = {
            "bundle_label": "1780078678729209623-3959418",
            "qmd_replay_top_three": ["epsilon.md", "beta.md", "zeta.md"],
            "smart_query_replay_top_three": ["beta.md", "epsilon.md", "zeta.md"],
            "smart_query_replay_lex_only_top_three": ["beta.md", "epsilon.md", "zeta.md"],
            "smart_query_replay_vec_only_top_three": ["zeta.md", "beta.md", "epsilon.md"],
        }
        frozen = {
            "bundle_label": "1777543646516152741-4033114",
            "qmd_replay_top_three": ["beta.md", "epsilon.md", "zeta.md"],
            "smart_query_replay_top_three": ["beta.md", "epsilon.md", "zeta.md"],
            "smart_query_replay_lex_only_top_three": ["beta.md", "epsilon.md", "zeta.md"],
            "smart_query_replay_vec_only_top_three": ["zeta.md", "beta.md", "epsilon.md"],
        }

        comparison = MODULE.compare_pair_summaries(active, frozen)

        self.assertEqual(
            comparison["status"],
            "qmd_changes_top_three_while_smart_query_branches_stay_fixed",
        )
        self.assertEqual(comparison["qmd_replay_relation"], "changed")
        self.assertEqual(comparison["smart_query_replay_relation"], "same")
        self.assertEqual(comparison["smart_query_replay_lex_only_relation"], "same")
        self.assertEqual(comparison["smart_query_replay_vec_only_relation"], "same")
        self.assertIn("active epsilon.md,beta.md,zeta.md", comparison["summary"])

    def test_summarize_pair_report_extracts_bundle_and_top_three(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            report_path = self.write_pair_report(
                root,
                "active",
                self.make_pair_report(
                    bundle_label="1780078678729209623-3959418",
                    query_signature=[
                        "lex:definition+retrieval",
                        "vec:definition+importance+retrieval",
                        "hyde:retrieval+data+speculative",
                    ],
                    qmd_replay=["epsilon.md", "beta.md", "zeta.md", "delta.md"],
                    smart_query_replay=["beta.md", "epsilon.md", "zeta.md", "alpha.md"],
                    smart_query_replay_lex_only=["beta.md", "epsilon.md", "zeta.md", "alpha.md"],
                    smart_query_replay_vec_only=["zeta.md", "beta.md", "epsilon.md", "alpha.md"],
                    replay_divergence="#1: epsilon.md != beta.md",
                    replay_lex_only_divergence="#1: epsilon.md != beta.md",
                    replay_vec_only_divergence="#1: epsilon.md != zeta.md",
                ),
            )

            summary = MODULE.summarize_pair_report(report_path)

        self.assertEqual(summary["bundle_label"], "1780078678729209623-3959418")
        self.assertEqual(
            summary["query_document_signature"],
            [
                "lex:definition+retrieval",
                "vec:definition+importance+retrieval",
                "hyde:retrieval+data+speculative",
            ],
        )
        self.assertEqual(summary["qmd_replay_top_three"], ["epsilon.md", "beta.md", "zeta.md"])
        self.assertEqual(
            summary["smart_query_replay_vec_only_top_three"],
            ["zeta.md", "beta.md", "epsilon.md"],
        )
        self.assertEqual(summary["replay_divergence"], "#1: epsilon.md != beta.md")

    def test_main_can_resolve_inputs_from_annotated_report_json(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            active_path = self.write_pair_report(
                root,
                "active",
                self.make_pair_report(
                    bundle_label="1780078678729209623-3959418",
                    query_signature=[
                        "lex:definition+retrieval",
                        "vec:definition+importance+retrieval",
                        "hyde:retrieval+data+speculative",
                    ],
                    qmd_replay=["epsilon.md", "beta.md", "zeta.md"],
                    smart_query_replay=["beta.md", "epsilon.md", "zeta.md"],
                    smart_query_replay_lex_only=["beta.md", "epsilon.md", "zeta.md"],
                    smart_query_replay_vec_only=["zeta.md", "beta.md", "epsilon.md"],
                ),
            )
            frozen_path = self.write_pair_report(
                root,
                "frozen",
                self.make_pair_report(
                    bundle_label="1777543646516152741-4033114",
                    query_signature=[
                        "lex:definition+retrieval",
                        "vec:definition+importance+retrieval",
                        "hyde:definition+importance+retrieval+speculative",
                    ],
                    qmd_replay=["beta.md", "epsilon.md", "zeta.md"],
                    smart_query_replay=["beta.md", "epsilon.md", "zeta.md"],
                    smart_query_replay_lex_only=["beta.md", "epsilon.md", "zeta.md"],
                    smart_query_replay_vec_only=["zeta.md", "beta.md", "epsilon.md"],
                ),
            )
            report_path = self.write_json_payload(
                root,
                "family-refresh-summary",
                {
                    "pair_report_json": str(active_path),
                    "frozen_pair_report_json": str(frozen_path),
                    "frozen_pair_report_json_source": "prior_family_report.frozen_pair_report_json",
                },
            )

            stdout = io.StringIO()
            with mock.patch(
                "sys.argv",
                [
                    str(MODULE_PATH),
                    "--report-json",
                    str(report_path),
                    "--json",
                ],
            ):
                with contextlib.redirect_stdout(stdout):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            rendered = json.loads(stdout.getvalue())
            self.assertEqual(
                rendered["status"],
                "qmd_changes_top_three_while_smart_query_branches_stay_fixed",
            )
            self.assertEqual(
                rendered["active"]["pair_report_json"],
                str(active_path.resolve()),
            )
            self.assertEqual(
                rendered["frozen"]["pair_report_json"],
                str(frozen_path.resolve()),
            )

    def test_main_reuses_embedded_comparison_from_report_json(self) -> None:
        comparison = {
            "active": {
                "bundle_label": "1780078678729209623-3959418",
                "qmd_replay_top_three": ["epsilon.md", "beta.md", "zeta.md"],
                "smart_query_replay_top_three": ["beta.md", "epsilon.md", "zeta.md"],
                "smart_query_replay_lex_only_top_three": ["beta.md", "epsilon.md", "zeta.md"],
                "smart_query_replay_vec_only_top_three": ["zeta.md", "beta.md", "epsilon.md"],
            },
            "frozen": {
                "bundle_label": "1777543646516152741-4033114",
                "qmd_replay_top_three": ["beta.md", "epsilon.md", "zeta.md"],
                "smart_query_replay_top_three": ["beta.md", "epsilon.md", "zeta.md"],
                "smart_query_replay_lex_only_top_three": ["beta.md", "epsilon.md", "zeta.md"],
                "smart_query_replay_vec_only_top_three": ["zeta.md", "beta.md", "epsilon.md"],
            },
            "qmd_replay_relation": "changed",
            "smart_query_replay_relation": "same",
            "smart_query_replay_lex_only_relation": "same",
            "smart_query_replay_vec_only_relation": "same",
            "status": "qmd_changes_top_three_while_smart_query_branches_stay_fixed",
            "summary": "embedded comparison",
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            report_path = self.write_json_payload(
                root,
                "annotated-family-report",
                {"active_vs_frozen_replay_sensitivity": comparison},
            )

            stdout = io.StringIO()
            with mock.patch(
                "sys.argv",
                [
                    str(MODULE_PATH),
                    "--report-json",
                    str(report_path),
                    "--json",
                ],
            ):
                with contextlib.redirect_stdout(stdout):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            rendered = json.loads(stdout.getvalue())
            self.assertEqual(rendered, comparison)

    def test_main_writes_json_summary(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            active_path = self.write_pair_report(
                root,
                "active",
                self.make_pair_report(
                    bundle_label="1780078678729209623-3959418",
                    query_signature=[
                        "lex:definition+retrieval",
                        "vec:definition+importance+retrieval",
                        "hyde:retrieval+data+speculative",
                    ],
                    qmd_replay=["epsilon.md", "beta.md", "zeta.md"],
                    smart_query_replay=["beta.md", "epsilon.md", "zeta.md"],
                    smart_query_replay_lex_only=["beta.md", "epsilon.md", "zeta.md"],
                    smart_query_replay_vec_only=["zeta.md", "beta.md", "epsilon.md"],
                ),
            )
            frozen_path = self.write_pair_report(
                root,
                "frozen",
                self.make_pair_report(
                    bundle_label="1777543646516152741-4033114",
                    query_signature=[
                        "lex:definition+retrieval",
                        "vec:definition+importance+retrieval",
                        "hyde:definition+importance+retrieval+speculative",
                    ],
                    qmd_replay=["beta.md", "epsilon.md", "zeta.md"],
                    smart_query_replay=["beta.md", "epsilon.md", "zeta.md"],
                    smart_query_replay_lex_only=["beta.md", "epsilon.md", "zeta.md"],
                    smart_query_replay_vec_only=["zeta.md", "beta.md", "epsilon.md"],
                ),
            )
            output_path = root / "summary.json"

            stdout = io.StringIO()
            with mock.patch(
                "sys.argv",
                [
                    str(MODULE_PATH),
                    str(active_path),
                    str(frozen_path),
                    "--json",
                    "--write-json",
                    str(output_path),
                ],
            ):
                with contextlib.redirect_stdout(stdout):
                    exit_code = MODULE.main()

            self.assertEqual(exit_code, 0)
            rendered = json.loads(stdout.getvalue())
            written = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(rendered["status"], written["status"])
            self.assertEqual(
                written["status"],
                "qmd_changes_top_three_while_smart_query_branches_stay_fixed",
            )
            self.assertEqual(
                written["active"]["qmd_replay_top_three"],
                ["epsilon.md", "beta.md", "zeta.md"],
            )


if __name__ == "__main__":
    unittest.main()
