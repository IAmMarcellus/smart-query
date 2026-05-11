#!/usr/bin/env python3
import argparse
import pathlib
import subprocess
import sys
from typing import Sequence


DEFAULT_MAINTAINED_REPORT_DIR = pathlib.Path(
    "target/probe-artifacts/query-expand-broader/20260424T065009Z-67964"
)
DEFAULT_SPLIT_ROOT = pathlib.Path("target/probe-artifacts/query-expand-side-by-side")


def resolve_bundle_dir(anchor: str, split_root: pathlib.Path) -> pathlib.Path:
    anchor_path = pathlib.Path(anchor)
    if anchor_path.exists():
        return anchor_path.resolve()

    candidate = (split_root / anchor).resolve()
    if candidate.exists():
        return candidate

    raise FileNotFoundError(
        f"could not resolve anchor bundle '{anchor}' as an existing path or under {split_root}"
    )


def build_output_paths(output_prefix: pathlib.Path) -> tuple[pathlib.Path, pathlib.Path, pathlib.Path]:
    prefix = output_prefix.expanduser()
    parent = prefix.parent
    stem = prefix.name
    return (
        parent / f"{stem}-pair.json",
        parent / f"{stem}-family.json",
        parent / f"{stem}-family-current-code-reread.json",
    )


def run_command(argv: Sequence[str]) -> None:
    print("+", " ".join(argv))
    subprocess.run(argv, check=True)


def selection_flag(selection_mode: str) -> list[str]:
    if selection_mode == "required-layout":
        return []
    if selection_mode == "prefer-command-capture-compatible":
        return ["--prefer-command-capture-compatible"]
    if selection_mode == "require-command-capture-compatible":
        return ["--require-command-capture-compatible"]
    raise ValueError(f"unsupported selection mode: {selection_mode}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Rebuild the broader query-expand pair/family/current-code-reread reports from one authoritative split bundle anchor."
        )
    )
    parser.add_argument(
        "anchor_bundle",
        help="split bundle label or full split bundle directory path to treat as the authoritative anchor",
    )
    parser.add_argument(
        "prior_family_report_json",
        type=pathlib.Path,
        help="prior family summary JSON to compare the rebuilt family against",
    )
    parser.add_argument(
        "output_prefix",
        type=pathlib.Path,
        help=(
            "prefix for generated reports; writes <prefix>-pair.json, <prefix>-family.json, and <prefix>-family-current-code-reread.json"
        ),
    )
    parser.add_argument(
        "--maintained-report-dir",
        type=pathlib.Path,
        default=DEFAULT_MAINTAINED_REPORT_DIR,
        help=f"maintained broader probe report directory (default: {DEFAULT_MAINTAINED_REPORT_DIR})",
    )
    parser.add_argument(
        "--split-root",
        type=pathlib.Path,
        default=DEFAULT_SPLIT_ROOT,
        help=f"split bundle root directory (default: {DEFAULT_SPLIT_ROOT})",
    )
    parser.add_argument(
        "--selection-mode",
        choices=(
            "required-layout",
            "prefer-command-capture-compatible",
            "require-command-capture-compatible",
        ),
        default="require-command-capture-compatible",
        help="bundle family selection mode for the family and current-code reread reports",
    )
    parser.add_argument(
        "--qmd-dist-root",
        type=pathlib.Path,
        help="optional local qmd dist root to pass through to the compare helper",
    )
    args = parser.parse_args()

    script_dir = pathlib.Path(__file__).resolve().parent
    compare_script = script_dir / "compare_query_expand_broader_artifacts.py"
    maintained_report_dir = args.maintained_report_dir.resolve()
    split_root = args.split_root.resolve()
    prior_family_report_json = args.prior_family_report_json.resolve()
    bundle_dir = resolve_bundle_dir(args.anchor_bundle, split_root)
    pair_json, family_json, reread_json = build_output_paths(args.output_prefix)

    if not compare_script.exists():
        raise FileNotFoundError(f"missing compare helper: {compare_script}")
    if not maintained_report_dir.exists():
        raise FileNotFoundError(f"missing maintained report dir: {maintained_report_dir}")
    if not split_root.exists():
        raise FileNotFoundError(f"missing split root dir: {split_root}")
    if not prior_family_report_json.exists():
        raise FileNotFoundError(f"missing prior family report json: {prior_family_report_json}")
    if not bundle_dir.exists():
        raise FileNotFoundError(f"missing split bundle dir: {bundle_dir}")

    pair_json.parent.mkdir(parents=True, exist_ok=True)
    family_json.parent.mkdir(parents=True, exist_ok=True)
    reread_json.parent.mkdir(parents=True, exist_ok=True)

    passthrough_qmd_args = []
    if args.qmd_dist_root is not None:
        passthrough_qmd_args = ["--qmd-dist-root", str(args.qmd_dist_root.resolve())]

    mode_args = selection_flag(args.selection_mode)
    base = [sys.executable, str(compare_script), "--json"]

    run_command(
        [
            *base,
            "--write-json",
            str(pair_json),
            *passthrough_qmd_args,
            str(maintained_report_dir),
            str(bundle_dir),
        ]
    )
    run_command(
        [
            *base,
            "--write-json",
            str(family_json),
            *passthrough_qmd_args,
            "--prior-family-report-json",
            str(prior_family_report_json),
            *mode_args,
            str(maintained_report_dir),
            str(split_root),
        ]
    )
    run_command(
        [
            *base,
            "--write-json",
            str(reread_json),
            *passthrough_qmd_args,
            "--prior-family-report-json",
            str(family_json),
            "--reuse-prior-selected-bundle-dirs",
            *mode_args,
            str(maintained_report_dir),
            str(split_root),
        ]
    )

    print(f"pair_json={pair_json}")
    print(f"family_json={family_json}")
    print(f"current_code_reread_json={reread_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
