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


class ExtractBundleLabelTests(unittest.TestCase):
    def test_extracts_latest_bundle_label_from_stdout_or_stderr(self) -> None:
        stdout = "replay-aware artifact bundle: /tmp/query-expand-side-by-side/111-old\n"
        stderr = "replay-aware artifact bundle: /tmp/query-expand-side-by-side/222-new\n"

        self.assertEqual(MODULE.extract_bundle_label(stdout, stderr), "222-new")
        self.assertEqual(
            MODULE.extract_bundle_path(stdout, stderr),
            "/tmp/query-expand-side-by-side/222-new",
        )


class MainFlowTests(unittest.TestCase):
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

            with mock.patch.object(MODULE.subprocess, "run", side_effect=[live_guard, rebuild]) as run_mock:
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

            with mock.patch.object(MODULE.subprocess, "run", side_effect=[live_guard, rebuild]):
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

    def test_main_discovers_new_bundle_from_split_root_after_green_live_guard(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            prior_family = root / "prior-family.json"
            prior_family.write_text("{}", encoding="utf-8")
            rebuild_script = root / "rebuild.py"
            rebuild_script.write_text("# stub\n", encoding="utf-8")
            split_root = root / "split-root"
            split_root.mkdir(parents=True)
            newest_bundle = split_root / "1778494525989976863-103737"
            newest_bundle.mkdir()
            os.utime(newest_bundle, (200.0, 200.0))
            output_prefix = root / "artifacts" / "sq-refresh"

            live_guard = subprocess.CompletedProcess(
                args=["cargo"],
                returncode=0,
                stdout="running 1 test\n.\n",
                stderr="",
            )
            rebuild = subprocess.CompletedProcess(args=["python3"], returncode=0, stdout="", stderr="")

            with mock.patch.object(MODULE.subprocess, "run", side_effect=[live_guard, rebuild]) as run_mock:
                argv = [
                    "refresh",
                    str(prior_family),
                    str(output_prefix),
                    "--rebuild-script",
                    str(rebuild_script),
                    "--split-root",
                    str(split_root),
                ]
                with mock.patch.object(MODULE.time, "time", return_value=100.0):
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
            self.assertEqual(summary["bundle_label"], newest_bundle.name)
            self.assertEqual(summary["bundle_path"], str(newest_bundle.resolve()))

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
