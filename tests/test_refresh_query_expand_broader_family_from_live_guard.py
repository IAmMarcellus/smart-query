import importlib.util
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


class ExtractBundleLabelTests(unittest.TestCase):
    def test_extracts_latest_bundle_label_from_stdout_or_stderr(self) -> None:
        stdout = "replay-aware artifact bundle: /tmp/query-expand-side-by-side/111-old\n"
        stderr = "replay-aware artifact bundle: /tmp/query-expand-side-by-side/222-new\n"

        self.assertEqual(MODULE.extract_bundle_label(stdout, stderr), "222-new")
        self.assertEqual(
            MODULE.extract_bundle_path(stdout, stderr),
            "/tmp/query-expand-side-by-side/222-new",
        )


class ResolveHelperTests(unittest.TestCase):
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

    def test_resolve_qmd_dist_root_raises_when_prior_family_path_is_missing(self) -> None:
        missing_root = pathlib.Path("/tmp/nonexistent-qmd-dist-root-for-refresh-helper")
        with self.assertRaisesRegex(FileNotFoundError, "prior family report recorded qmd_dist_root"):
            MODULE.resolve_qmd_dist_root(
                None,
                prior_family_report={"qmd_dist_root": str(missing_root)},
            )


class MainFlowTests(unittest.TestCase):
    def test_main_reuses_prior_family_selection_mode_and_qmd_dist_root_when_flags_are_omitted(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            qmd_dist_root = root / "qmd-dist"
            qmd_dist_root.mkdir()
            prior_family = root / "prior-family.json"
            prior_family.write_text(
                json.dumps(
                    {
                        "requested_selection_mode": "prefer-command-capture-compatible",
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
                        str(MODULE.DEFAULT_MAINTAINED_REPORT_DIR.expanduser()),
                        "--split-root",
                        str(MODULE.DEFAULT_SPLIT_ROOT.expanduser().resolve()),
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

    def test_main_propagates_discovered_bundle_metadata_into_rebuilt_reports(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_family = root / "prior-family.json"
            prior_family.write_text("{}", encoding="utf-8")
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            split_root = root / "split-root"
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

            for report_path in (pair_json, family_json, reread_json):
                report = json.loads(report_path.read_text(encoding="utf-8"))
                self.assertTrue(report["seed"])
                self.assertEqual(
                    report["live_guard_command"],
                    MODULE.build_live_guard_command(MODULE.DEFAULT_TEST_NAME),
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
                        str(MODULE.DEFAULT_MAINTAINED_REPORT_DIR.expanduser()),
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
                self.assertEqual(report["bundle_discovery_method"], "bundle_line")
                self.assertEqual(report["bundle_discovery_candidate_count"], 0)
                self.assertEqual(report["bundle_discovery_candidates"], [])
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
            split_root = root / "split-root"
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
            split_root = root / "split-root"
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
            self.assertEqual(summary["bundle_label"], discovered_bundle.name)
            self.assertEqual(summary["bundle_path"], str(discovered_bundle.resolve()))
            self.assertEqual(summary["bundle_discovery_method"], "split_root_scan")
            self.assertEqual(summary["bundle_discovery_candidate_count"], 1)
            self.assertEqual(summary["bundle_discovery_candidates"], [str(discovered_bundle.resolve())])
            self.assertEqual(summary["preexisting_split_bundle_count"], 1)

    def test_main_raises_when_green_live_guard_creates_multiple_new_split_bundles_without_bundle_line(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_family = root / "prior-family.json"
            prior_family.write_text("{}", encoding="utf-8")
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            split_root = root / "split-root"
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
