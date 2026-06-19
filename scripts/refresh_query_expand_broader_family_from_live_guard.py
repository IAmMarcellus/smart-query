#!/usr/bin/env python3
import argparse
import datetime
import functools
import json
import os
import pathlib
import re
import shlex
import subprocess
import sys
from typing import Iterator, Sequence


DEFAULT_TEST_NAME = (
    "query_expand_document_broader_query_shaped_corpus_matches_live_qmd_order_and_hit_set"
)
DEFAULT_SELECTION_MODE = "require-command-capture-compatible"
DEFAULT_MAINTAINED_REPORT_DIR = pathlib.Path(
    "target/probe-artifacts/query-expand-broader/20260424T065009Z-67964"
)
DEFAULT_SPLIT_ROOT = pathlib.Path("target/probe-artifacts/query-expand-side-by-side")
REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
PRIOR_FAMILY_RECOVERY_SEARCH_PATHS = (
    REPO_ROOT / "docs" / "TODO_PRIORITIZED.md",
    REPO_ROOT / "docs" / "STATUS.md",
    REPO_ROOT / "docs" / "PIPELINE_RUN.md",
    REPO_ROOT / "docs" / "BUGS_AND_ISSUES.md",
    REPO_ROOT / "logs" / "WORKLOG.md",
    REPO_ROOT / "logs" / "TESTING_LOG.md",
)
DEFAULT_PRIOR_FAMILY_RECOVERY_SEARCH_PATHS = PRIOR_FAMILY_RECOVERY_SEARCH_PATHS
PRIOR_FAMILY_RECOVERY_DYNAMIC_SEARCH_ROOTS = (pathlib.Path("/tmp"),)
PRIOR_FAMILY_RECOVERY_DYNAMIC_SEARCH_GLOBS = (
    "sq-*-summary.json",
    "sq-*-pair.json",
    "sq-*-family.json",
    "sq-*-family-current-code-reread.json",
    "sq-*-first-manual-intervention.json",
    "sq-*.first-manual-intervention.json",
    "sq-*-recovery.md",
    "sq-*-reconstruction.sh",
)
PRIOR_FAMILY_RECOVERY_DYNAMIC_SEARCH_MAX_PATHS = 128
RECOVERY_ARTIFACT_REFERENCE_FIELD_NAMES = (
    "summary_json_path",
    "live_guard_summary_path",
    "reconstruction_script_path",
    "recovery_document_path",
    "prior_family_recovery_document_path",
    "prior_family_recovery_reconstruction_script_path",
    "prior_family_recovery_reconstruction_first_manual_intervention_summary_path",
)
RECOVERY_REBUILD_HELPER = "scripts/rebuild_query_expand_broader_family_reports.py"
RECOVERY_REFRESH_HELPER = "scripts/refresh_query_expand_broader_family_from_live_guard.py"
RECOVERY_COMMAND_ARGUMENT_OFFSETS = {
    RECOVERY_REBUILD_HELPER: {"prior_family_report_json": 2, "output_prefix": 3},
    RECOVERY_REFRESH_HELPER: {"prior_family_report_json": 1, "output_prefix": 2},
}
BUNDLE_LINE_RE = re.compile(
    r"replay-aware artifact bundle:\s*(?P<bundle_path>\S*query-expand-side-by-side/(?P<bundle_label>[^/\s]+))"
)
BUNDLE_LABEL_ONLY_RE = re.compile(r"\b\d{16,20}-\d+\b")
SQ_TIMESTAMP_TOKEN_RE = re.compile(r"sq-(?P<timestamp>\d{8}T\d{4}Z)-")
BUCKET_LABELS = {
    "default_order": "default order",
    "replay_order": "replay order",
    "after_reset_order": "after-reset order",
    "query_two": "query-#2",
    "later_query_drift": "later-query drift",
}
REPLAY_SENSITIVITY_ORDER_FIELD_SPECS = (
    ("qmd_replay", "local_qmd_replay_order", "replay_order"),
    ("smart_query_replay", "local_smart_query_replay_order", "smart_query_replay_order"),
    (
        "smart_query_replay_lex_only",
        "local_smart_query_replay_lex_only_order",
        "smart_query_replay_lex_only_order",
    ),
    (
        "smart_query_replay_vec_only",
        "local_smart_query_replay_vec_only_order",
        "smart_query_replay_vec_only_order",
    ),
)


def build_live_guard_command(test_name: str) -> list[str]:
    return [
        "cargo",
        "test",
        "-q",
        "-p",
        "smart-query-cli",
        "--test",
        "qmd_side_by_side",
        "--",
        "--ignored",
        "--exact",
        test_name,
        "--nocapture",
    ]


def extract_live_guard_test_name(command: object) -> str | None:
    if not isinstance(command, (list, tuple)):
        return None

    normalized_command = [str(part) for part in command]
    try:
        exact_index = normalized_command.index("--exact")
    except ValueError:
        return None

    if exact_index + 1 >= len(normalized_command):
        return None

    test_name = normalized_command[exact_index + 1].strip()
    return test_name or None


def build_transcript_paths(output_prefix: pathlib.Path) -> tuple[pathlib.Path, pathlib.Path, pathlib.Path]:
    prefix = output_prefix.expanduser()
    parent = prefix.parent
    stem = prefix.name
    return (
        parent / f"{stem}-live-guard.stdout.txt",
        parent / f"{stem}-live-guard.stderr.txt",
        parent / f"{stem}-live-guard-summary.json",
    )


def build_report_paths(output_prefix: pathlib.Path) -> tuple[pathlib.Path, pathlib.Path, pathlib.Path]:
    prefix = output_prefix.expanduser()
    parent = prefix.parent
    stem = prefix.name
    return (
        parent / f"{stem}-pair.json",
        parent / f"{stem}-family.json",
        parent / f"{stem}-family-current-code-reread.json",
    )


def build_active_vs_frozen_replay_sensitivity_json_path(output_prefix: pathlib.Path) -> pathlib.Path:
    prefix = output_prefix.expanduser()
    return prefix.parent / f"{prefix.name}-active-vs-frozen-replay-sensitivity.json"


def build_direct_variability_summary_json_path(output_prefix: pathlib.Path) -> pathlib.Path:
    prefix = output_prefix.expanduser()
    return prefix.parent / f"{prefix.name}-direct-variability-summary.json"


def resolve_existing_frozen_pair_report_json(
    report_payload: object,
    *,
    source_prefix: str,
) -> tuple[pathlib.Path | None, str | None]:
    if not isinstance(report_payload, dict):
        return None, None
    frozen_pair_report_json = report_payload.get("frozen_pair_report_json")
    if not isinstance(frozen_pair_report_json, str) or not frozen_pair_report_json.strip():
        return None, None
    candidate = pathlib.Path(frozen_pair_report_json).expanduser()
    if not candidate.exists():
        return None, None
    return candidate.resolve(), f"{source_prefix}.frozen_pair_report_json"


def run_command(argv: Sequence[str], *, capture_output: bool) -> subprocess.CompletedProcess[str]:
    print("+", " ".join(str(arg) for arg in argv))
    return subprocess.run(
        list(argv),
        check=False,
        capture_output=capture_output,
        text=True,
    )


def write_transcript(path: pathlib.Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def load_json_object(path: pathlib.Path) -> dict[str, object]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected top-level object in json file {path}")
    return payload


def write_json_object(path: pathlib.Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


DIRECT_VARIABILITY_PAYLOAD_PASSTHROUGH_EXCLUDED_KEYS = {
    "summary",
    "latest_run_effect",
    "qmd_vs_stable_smart_query_default_relation",
}

DIRECT_VARIABILITY_LATEST_RUN_EFFECT_FIELD_MAP = {
    "latest_run_bundle_label": "bundle_label",
    "latest_run_default_exact_match": "default_exact_match",
    "latest_run_qmd_order": "qmd_order",
    "latest_run_smart_query_order": "smart_query_order",
    "latest_run_qmd_replay_order": "qmd_replay_order",
    "latest_run_smart_query_replay_order": "smart_query_replay_order",
    "latest_run_smart_query_replay_lex_only_order": "smart_query_replay_lex_only_order",
    "latest_run_smart_query_replay_vec_only_order": "smart_query_replay_vec_only_order",
    "latest_run_qmd_after_llm_cache_reset_order": "qmd_after_llm_cache_reset_order",
    "latest_run_smart_query_after_llm_cache_reset_order": "smart_query_after_llm_cache_reset_order",
    "latest_run_qmd_expansion_prelude": "qmd_expansion_prelude",
    "latest_run_smart_query_expansion_prelude": "smart_query_expansion_prelude",
    "latest_run_qmd_default_variant_seen_before_latest_run": "qmd_default_variant_seen_before_latest_run",
    "latest_run_smart_query_default_variant_seen_before_latest_run": "smart_query_default_variant_seen_before_latest_run",
    "latest_run_default_pair_seen_before_latest_run": "default_pair_seen_before_latest_run",
    "latest_run_qmd_replay_matches_qmd_default": "qmd_replay_matches_qmd_default",
    "latest_run_qmd_after_llm_cache_reset_matches_qmd_default": "qmd_after_llm_cache_reset_matches_qmd_default",
    "latest_run_smart_query_after_llm_cache_reset_matches_qmd_default": "smart_query_after_llm_cache_reset_matches_qmd_default",
    "latest_run_smart_query_replay_matches_qmd_default": "smart_query_replay_matches_qmd_default",
    "latest_run_smart_query_replay_lex_only_matches_qmd_default": "smart_query_replay_lex_only_matches_qmd_default",
    "latest_run_smart_query_replay_vec_only_matches_qmd_default": "smart_query_replay_vec_only_matches_qmd_default",
    "latest_run_qmd_replay_variant_seen_before_latest_run": "qmd_replay_variant_seen_before_latest_run",
    "latest_run_qmd_after_llm_cache_reset_variant_seen_before_latest_run": "qmd_after_llm_cache_reset_variant_seen_before_latest_run",
    "latest_run_smart_query_after_llm_cache_reset_variant_seen_before_latest_run": "smart_query_after_llm_cache_reset_variant_seen_before_latest_run",
    "latest_run_smart_query_replay_variant_seen_before_latest_run": "smart_query_replay_variant_seen_before_latest_run",
    "latest_run_smart_query_replay_lex_only_variant_seen_before_latest_run": "smart_query_replay_lex_only_variant_seen_before_latest_run",
    "latest_run_smart_query_replay_vec_only_variant_seen_before_latest_run": "smart_query_replay_vec_only_variant_seen_before_latest_run",
    "latest_run_qmd_replay_match_increases_qmd_default_count": "qmd_replay_match_increases_qmd_default_count",
    "latest_run_qmd_after_llm_cache_reset_match_increases_qmd_default_count": "qmd_after_llm_cache_reset_match_increases_qmd_default_count",
    "latest_run_smart_query_after_llm_cache_reset_match_increases_qmd_default_count": "smart_query_after_llm_cache_reset_match_increases_qmd_default_count",
    "latest_run_smart_query_replay_match_increases_qmd_default_count": "smart_query_replay_match_increases_qmd_default_count",
    "latest_run_smart_query_replay_lex_only_match_increases_qmd_default_count": "smart_query_replay_lex_only_match_increases_qmd_default_count",
    "latest_run_smart_query_replay_vec_only_match_increases_qmd_default_count": "smart_query_replay_vec_only_match_increases_qmd_default_count",
    "latest_run_classification": "classification",
    "latest_run_discussion_value": "discussion_value",
}


def copy_missing_direct_variability_fields(
    destination: dict[str, object],
    source: dict[str, object],
) -> None:
    for key, value in source.items():
        if not key.startswith("direct_variability_"):
            continue
        if key in destination or value is None:
            continue
        destination[key] = value


def copy_missing_direct_variability_payload_fields(
    summary: dict[str, object],
    payload: dict[str, object],
) -> None:
    for key, value in payload.items():
        if key in DIRECT_VARIABILITY_PAYLOAD_PASSTHROUGH_EXCLUDED_KEYS or value is None:
            continue
        summary.setdefault(f"direct_variability_{key}", value)


def collect_direct_variability_report_source_summary_inputs(
    report: dict[str, object],
) -> list[str]:
    ordered_inputs: list[str] = []
    seen_inputs: set[str] = set()

    for raw_value in report.get("source_summary_inputs") or []:
        normalized_value = str(raw_value).strip()
        if not normalized_value or normalized_value in seen_inputs:
            continue
        ordered_inputs.append(normalized_value)
        seen_inputs.add(normalized_value)

    source_summary_input = str(report.get("source_summary_input") or "").strip()
    if source_summary_input and source_summary_input not in seen_inputs:
        ordered_inputs.append(source_summary_input)
        seen_inputs.add(source_summary_input)

    return ordered_inputs


def normalize_nonempty_string_list(raw_values: object) -> list[str]:
    if not isinstance(raw_values, list):
        return []

    normalized_values: list[str] = []
    seen_values: set[str] = set()
    for raw_value in raw_values:
        normalized_value = str(raw_value).strip()
        if not normalized_value or normalized_value in seen_values:
            continue
        normalized_values.append(normalized_value)
        seen_values.add(normalized_value)
    return normalized_values


def has_meaningful_direct_variability_latest_run_value(raw_value: object) -> bool:
    if raw_value is None:
        return False
    if isinstance(raw_value, str):
        return bool(raw_value.strip())
    if isinstance(raw_value, list):
        for item in raw_value:
            if isinstance(item, str):
                if item.strip():
                    return True
            elif item is not None:
                return True
        return False
    return True


def backfill_direct_variability_latest_run_payload_field(
    payload: dict[str, object],
    field_name: str,
    fallback_value: object,
) -> None:
    if has_meaningful_direct_variability_latest_run_value(payload.get(field_name)):
        return
    if not has_meaningful_direct_variability_latest_run_value(fallback_value):
        return
    if isinstance(fallback_value, list):
        payload[field_name] = list(fallback_value)
        return
    payload[field_name] = fallback_value


def backfill_direct_variability_payload_metadata(
    payload: dict[str, object],
) -> dict[str, object]:
    reports = payload.get("reports")
    if not isinstance(reports, list):
        return payload

    normalized_reports = [report for report in reports if isinstance(report, dict)]
    if not normalized_reports:
        return payload

    report_source_kind_counts: dict[str, int] = {}
    ordered_report_source_kinds: list[str] = []
    saved_summary_inputs: list[str] = []
    saved_summary_input_seen: set[str] = set()
    bundle_label_counts: dict[str, int] = {}
    ordered_bundle_labels: list[str] = []

    for report in normalized_reports:
        report_source_kind = str(report.get("report_source_kind") or "").strip()
        if report_source_kind:
            if report_source_kind not in report_source_kind_counts:
                ordered_report_source_kinds.append(report_source_kind)
            report_source_kind_counts[report_source_kind] = (
                report_source_kind_counts.get(report_source_kind, 0) + 1
            )

        for source_summary_input in collect_direct_variability_report_source_summary_inputs(report):
            if source_summary_input in saved_summary_input_seen:
                continue
            saved_summary_input_seen.add(source_summary_input)
            saved_summary_inputs.append(source_summary_input)

        bundle_label = str(report.get("bundle_label") or "").strip()
        if not bundle_label:
            continue
        if bundle_label not in bundle_label_counts:
            ordered_bundle_labels.append(bundle_label)
        bundle_label_counts[bundle_label] = bundle_label_counts.get(bundle_label, 0) + 1

    derived_report_source_kind_counts = [
        {
            "report_source_kind": report_source_kind,
            "count": report_source_kind_counts[report_source_kind],
        }
        for report_source_kind in ordered_report_source_kinds
    ]
    derived_bundle_label_counts = [
        {"bundle_label": bundle_label, "count": bundle_label_counts[bundle_label]}
        for bundle_label in ordered_bundle_labels
    ]
    derived_repeated_bundle_labels = [
        bundle_label
        for bundle_label in ordered_bundle_labels
        if bundle_label_counts[bundle_label] > 1
    ]

    if ordered_report_source_kinds and (
        payload.get("report_source_kinds") is None
        or (
            isinstance(payload.get("report_source_kinds"), list)
            and not payload.get("report_source_kinds")
        )
    ):
        payload["report_source_kinds"] = ordered_report_source_kinds
    if derived_report_source_kind_counts and (
        payload.get("report_source_kind_counts") is None
        or (
            isinstance(payload.get("report_source_kind_counts"), list)
            and not payload.get("report_source_kind_counts")
        )
    ):
        payload["report_source_kind_counts"] = derived_report_source_kind_counts
    if payload.get("saved_summary_inputs") is None or (
        isinstance(payload.get("saved_summary_inputs"), list)
        and not payload.get("saved_summary_inputs")
        and saved_summary_inputs
    ):
        payload["saved_summary_inputs"] = saved_summary_inputs
    if payload.get("saved_summary_input_count") is None or (
        not payload.get("saved_summary_input_count") and saved_summary_inputs
    ):
        payload["saved_summary_input_count"] = len(saved_summary_inputs)
    if payload.get("unique_bundle_label_count") is None or (
        payload.get("unique_bundle_label_count") == 0 and ordered_bundle_labels
    ):
        payload["unique_bundle_label_count"] = len(ordered_bundle_labels)
    if payload.get("bundle_label_counts") is None or (
        isinstance(payload.get("bundle_label_counts"), list)
        and not payload.get("bundle_label_counts")
        and derived_bundle_label_counts
    ):
        payload["bundle_label_counts"] = derived_bundle_label_counts
    if payload.get("repeated_bundle_labels") is None or (
        isinstance(payload.get("repeated_bundle_labels"), list)
        and not payload.get("repeated_bundle_labels")
        and derived_repeated_bundle_labels
    ):
        payload["repeated_bundle_labels"] = derived_repeated_bundle_labels

    latest_run_effect = payload.get("latest_run_effect")
    if not isinstance(latest_run_effect, dict):
        latest_run_effect = {}

    latest_run_reports: list[dict[str, object]] = []
    latest_run_report: dict[str, object] | None = None
    latest_run_bundle_label = str(
        payload.get("latest_run_bundle_label") or latest_run_effect.get("bundle_label") or ""
    ).strip()
    if latest_run_bundle_label:
        latest_run_reports = [
            report
            for report in normalized_reports
            if str(report.get("bundle_label") or "").strip() == latest_run_bundle_label
        ]
        if latest_run_reports:
            latest_run_report = latest_run_reports[-1]
    if latest_run_report is None:
        latest_run_report = normalized_reports[-1]
    if not latest_run_reports:
        latest_run_reports = [latest_run_report]

    backfill_direct_variability_latest_run_payload_field(
        payload,
        "latest_run_bundle_label",
        str(latest_run_report.get("bundle_label") or "").strip()
        or latest_run_effect.get("bundle_label"),
    )
    for payload_field_name, effect_field_name in DIRECT_VARIABILITY_LATEST_RUN_EFFECT_FIELD_MAP.items():
        if payload_field_name == "latest_run_bundle_label":
            continue
        backfill_direct_variability_latest_run_payload_field(
            payload,
            payload_field_name,
            latest_run_effect.get(effect_field_name),
        )

    latest_run_source_summary_inputs = normalize_nonempty_string_list(
        payload.get("latest_run_source_summary_inputs")
    )
    if latest_run_source_summary_inputs:
        payload["latest_run_source_summary_inputs"] = latest_run_source_summary_inputs
    else:
        inferred_inputs: list[str] = []
        seen_inputs: set[str] = set()
        for report in latest_run_reports:
            for source_summary_input in collect_direct_variability_report_source_summary_inputs(
                report
            ):
                if source_summary_input in seen_inputs:
                    continue
                seen_inputs.add(source_summary_input)
                inferred_inputs.append(source_summary_input)
        latest_run_source_summary_input = str(
            payload.get("latest_run_source_summary_input")
            or latest_run_report.get("source_summary_input")
            or ""
        ).strip()
        if latest_run_source_summary_input and latest_run_source_summary_input not in inferred_inputs:
            inferred_inputs.append(latest_run_source_summary_input)
        payload["latest_run_source_summary_inputs"] = inferred_inputs

    if not str(payload.get("latest_run_report_source_kind") or "").strip():
        latest_run_report_source_kind = str(latest_run_report.get("report_source_kind") or "").strip()
        if latest_run_report_source_kind:
            payload["latest_run_report_source_kind"] = latest_run_report_source_kind

    if not str(payload.get("latest_run_source_summary_input") or "").strip():
        latest_report_source_summary_inputs = normalize_nonempty_string_list(
            payload.get("latest_run_source_summary_inputs")
        )
        if latest_report_source_summary_inputs:
            payload["latest_run_source_summary_input"] = latest_report_source_summary_inputs[0]

    return payload


def infer_report_output_prefix(report_json_path: pathlib.Path) -> pathlib.Path:
    report_path = report_json_path.expanduser()
    name = report_path.name
    for suffix in ("-family-current-code-reread.json", "-family.json", "-pair.json"):
        if name.endswith(suffix):
            return report_path.with_name(name[: -len(suffix)])
    if report_path.suffix:
        return report_path.with_suffix("")
    return report_path


def extract_backtick_commands(line: str) -> list[str]:
    return [match.group(1).strip() for match in re.finditer(r"`([^`]+)`", line)]


SUMMARY_RECORDED_COMMAND_LIST_FIELDS = (
    "recorded_recovery_commands",
    "prior_family_recovery_commands",
    "prior_family_recovery_reconstruction_commands",
    "prior_family_recovery_reconstruction_executable_commands",
    "prior_family_recovery_reconstruction_auto_runnable_commands",
    "prior_family_recovery_reconstruction_first_manual_intervention_executable_commands",
    "prior_family_recovery_blocked_report_recorded_recovery_commands",
)
SUMMARY_RECORDED_COMMAND_RECORD_PATH_FIELDS = (
    "search_path",
    "source_path",
)
SUMMARY_RECORDED_STEP_HANDOFF_FIELDS = (
    "prior_family_recovery_reconstruction_first_manual_intervention_step_handoffs",
)
FIRST_MANUAL_INTERVENTION_COMMAND_LIST_FIELDS = (
    "commands",
    "executable_commands",
    "prior_family_recovery_reconstruction_first_manual_intervention_executable_commands",
)
FIRST_MANUAL_INTERVENTION_STEP_HANDOFF_FIELDS = (
    "step_handoffs",
    "prior_family_recovery_reconstruction_first_manual_intervention_step_handoffs",
)
LEADING_COMMENTED_COMMAND_PREFIX_RE = re.compile(r"^(?:#\s+)+")
SHELL_ASSIGNMENT_PREFIX_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
COMMAND_TEXT_PREFIX_HINTS = (
    "python ",
    "python3 ",
    "cargo ",
    "bash ",
    "sh ",
    "node ",
    "bun ",
    "uv ",
    "pytest ",
    "py.test ",
    "openclaw ",
    "./",
    "scripts/",
)
COMMAND_TEXT_SUBSTRING_HINTS = (
    RECOVERY_REFRESH_HELPER,
    RECOVERY_REBUILD_HELPER,
    "python3 -m ",
    "python -m ",
    "cargo test",
)


def looks_like_shell_command_text(command: str) -> bool:
    normalized_command = command.strip()
    if not normalized_command:
        return False
    if SHELL_ASSIGNMENT_PREFIX_RE.match(normalized_command):
        return True
    if normalized_command.startswith(COMMAND_TEXT_PREFIX_HINTS):
        return True
    return any(hint in normalized_command for hint in COMMAND_TEXT_SUBSTRING_HINTS)


def normalize_recovery_command_text(command: object) -> str | None:
    if not isinstance(command, str):
        return None

    normalized_command = command.strip()
    if not normalized_command:
        return None

    if normalized_command.startswith("#"):
        uncommented_command = LEADING_COMMENTED_COMMAND_PREFIX_RE.sub("", normalized_command)
        normalized_uncommented_command = uncommented_command.strip()
        if normalized_uncommented_command and looks_like_shell_command_text(
            normalized_uncommented_command
        ):
            return normalized_uncommented_command
        return None

    return normalized_command


def append_normalized_command(
    commands: list[str],
    seen_commands: set[str],
    command: object,
) -> None:
    normalized_command = normalize_recovery_command_text(command)
    if not normalized_command or normalized_command in seen_commands:
        return
    seen_commands.add(normalized_command)
    commands.append(normalized_command)


def iter_step_handoff_command_strings(step_handoffs: object) -> list[str]:
    commands: list[str] = []
    seen_commands: set[str] = set()

    if not isinstance(step_handoffs, list):
        return commands

    for step_handoff in step_handoffs:
        if not isinstance(step_handoff, dict):
            continue
        append_normalized_command(commands, seen_commands, step_handoff.get("command"))

    return commands


def resolve_referenced_recovery_artifact_path(
    raw_path: object,
    *,
    relative_to: pathlib.Path,
) -> pathlib.Path | None:
    if not isinstance(raw_path, str):
        return None
    normalized_path = raw_path.strip()
    if not normalized_path:
        return None

    candidate_path = pathlib.Path(normalized_path).expanduser()
    if not candidate_path.is_absolute():
        candidate_path = (relative_to / candidate_path).resolve(strict=False)
    else:
        candidate_path = candidate_path.resolve(strict=False)
    return candidate_path


def normalize_recorded_recovery_command_record(
    record: object,
    *,
    relative_to: pathlib.Path,
) -> dict[str, str] | None:
    if not isinstance(record, dict):
        return None

    command = normalize_recovery_command_text(record.get("command"))
    if not command:
        return None

    normalized_record: dict[str, str] = {"command": command}

    for field_name in ("helper_name", "source", "bundle_label"):
        field_value = record.get(field_name)
        if isinstance(field_value, str) and field_value.strip():
            normalized_record[field_name] = field_value.strip()

    for field_name in (
        "prior_family_report_json",
        "output_prefix",
        "target_family_report_json",
        *SUMMARY_RECORDED_COMMAND_RECORD_PATH_FIELDS,
    ):
        resolved_path = resolve_referenced_recovery_artifact_path(
            record.get(field_name),
            relative_to=relative_to,
        )
        if resolved_path is not None:
            normalized_record[field_name] = str(resolved_path)

    return normalized_record


def extract_recorded_recovery_command_details(command: str) -> dict[str, str] | None:
    normalized_command = normalize_recovery_command_text(command)
    if not normalized_command:
        return None

    try:
        argv = shlex.split(normalized_command)
    except ValueError:
        return None

    for index, token in enumerate(argv):
        helper_token = token.strip()
        for helper_name, offsets in RECOVERY_COMMAND_ARGUMENT_OFFSETS.items():
            if helper_token != helper_name and not helper_token.endswith(f"/{helper_name}"):
                continue

            prior_family_index = index + offsets["prior_family_report_json"]
            output_prefix_index = index + offsets["output_prefix"]
            if prior_family_index >= len(argv) or output_prefix_index >= len(argv):
                continue

            prior_family_token = argv[prior_family_index].strip()
            output_prefix_token = argv[output_prefix_index].strip()
            if not prior_family_token.endswith(".json"):
                continue
            if not output_prefix_token or output_prefix_token.startswith("-") or output_prefix_token == "&&":
                continue

            prior_family_report_json = (
                pathlib.Path(prior_family_token).expanduser().resolve(strict=False)
            )
            output_prefix = pathlib.Path(output_prefix_token).expanduser().resolve(strict=False)
            command_details = {
                "helper_name": helper_name,
                "prior_family_report_json": str(prior_family_report_json),
                "output_prefix": str(output_prefix),
            }
            if helper_name == RECOVERY_REBUILD_HELPER:
                bundle_label_index = index + 1
                if bundle_label_index < len(argv):
                    bundle_label = argv[bundle_label_index].strip()
                    if BUNDLE_LABEL_ONLY_RE.fullmatch(bundle_label):
                        command_details["bundle_label"] = bundle_label
            return command_details

    return None


def extract_sq_timestamp_token(path_like: pathlib.Path | str) -> str | None:
    match = SQ_TIMESTAMP_TOKEN_RE.search(pathlib.Path(path_like).name)
    if match is None:
        return None
    return match.group("timestamp")


def strip_sq_timestamp_prefix(path_like: pathlib.Path | str) -> str:
    name = pathlib.Path(path_like).name
    match = SQ_TIMESTAMP_TOKEN_RE.match(name)
    if match is None:
        return name
    return name[match.end() :]


def bundle_mtime_timestamp_token(bundle_dir: pathlib.Path) -> str:
    return datetime.datetime.fromtimestamp(bundle_dir.stat().st_mtime, tz=datetime.timezone.utc).strftime(
        "%Y%m%dT%H%MZ"
    )


def iter_prior_family_recovery_search_paths(
    search_paths: Sequence[pathlib.Path] | None = None,
) -> tuple[pathlib.Path, ...]:
    if search_paths is not None:
        return tuple(pathlib.Path(path) for path in search_paths)

    resolved_search_paths: list[pathlib.Path] = []
    seen_paths: set[str] = set()

    def append_search_path(path: pathlib.Path) -> None:
        resolved_path = pathlib.Path(path).expanduser().resolve(strict=False)
        path_key = str(resolved_path)
        if path_key in seen_paths:
            return
        seen_paths.add(path_key)
        resolved_search_paths.append(resolved_path)

    for search_path in PRIOR_FAMILY_RECOVERY_SEARCH_PATHS:
        append_search_path(search_path)

    if PRIOR_FAMILY_RECOVERY_SEARCH_PATHS is not DEFAULT_PRIOR_FAMILY_RECOVERY_SEARCH_PATHS:
        return tuple(resolved_search_paths)

    dynamic_candidates: list[tuple[float, int, pathlib.Path]] = []
    dynamic_candidate_index = 0
    for search_root in PRIOR_FAMILY_RECOVERY_DYNAMIC_SEARCH_ROOTS:
        resolved_root = pathlib.Path(search_root).expanduser().resolve(strict=False)
        if not resolved_root.exists():
            continue
        for search_glob in PRIOR_FAMILY_RECOVERY_DYNAMIC_SEARCH_GLOBS:
            for candidate_path in resolved_root.glob(search_glob):
                if not candidate_path.is_file():
                    continue
                try:
                    candidate_mtime = candidate_path.stat().st_mtime
                except OSError:
                    continue
                dynamic_candidates.append((candidate_mtime, dynamic_candidate_index, candidate_path))
                dynamic_candidate_index += 1

    dynamic_candidates.sort(key=lambda item: (-item[0], item[1]))
    for _, _, candidate_path in dynamic_candidates[: max(0, PRIOR_FAMILY_RECOVERY_DYNAMIC_SEARCH_MAX_PATHS)]:
        append_search_path(candidate_path)

    return tuple(resolved_search_paths)


def iter_summary_json_recorded_command_strings(payload: object) -> list[str]:
    commands: list[str] = []
    seen_commands: set[str] = set()

    def append_command(command: str) -> None:
        append_normalized_command(commands, seen_commands, command)

    def visit(node: object) -> None:
        if isinstance(node, dict):
            source = node.get("source")
            command = node.get("command")
            if source == "recorded" and isinstance(command, str):
                append_command(command)
            for field_name in SUMMARY_RECORDED_COMMAND_LIST_FIELDS:
                recorded_recovery_commands = node.get(field_name)
                if not isinstance(recorded_recovery_commands, list):
                    continue
                for recorded_command in recorded_recovery_commands:
                    if isinstance(recorded_command, str):
                        append_command(recorded_command)
            for field_name in SUMMARY_RECORDED_STEP_HANDOFF_FIELDS:
                for step_handoff_command in iter_step_handoff_command_strings(node.get(field_name)):
                    append_command(step_handoff_command)
            dependency_chain_lines = node.get("dependency_chain_lines")
            if isinstance(dependency_chain_lines, list):
                for chain_line in dependency_chain_lines:
                    if not isinstance(chain_line, str):
                        continue
                    for backtick_command in extract_backtick_commands(chain_line):
                        append_command(backtick_command)
            for value in node.values():
                visit(value)
            return
        if isinstance(node, list):
            for value in node:
                visit(value)

    visit(payload)
    return commands


def iter_first_manual_intervention_command_strings(payload: object) -> list[str]:
    if not isinstance(payload, dict):
        return []

    commands: list[str] = []
    seen_commands: set[str] = set()

    def append_command(command: object) -> None:
        append_normalized_command(commands, seen_commands, command)

    def is_first_manual_intervention_payload(node: object) -> bool:
        if not isinstance(node, dict):
            return False

        has_manual_checkpoint_identity = any(
            isinstance(node.get(field_name), str) and str(node.get(field_name)).strip()
            for field_name in ("requested_prior_family_report_json", "summary_json_path", "checkpoint_status")
        )
        has_manual_handoff_fields = any(
            isinstance(node.get(field_name), list) and bool(node.get(field_name))
            for field_name in (
                *FIRST_MANUAL_INTERVENTION_COMMAND_LIST_FIELDS,
                *FIRST_MANUAL_INTERVENTION_STEP_HANDOFF_FIELDS,
            )
        )
        has_manual_summary_fields = any(
            field_name in node
            for field_name in (
                "prior_family_recovery_reconstruction_first_manual_intervention_segment_index",
                "prior_family_recovery_reconstruction_first_manual_intervention_source",
                "prior_family_recovery_reconstruction_first_manual_intervention_status",
            )
        )
        return (has_manual_checkpoint_identity and has_manual_handoff_fields) or (
            has_manual_handoff_fields and has_manual_summary_fields
        )

    def visit(node: object) -> None:
        if isinstance(node, dict):
            if is_first_manual_intervention_payload(node):
                for field_name in FIRST_MANUAL_INTERVENTION_COMMAND_LIST_FIELDS:
                    executable_commands = node.get(field_name)
                    if not isinstance(executable_commands, list):
                        continue
                    for command in executable_commands:
                        append_command(command)
                for field_name in FIRST_MANUAL_INTERVENTION_STEP_HANDOFF_FIELDS:
                    for step_handoff_command in iter_step_handoff_command_strings(node.get(field_name)):
                        append_command(step_handoff_command)
            for value in node.values():
                visit(value)
            return
        if isinstance(node, list):
            for value in node:
                visit(value)

    visit(payload)
    return commands


def iter_referenced_recovery_artifact_paths(
    payload: object,
    *,
    relative_to: pathlib.Path,
) -> list[pathlib.Path]:
    referenced_paths: list[pathlib.Path] = []
    seen_paths: set[str] = set()

    def append_path(raw_path: object) -> None:
        candidate_path = resolve_referenced_recovery_artifact_path(raw_path, relative_to=relative_to)
        if candidate_path is None:
            return

        path_key = str(candidate_path)
        if path_key in seen_paths:
            return
        seen_paths.add(path_key)
        referenced_paths.append(candidate_path)

    def visit(node: object) -> None:
        if isinstance(node, dict):
            for field_name in RECOVERY_ARTIFACT_REFERENCE_FIELD_NAMES:
                append_path(node.get(field_name))
            for value in node.values():
                visit(value)
            return
        if isinstance(node, list):
            for value in node:
                visit(value)

    visit(payload)
    return referenced_paths


def iter_summary_json_recorded_command_source_entries(
    payload: object,
    *,
    relative_to: pathlib.Path,
) -> list[tuple[str, pathlib.Path]]:
    command_entries: list[tuple[str, pathlib.Path]] = []
    seen_commands: set[str] = set()

    def append_entry(command: object, source_path: object) -> None:
        normalized_command = normalize_recovery_command_text(command)
        if not normalized_command or normalized_command in seen_commands:
            return
        resolved_source_path = resolve_referenced_recovery_artifact_path(
            source_path,
            relative_to=relative_to,
        )
        if resolved_source_path is None:
            return
        seen_commands.add(normalized_command)
        command_entries.append((normalized_command, resolved_source_path))

    def visit(node: object) -> None:
        if isinstance(node, dict):
            command = node.get("command")
            if isinstance(command, str):
                for field_name in SUMMARY_RECORDED_COMMAND_RECORD_PATH_FIELDS:
                    if field_name in node:
                        append_entry(command, node.get(field_name))
                        break
            for value in node.values():
                visit(value)
            return
        if isinstance(node, list):
            for value in node:
                visit(value)

    visit(payload)
    return command_entries


def collect_recovery_command_strings(search_path: pathlib.Path) -> list[str]:
    return [command for command, _ in collect_recovery_command_entries(search_path)]


def collect_recovery_command_entries(search_path: pathlib.Path) -> list[tuple[str, str]]:
    return _collect_recovery_command_entries(search_path, seen_paths=set())


def _collect_recovery_command_entries(
    search_path: pathlib.Path,
    *,
    seen_paths: set[str],
) -> list[tuple[str, str]]:
    resolved_search_path = search_path.expanduser().resolve(strict=False)
    search_path_key = str(resolved_search_path)
    if search_path_key in seen_paths:
        return []
    seen_paths.add(search_path_key)

    try:
        raw_text = resolved_search_path.read_text(encoding="utf-8")
    except OSError:
        return []

    command_entries: list[tuple[str, str]] = []
    command_indexes_by_text: dict[str, int] = {}

    def append_command(command: str, *, source_path: pathlib.Path) -> None:
        normalized_command = normalize_recovery_command_text(command)
        if not normalized_command:
            return
        normalized_source_path = str(source_path.resolve(strict=False))
        existing_index = command_indexes_by_text.get(normalized_command)
        if existing_index is None:
            command_indexes_by_text[normalized_command] = len(command_entries)
            command_entries.append((normalized_command, normalized_source_path))
            return

        existing_command, existing_source_path = command_entries[existing_index]
        if existing_source_path == str(resolved_search_path) and normalized_source_path != str(
            resolved_search_path
        ):
            command_entries[existing_index] = (existing_command, normalized_source_path)

    if resolved_search_path.suffix.lower() == ".json":
        try:
            payload = json.loads(raw_text)
        except json.JSONDecodeError:
            payload = None
        if payload is not None:
            for command, source_path in iter_summary_json_recorded_command_source_entries(
                payload,
                relative_to=resolved_search_path.parent,
            ):
                append_command(command, source_path=source_path)
            for command in iter_summary_json_recorded_command_strings(payload):
                append_command(command, source_path=resolved_search_path)
            for command in iter_first_manual_intervention_command_strings(payload):
                append_command(command, source_path=resolved_search_path)
            for referenced_path in iter_referenced_recovery_artifact_paths(
                payload,
                relative_to=resolved_search_path.parent,
            ):
                for command, source_path in _collect_recovery_command_entries(
                    referenced_path,
                    seen_paths=seen_paths,
                ):
                    append_command(command, source_path=pathlib.Path(source_path))
            return command_entries

    for line in raw_text.splitlines():
        extracted_backtick_commands = extract_backtick_commands(line)
        for command in extracted_backtick_commands:
            append_command(command, source_path=resolved_search_path)
        if extracted_backtick_commands:
            continue
        if RECOVERY_REBUILD_HELPER in line or RECOVERY_REFRESH_HELPER in line:
            append_command(line, source_path=resolved_search_path)
    return command_entries


def build_recovery_search_path_cache_entry(
    search_path: pathlib.Path,
) -> tuple[str, int | None, int | None]:
    resolved_path = search_path.expanduser().resolve(strict=False)
    try:
        stat_result = resolved_path.stat()
    except OSError:
        return (str(resolved_path), None, None)
    return (str(resolved_path), stat_result.st_mtime_ns, stat_result.st_size)


@functools.lru_cache(maxsize=512)
def _collect_recovery_command_entries_cached(
    search_path: str,
    mtime_ns: int | None,
    size: int | None,
) -> tuple[tuple[str, str], ...]:
    del mtime_ns, size
    return tuple(collect_recovery_command_entries(pathlib.Path(search_path)))


def recovery_command_record_artifact_rank(record: dict[str, str]) -> int:
    artifact_path = pathlib.Path(
        str(record.get("source_path") or record.get("search_path") or "")
    ).expanduser()
    artifact_name = artifact_path.name
    artifact_suffix = artifact_path.suffix.lower()

    if artifact_name.endswith(("-live-guard-recovery.md", ".recovery.md")):
        return 50
    if artifact_name.endswith(("-live-guard-reconstruction.sh", ".reconstruction.sh")):
        return 50
    if artifact_name.endswith(("-first-manual-intervention.json", ".first-manual-intervention.json")):
        return 40
    if artifact_name.endswith("-summary.json"):
        return 30
    if artifact_name.endswith(("-pair.json", "-family.json", "-family-current-code-reread.json")):
        return 20
    if artifact_suffix in {".md", ".sh"}:
        return 10
    if artifact_suffix == ".json":
        return 5
    return 0



def should_prefer_recorded_recovery_command_record(
    current_record: dict[str, str],
    candidate_record: dict[str, str],
) -> bool:
    current_is_companion_sourced = current_record.get("source_path") != current_record.get("search_path")
    candidate_is_companion_sourced = (
        candidate_record.get("source_path") != candidate_record.get("search_path")
    )
    if candidate_is_companion_sourced and not current_is_companion_sourced:
        return True

    current_artifact_rank = recovery_command_record_artifact_rank(current_record)
    candidate_artifact_rank = recovery_command_record_artifact_rank(candidate_record)
    return candidate_artifact_rank > current_artifact_rank


@functools.lru_cache(maxsize=128)
def _collect_recorded_recovery_command_records_cached(
    search_path_entries: tuple[tuple[str, int | None, int | None], ...],
) -> tuple[tuple[tuple[str, str], ...], ...]:
    record_order: list[tuple[str, ...]] = []
    records_by_target: dict[tuple[str, ...], dict[str, str]] = {}
    for search_path, mtime_ns, size in search_path_entries:
        if mtime_ns is None:
            continue
        for command, source_path in _collect_recovery_command_entries_cached(
            search_path,
            mtime_ns,
            size,
        ):
            command_details = extract_recorded_recovery_command_details(command)
            if command_details is None:
                continue

            helper_name = str(command_details["helper_name"])
            prior_family_report_json = str(
                pathlib.Path(command_details["prior_family_report_json"]).expanduser().resolve(strict=False)
            )
            output_prefix = pathlib.Path(command_details["output_prefix"]).expanduser().resolve(strict=False)
            command_target_key = (helper_name, prior_family_report_json, str(output_prefix))
            if helper_name == RECOVERY_REBUILD_HELPER:
                bundle_label = command_details.get("bundle_label")
                if isinstance(bundle_label, str) and bundle_label:
                    command_target_key = (*command_target_key, bundle_label)

            _, target_family_report_json, _ = build_report_paths(output_prefix)
            candidate_record: dict[str, str] = {
                "command": command,
                "helper_name": helper_name,
                "prior_family_report_json": prior_family_report_json,
                "output_prefix": str(output_prefix),
                "target_family_report_json": str(target_family_report_json.resolve(strict=False)),
                "source": "recorded",
                "search_path": search_path,
                "source_path": source_path,
                **(
                    {"bundle_label": str(command_details["bundle_label"])}
                    if isinstance(command_details.get("bundle_label"), str)
                    and command_details["bundle_label"]
                    else {}
                ),
            }
            current_record = records_by_target.get(command_target_key)
            if current_record is None:
                record_order.append(command_target_key)
                records_by_target[command_target_key] = candidate_record
                continue
            if should_prefer_recorded_recovery_command_record(current_record, candidate_record):
                records_by_target[command_target_key] = candidate_record

    return tuple(tuple(records_by_target[record_key].items()) for record_key in record_order)


def collect_recorded_recovery_command_records(
    *, search_paths: Sequence[pathlib.Path] | None = None
) -> list[dict[str, str]]:
    resolved_search_paths = iter_prior_family_recovery_search_paths(search_paths)
    search_path_entries = tuple(
        build_recovery_search_path_cache_entry(search_path) for search_path in resolved_search_paths
    )
    cached_records = _collect_recorded_recovery_command_records_cached(search_path_entries)
    return [dict(record_items) for record_items in cached_records]


def find_recorded_bundle_labels_for_output_prefix(
    output_prefix: pathlib.Path,
    *,
    search_paths: Sequence[pathlib.Path] | None = None,
) -> set[str]:
    output_prefix_string = str(output_prefix.expanduser().resolve(strict=False))
    resolved_search_paths = iter_prior_family_recovery_search_paths(search_paths)
    bundle_labels: set[str] = set()
    for record in collect_recorded_recovery_command_records(search_paths=resolved_search_paths):
        if record.get("output_prefix") != output_prefix_string:
            continue
        bundle_label = record.get("bundle_label")
        if isinstance(bundle_label, str) and bundle_label:
            bundle_labels.add(bundle_label)
    for search_path in resolved_search_paths:
        if not search_path.exists():
            continue
        try:
            lines = search_path.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            if output_prefix_string not in line:
                continue
            bundle_labels.update(match.group(0) for match in BUNDLE_LABEL_ONLY_RE.finditer(line))
    return bundle_labels


def infer_local_missing_prior_family_recovery_commands(
    missing_prior_family_report_json: pathlib.Path,
    *,
    search_paths: Sequence[pathlib.Path] | None = None,
    split_root: pathlib.Path | None = None,
    max_matches: int = 3,
) -> list[dict[str, str]]:
    resolved_missing_report = missing_prior_family_report_json.expanduser().resolve(strict=False)
    missing_timestamp = extract_sq_timestamp_token(resolved_missing_report)
    if missing_timestamp is None:
        return []

    recorded_records = collect_recorded_recovery_command_records(search_paths=search_paths)
    if not recorded_records:
        return []

    lineage_suffix = strip_sq_timestamp_prefix(resolved_missing_report)
    prior_family_records = []
    later_family_records = []
    for record in recorded_records:
        target_family_report_json = record["target_family_report_json"]
        if strip_sq_timestamp_prefix(target_family_report_json) != lineage_suffix:
            continue
        record_timestamp = extract_sq_timestamp_token(target_family_report_json)
        if record_timestamp is None:
            continue
        if record_timestamp > missing_timestamp:
            later_family_records.append((record_timestamp, record))
            continue
        if record_timestamp >= missing_timestamp:
            continue
        prior_family_records.append((record_timestamp, record))
    if not prior_family_records:
        return []
    prior_family_records.sort(key=lambda item: item[0])
    _, prior_family_record = prior_family_records[-1]
    if not later_family_records:
        return []
    later_family_records.sort(key=lambda item: item[0])
    upper_timestamp, upper_bound_record = later_family_records[0]
    output_prefix = infer_report_output_prefix(resolved_missing_report)

    excluded_bundle_labels: set[str] = set()
    for record in recorded_records:
        record_timestamp = extract_sq_timestamp_token(record["output_prefix"])
        if record_timestamp is None or record["output_prefix"] == str(output_prefix):
            continue
        if missing_timestamp <= record_timestamp <= upper_timestamp:
            bundle_label = record.get("bundle_label")
            if isinstance(bundle_label, str) and bundle_label:
                excluded_bundle_labels.add(bundle_label)
                continue
            excluded_bundle_labels.update(
                find_recorded_bundle_labels_for_output_prefix(
                    pathlib.Path(record["output_prefix"]),
                    search_paths=search_paths,
                )
            )

    resolved_split_root = (split_root or DEFAULT_SPLIT_ROOT).expanduser().resolve(strict=False)
    if not resolved_split_root.exists():
        return []

    bundle_candidates: list[tuple[str, pathlib.Path]] = []
    for bundle_dir in sorted(resolved_split_root.iterdir()):
        if not bundle_dir.is_dir():
            continue
        if bundle_dir.name in excluded_bundle_labels:
            continue
        try:
            bundle_timestamp = bundle_mtime_timestamp_token(bundle_dir)
        except OSError:
            continue
        if bundle_timestamp < missing_timestamp or bundle_timestamp >= upper_timestamp:
            continue
        bundle_candidates.append((bundle_timestamp, bundle_dir))
    if not bundle_candidates:
        return []

    inferred_records: list[dict[str, str]] = []
    for bundle_timestamp, bundle_dir in bundle_candidates[: max(1, max_matches)]:
        command = shlex.join(
            [
                "python3",
                RECOVERY_REBUILD_HELPER,
                bundle_dir.name,
                prior_family_record["target_family_report_json"],
                str(output_prefix),
                "--selection-mode",
                DEFAULT_SELECTION_MODE,
            ]
        )
        inferred_records.append(
            {
                "command": command,
                "helper_name": RECOVERY_REBUILD_HELPER,
                "prior_family_report_json": prior_family_record["target_family_report_json"],
                "output_prefix": str(output_prefix),
                "target_family_report_json": str(resolved_missing_report),
                "source": "inferred_local_split_bundle",
                "bundle_label": bundle_dir.name,
                "bundle_timestamp": bundle_timestamp,
                "upper_bound_target_family_report_json": upper_bound_record["target_family_report_json"],
            }
        )

    return inferred_records


def find_prior_family_recovery_command_candidates(
    missing_prior_family_report_json: pathlib.Path,
    *,
    search_paths: Sequence[pathlib.Path] | None = None,
    split_root: pathlib.Path | None = None,
    max_matches: int = 3,
) -> list[dict[str, str]]:
    resolved_missing_report = missing_prior_family_report_json.expanduser().resolve(strict=False)
    output_prefix = str(infer_report_output_prefix(resolved_missing_report))
    recorded_records = [
        record
        for record in collect_recorded_recovery_command_records(search_paths=search_paths)
        if record["output_prefix"] == output_prefix
    ]
    if recorded_records:
        return recorded_records[: max(1, max_matches)]
    return infer_local_missing_prior_family_recovery_commands(
        resolved_missing_report,
        search_paths=search_paths,
        split_root=split_root,
        max_matches=max_matches,
    )


def find_recorded_prior_family_recovery_commands(
    missing_prior_family_report_json: pathlib.Path,
    *,
    search_paths: Sequence[pathlib.Path] | None = None,
    max_matches: int = 3,
) -> list[str]:
    return [
        record["command"]
        for record in find_prior_family_recovery_command_candidates(
            missing_prior_family_report_json,
            search_paths=search_paths,
            max_matches=max_matches,
        )
        if record.get("source") == "recorded"
    ]


def build_missing_prior_family_dependency_chain_lines(
    missing_prior_family_report_json: pathlib.Path,
    *,
    max_depth: int = 6,
) -> list[str]:
    chain_lines: list[str] = []
    current_missing_report = missing_prior_family_report_json.expanduser().resolve(strict=False)
    visited_reports: set[str] = set()
    configured_max_depth = max(0, max_depth)

    for _ in range(configured_max_depth):
        report_key = str(current_missing_report)
        if report_key in visited_reports:
            chain_lines.append(
                f"  - {current_missing_report} (recovery chain loops back to a previously visited missing prior report)"
            )
            break
        visited_reports.add(report_key)

        recovery_commands = find_recorded_prior_family_recovery_commands(current_missing_report, max_matches=1)
        if not recovery_commands:
            break

        command_details = extract_recorded_recovery_command_details(recovery_commands[0])
        if command_details is None:
            break

        prior_family_report_json = pathlib.Path(
            command_details["prior_family_report_json"]
        ).expanduser().resolve(strict=False)
        if prior_family_report_json.exists():
            break

        helper_name = pathlib.Path(command_details["helper_name"]).name
        chain_lines.append(
            f"  - {prior_family_report_json} via `{recovery_commands[0]}` ({helper_name})"
        )
        current_missing_report = prior_family_report_json
    else:
        if configured_max_depth > 0 and not current_missing_report.exists():
            chain_lines.append(
                "  - ... dependency chain truncated after "
                f"{configured_max_depth} recorded step(s); continue inspecting from {current_missing_report}"
            )

    return chain_lines


def extract_dependency_chain_truncation_line(dependency_chain_lines: Sequence[object]) -> str | None:
    for chain_line in reversed(dependency_chain_lines):
        if isinstance(chain_line, str) and "dependency chain truncated after" in chain_line:
            return chain_line
    return None


def append_dependency_chain_truncation_note(
    error_message: str,
    dependency_chain_lines: Sequence[object],
) -> str:
    truncation_line = extract_dependency_chain_truncation_line(dependency_chain_lines)
    if truncation_line is None or truncation_line in error_message:
        return error_message
    return (
        f"{error_message}\n"
        "recorded recovery chain still depends on additional missing prior family report(s):\n"
        f"{truncation_line}"
    )


def build_missing_prior_family_report_diagnostics(
    missing_prior_family_report_json: pathlib.Path,
    *,
    max_matches: int = 3,
    include_selected_recovery_progress: bool = False,
    selected_recovery_progress_max_depth: int = 6,
) -> dict[str, object]:
    resolved_path = missing_prior_family_report_json.expanduser().resolve(strict=False)
    recovery_command_candidates = find_prior_family_recovery_command_candidates(
        resolved_path,
        max_matches=max_matches,
    )
    recorded_recovery_commands = [
        record["command"]
        for record in recovery_command_candidates
        if record.get("source") == "recorded"
    ]
    recorded_recovery_command_records = [
        normalized_record
        for normalized_record in (
            normalize_recorded_recovery_command_record(record, relative_to=resolved_path.parent)
            for record in recovery_command_candidates
            if record.get("source") == "recorded"
        )
        if normalized_record is not None
    ]
    inferred_recovery_commands = [
        record["command"]
        for record in recovery_command_candidates
        if record.get("source") == "inferred_local_split_bundle"
    ]
    dependency_chain_lines: list[str] = []
    if recorded_recovery_commands:
        dependency_chain_lines = build_missing_prior_family_dependency_chain_lines(resolved_path)

    selected_recovery_step: dict[str, str] | None = None
    selected_recovery_progress: dict[str, object] | None = None
    shared_candidate_prior_family_report_json: str | None = None
    shared_candidate_prior_family_recovery_progress: dict[str, object] | None = None
    if include_selected_recovery_progress:
        selected_resolution = resolve_missing_prior_family_recovery_step(resolved_path)
        if str(selected_resolution.get("status")) == "step":
            selected_recovery_step = {
                "command": str(selected_resolution["command"]),
                "helper_name": str(selected_resolution["helper_name"]),
                "prior_family_report_json": str(selected_resolution["prior_family_report_json"]),
                "output_prefix": str(selected_resolution["output_prefix"]),
                "target_family_report_json": str(selected_resolution["target_family_report_json"]),
                "source": str(selected_resolution.get("source", "recorded")),
            }
            selected_recovery_progress = inspect_missing_prior_family_recovery_progress(
                resolved_path,
                max_depth=max(1, selected_recovery_progress_max_depth),
            )
        elif recovery_command_candidates:
            shared_prior_family_report_jsons = {
                str(pathlib.Path(str(record["prior_family_report_json"])).expanduser().resolve(strict=False))
                for record in recovery_command_candidates
                if record.get("prior_family_report_json")
            }
            if len(shared_prior_family_report_jsons) == 1:
                shared_candidate_prior_family_report_json = next(iter(shared_prior_family_report_jsons))
                if shared_candidate_prior_family_report_json != str(resolved_path):
                    shared_candidate_prior_family_recovery_progress = inspect_missing_prior_family_recovery_progress(
                        pathlib.Path(shared_candidate_prior_family_report_json),
                        max_depth=max(1, selected_recovery_progress_max_depth),
                    )

    diagnostics = {
        "missing_prior_family_report_json": str(resolved_path),
        "missing_prior_family_report_exists": resolved_path.exists(),
        "recovery_command_candidate_count": len(recovery_command_candidates),
        "recorded_recovery_command_count": len(recorded_recovery_commands),
        "inferred_local_rebuild_command_count": len(inferred_recovery_commands),
        "recovery_command_candidates": recovery_command_candidates,
        "recorded_recovery_command_records": recorded_recovery_command_records,
        "recorded_recovery_commands": recorded_recovery_commands,
        "inferred_local_rebuild_commands": inferred_recovery_commands,
        "dependency_chain_lines": dependency_chain_lines,
    }
    if include_selected_recovery_progress:
        diagnostics["selected_recovery_step"] = selected_recovery_step
        diagnostics["selected_recovery_progress"] = annotate_recovery_progress(selected_recovery_progress)
        diagnostics["shared_candidate_prior_family_report_json"] = shared_candidate_prior_family_report_json
        diagnostics["shared_candidate_prior_family_recovery_progress"] = annotate_recovery_progress(
            shared_candidate_prior_family_recovery_progress
        )
    return diagnostics


def summarize_shared_missing_prior_family_progress_lines(
    shared_prior_family_report_json: pathlib.Path,
    progress: dict[str, object],
) -> list[str]:
    shared_path = shared_prior_family_report_json.expanduser().resolve(strict=False)
    status = str(progress.get("status"))
    recovery_plan_steps = progress.get("recovery_plan_steps")
    step_count = len(recovery_plan_steps) if isinstance(recovery_plan_steps, list) else 0
    lines = [f"  - shared upstream prior family report: {shared_path}"]

    if status == "blocked":
        lines.append(
            "  - shared upstream recovery still blocks at "
            f"{progress['blocked_report_json']} after {step_count} recorded step(s)"
        )
        return lines
    if status == "depth_exhausted":
        terminal_state = progress.get("terminal_state")
        terminal_report = None
        if isinstance(terminal_state, dict):
            terminal_report = terminal_state.get("report_json")
        lines.append(
            "  - shared upstream recovery needs a deeper probe "
            f"(required_depth={progress['required_depth']})"
        )
        if terminal_report:
            lines.append(f"  - deeper terminal report during that probe: {terminal_report}")
        return lines
    if status == "existing_root":
        lines.append(
            "  - shared upstream recovery reaches existing root "
            f"{progress['existing_root_report_json']} after {step_count} recorded step(s)"
        )
        return lines
    if status == "loop":
        lines.append(
            "  - shared upstream recovery loops back to "
            f"{progress['loop_report_json']} after {step_count} recorded step(s)"
        )
        return lines

    return []


def normalize_recovery_progress_plan_steps(progress: dict[str, object] | None) -> list[dict[str, str]]:
    if not isinstance(progress, dict):
        return []

    recovery_plan_steps = progress.get("recovery_plan_steps")
    if not isinstance(recovery_plan_steps, list):
        return []

    normalized_steps: list[dict[str, str]] = []
    for step in recovery_plan_steps:
        if not isinstance(step, dict):
            continue

        normalized_step: dict[str, str] = {}
        command = normalize_recovery_command_text(step.get("command"))
        if command:
            normalized_step["command"] = command
        for key in ("helper_name", "source"):
            value = step.get(key)
            if isinstance(value, str) and value:
                normalized_step[key] = value
        for key in ("prior_family_report_json", "output_prefix", "target_family_report_json"):
            value = step.get(key)
            if isinstance(value, str) and value:
                normalized_step[key] = str(pathlib.Path(value).expanduser().resolve(strict=False))
        if normalized_step:
            normalized_steps.append(normalized_step)

    return normalized_steps


def extract_recovery_progress_commands(progress: dict[str, object] | None) -> list[str]:
    commands: list[str] = []
    for step in normalize_recovery_progress_plan_steps(progress):
        command = step.get("command")
        if isinstance(command, str) and command:
            commands.append(command)
    return commands


def build_executable_recovery_command(
    command: str,
    *,
    helper_name: str | None = None,
    restore_missing_prior_family_chain_max_depth: int,
) -> str:
    normalized_command = normalize_recovery_command_text(command)
    if not normalized_command:
        return command

    resolved_helper_name = (helper_name or "").strip()
    if not resolved_helper_name:
        command_details = extract_recorded_recovery_command_details(normalized_command)
        if command_details is not None:
            resolved_helper_name = str(command_details.get("helper_name") or "").strip()
    if not resolved_helper_name:
        return normalized_command

    return build_executable_recorded_recovery_command(
        normalized_command,
        helper_name=resolved_helper_name,
        restore_missing_prior_family_chain_max_depth=restore_missing_prior_family_chain_max_depth,
    )


def extract_recovery_progress_executable_commands(
    progress: dict[str, object] | None,
    *,
    restore_missing_prior_family_chain_max_depth: int,
) -> list[str]:
    commands: list[str] = []
    for step in normalize_recovery_progress_plan_steps(progress):
        command = step.get("command")
        if not isinstance(command, str) or not command:
            continue
        helper_name = step.get("helper_name") if isinstance(step.get("helper_name"), str) else None
        commands.append(
            build_executable_recovery_command(
                command,
                helper_name=helper_name,
                restore_missing_prior_family_chain_max_depth=restore_missing_prior_family_chain_max_depth,
            )
        )
    return commands


def count_recovery_progress_step_sources(progress: dict[str, object] | None) -> dict[str, int]:
    source_counts: dict[str, int] = {}
    for step in normalize_recovery_progress_plan_steps(progress):
        source = str(step.get("source") or "unknown")
        source_counts[source] = source_counts.get(source, 0) + 1
    return source_counts


def build_recovery_progress_report_json_chain(progress: dict[str, object] | None) -> list[str]:
    if not isinstance(progress, dict):
        return []

    chain: list[str] = []
    seen_paths: set[str] = set()

    def append_path(path_like: object) -> None:
        if not isinstance(path_like, str):
            return
        resolved_path = str(pathlib.Path(path_like).expanduser().resolve(strict=False))
        if not resolved_path or resolved_path in seen_paths:
            return
        seen_paths.add(resolved_path)
        chain.append(resolved_path)

    status = str(progress.get("status"))
    if status == "blocked":
        append_path(progress.get("blocked_report_json"))
    elif status == "existing_root":
        append_path(progress.get("existing_root_report_json"))
    elif status == "loop":
        append_path(progress.get("loop_report_json"))
    elif status == "depth_exhausted":
        terminal_state = progress.get("terminal_state")
        if isinstance(terminal_state, dict):
            append_path(terminal_state.get("report_json"))
        else:
            append_path(progress.get("next_missing_report_json"))

    recovery_plan_steps = progress.get("recovery_plan_steps")
    if isinstance(recovery_plan_steps, list):
        for step in recovery_plan_steps:
            if not isinstance(step, dict):
                continue
            append_path(step.get("target_family_report_json"))

    if not chain:
        append_path(progress.get("start_report_json"))

    return chain


def summarize_recovery_progress_report_json_chain(progress: dict[str, object] | None) -> str | None:
    chain = build_recovery_progress_report_json_chain(progress)
    if not chain:
        return None

    source_counts = count_recovery_progress_step_sources(progress)
    source_summary = ""
    if source_counts:
        source_summary = "; sources: " + ", ".join(
            f"{source}={count}" for source, count in sorted(source_counts.items())
        )

    rendered_chain = render_report_json_chain(chain)
    if rendered_chain is None:
        return None

    step_count = sum(source_counts.values())
    return f"{rendered_chain} ({step_count} recovery step(s){source_summary})"


def render_report_json_chain(chain: Sequence[object]) -> str | None:
    normalized_chain = [str(part) for part in chain if isinstance(part, str) and part]
    if not normalized_chain:
        return None

    if len(normalized_chain) <= 5:
        return " -> ".join(normalized_chain)
    return " -> ".join(normalized_chain[:2]) + " -> ... -> " + " -> ".join(normalized_chain[-2:])


def extract_sq_report_timestamp(report_json: str) -> datetime.datetime | None:
    match = SQ_TIMESTAMP_TOKEN_RE.search(pathlib.Path(report_json).name)
    if match is None:
        return None

    try:
        return datetime.datetime.strptime(match.group("timestamp"), "%Y%m%dT%H%MZ").replace(
            tzinfo=datetime.timezone.utc
        )
    except ValueError:
        return None


def report_json_path_exists(report_json: object) -> bool | None:
    if not isinstance(report_json, str) or not report_json:
        return None
    return pathlib.Path(report_json).expanduser().exists()


def summarize_manual_intervention_report_json_chain_details(
    report_json_chain: Sequence[object],
) -> dict[str, object]:
    normalized_chain = [str(report_json) for report_json in report_json_chain if isinstance(report_json, str) and report_json]
    if not normalized_chain:
        return {}

    details: dict[str, object] = {
        "report_json_chain_count": len(normalized_chain),
        "root_report_json": normalized_chain[0],
        "root_report_json_exists": bool(report_json_path_exists(normalized_chain[0])),
    }

    for index, report_json in enumerate(normalized_chain, start=1):
        if "candidate-limit" not in pathlib.Path(report_json).name:
            continue
        details["first_candidate_limit_report_json_index"] = index
        details["first_candidate_limit_report_json"] = report_json
        break

    bundle_summary_detour_report_jsons = [
        report_json
        for report_json in normalized_chain
        if "bundle-summary" in pathlib.Path(report_json).name
    ]
    details["bundle_summary_detour_present"] = bool(bundle_summary_detour_report_jsons)
    if bundle_summary_detour_report_jsons:
        details["bundle_summary_detour_report_jsons"] = bundle_summary_detour_report_jsons

    for previous_report_json, current_report_json in zip(normalized_chain, normalized_chain[1:]):
        previous_timestamp = extract_sq_report_timestamp(previous_report_json)
        current_timestamp = extract_sq_report_timestamp(current_report_json)
        if previous_timestamp is None or current_timestamp is None:
            continue
        if current_timestamp < previous_timestamp:
            details["first_non_monotonic_report_json_pair"] = [
                previous_report_json,
                current_report_json,
            ]
            break

    return details


def annotate_recovery_progress(progress: dict[str, object] | None) -> dict[str, object] | None:
    if not isinstance(progress, dict):
        return progress

    annotated_progress = dict(progress)
    source_counts = count_recovery_progress_step_sources(annotated_progress)
    chain = build_recovery_progress_report_json_chain(annotated_progress)
    recovery_plan_steps = normalize_recovery_progress_plan_steps(annotated_progress)

    annotated_progress["recovery_plan_steps"] = recovery_plan_steps
    annotated_progress["recovery_plan_step_count"] = len(recovery_plan_steps)
    annotated_progress["recovery_plan_step_source_counts"] = source_counts
    annotated_progress["recovery_plan_commands"] = extract_recovery_progress_commands(annotated_progress)
    annotated_progress["recovery_report_json_chain"] = chain

    chain_summary = summarize_recovery_progress_report_json_chain(annotated_progress)
    if chain_summary is not None:
        annotated_progress["recovery_report_json_chain_summary"] = chain_summary

    inferred_targets: list[str] = []
    recorded_targets: list[str] = []
    for step in recovery_plan_steps:
        resolved_target = step.get("target_family_report_json")
        if not isinstance(resolved_target, str):
            continue
        if str(step.get("source")) == "inferred_local_split_bundle":
            inferred_targets.append(resolved_target)
        elif str(step.get("source") or "recorded") == "recorded":
            recorded_targets.append(resolved_target)
    annotated_progress["recovery_plan_inferred_target_family_report_jsons"] = inferred_targets
    annotated_progress["recovery_plan_recorded_target_family_report_jsons"] = recorded_targets

    terminal_state = annotated_progress.get("terminal_state")
    if isinstance(terminal_state, dict):
        terminal_status = str(terminal_state.get("status") or "")
        terminal_report_json = terminal_state.get("report_json")
        terminal_error_message = terminal_state.get("error_message")
        terminal_iterations = terminal_state.get("iterations")
        blocked_report_diagnostics = terminal_state.get("blocked_report_diagnostics")

        if terminal_status:
            annotated_progress["terminal_status"] = terminal_status
        if isinstance(terminal_report_json, str):
            annotated_progress["terminal_report_json"] = terminal_report_json
            if terminal_status == "blocked":
                annotated_progress["terminal_blocked_report_json"] = terminal_report_json
            elif terminal_status == "existing_root":
                annotated_progress["terminal_existing_root_report_json"] = terminal_report_json
            elif terminal_status == "loop":
                annotated_progress["terminal_loop_report_json"] = terminal_report_json
            elif terminal_status == "probe_limit":
                annotated_progress["terminal_probe_limit_report_json"] = terminal_report_json
        if isinstance(terminal_error_message, str):
            annotated_progress["terminal_error_message"] = terminal_error_message
        if isinstance(terminal_iterations, int):
            annotated_progress["terminal_iterations"] = terminal_iterations
        if isinstance(blocked_report_diagnostics, dict):
            annotated_progress["terminal_blocked_report_diagnostics"] = blocked_report_diagnostics

    return annotated_progress


def copy_recovery_progress_summary_fields(
    summary: dict[str, object],
    progress: dict[str, object],
    *,
    prefix: str,
) -> None:
    for field_name in (
        "status",
        "start_report_json",
        "configured_max_depth",
        "existing_root_report_json",
        "blocked_report_json",
        "loop_report_json",
        "next_missing_report_json",
        "required_depth",
        "error_message",
        "terminal_state",
        "terminal_status",
        "terminal_report_json",
        "terminal_existing_root_report_json",
        "terminal_blocked_report_json",
        "terminal_loop_report_json",
        "terminal_probe_limit_report_json",
        "terminal_error_message",
        "terminal_iterations",
        "terminal_blocked_report_diagnostics",
    ):
        field_value = progress.get(field_name)
        if field_value is not None:
            summary[f"{prefix}{field_name}"] = field_value


def copy_recovery_progress_summary_chain_fields(
    summary: dict[str, object],
    progress: dict[str, object],
    *,
    prefix: str,
) -> None:
    summary[f"{prefix}report_json_chain"] = list(progress.get("recovery_report_json_chain", []))
    summary[f"{prefix}report_json_chain_summary"] = progress.get("recovery_report_json_chain_summary")
    summary[f"{prefix}plan_steps"] = list(progress.get("recovery_plan_steps", []))
    summary[f"{prefix}commands"] = list(progress.get("recovery_plan_commands", []))
    summary[f"{prefix}plan_step_count"] = int(progress.get("recovery_plan_step_count", 0))
    summary[f"{prefix}step_source_counts"] = dict(progress.get("recovery_plan_step_source_counts", {}))
    summary[f"{prefix}recorded_target_family_report_jsons"] = list(
        progress.get("recovery_plan_recorded_target_family_report_jsons", [])
    )
    summary[f"{prefix}inferred_target_family_report_jsons"] = list(
        progress.get("recovery_plan_inferred_target_family_report_jsons", [])
    )


def copy_preferred_recovery_progress_summary_fields(
    summary: dict[str, object],
    preferred_recovery_progress: dict[str, object],
) -> None:
    copy_recovery_progress_summary_fields(
        summary,
        preferred_recovery_progress,
        prefix="prior_family_recovery_",
    )


def collect_prior_family_reconstruction_segments(
    preferred_recovery_progress: dict[str, object] | None,
    blocked_report_diagnostics: dict[str, object] | None,
    blocked_report_recovery_progress: dict[str, object] | None,
    *,
    current_target_report_json: pathlib.Path | str | None = None,
    restore_missing_prior_family_chain_max_depth: int,
) -> list[dict[str, object]]:
    segments: list[dict[str, object]] = []
    seen_commands: set[str] = set()

    def filter_new_commands(commands: Sequence[object]) -> list[str]:
        new_commands: list[str] = []
        for command in commands:
            if not isinstance(command, str) or not command:
                continue
            if command in seen_commands:
                continue
            seen_commands.add(command)
            new_commands.append(command)
        return new_commands

    def append_progress_segment(source: str, progress: dict[str, object] | None) -> None:
        if not isinstance(progress, dict):
            return
        progress_commands = extract_recovery_progress_commands(progress)
        if source == "prior_family_recovery" and isinstance(blocked_report_diagnostics, dict):
            blocked_report_target_report_json = blocked_report_diagnostics.get(
                "missing_prior_family_report_json"
            )
            if should_fold_preferred_progress_into_blocked_report_candidates(
                blocked_report_target_report_json
            ):
                folded_commands = collect_preferred_progress_follow_on_recorded_commands(
                    blocked_report_target_report_json
                )
                if folded_commands:
                    progress_commands = [
                        command for command in progress_commands if command not in set(folded_commands)
                    ]
        commands = filter_new_commands(progress_commands)
        if not commands:
            return
        executable_commands = [
            build_executable_recovery_command(
                command,
                restore_missing_prior_family_chain_max_depth=restore_missing_prior_family_chain_max_depth,
            )
            for command in commands
        ]
        segment: dict[str, object] = {
            "source": source,
            "segment_kind": "progress",
            "commands": commands,
            "command_count": len(commands),
            "executable_commands": executable_commands,
            "executable_command_count": len(executable_commands),
        }
        report_json_chain = build_recovery_progress_report_json_chain(progress)
        if report_json_chain:
            segment["report_json_chain"] = report_json_chain
        start_report_json = progress.get("start_report_json")
        if isinstance(start_report_json, str) and start_report_json:
            segment["start_report_json"] = str(
                pathlib.Path(start_report_json).expanduser().resolve(strict=False)
            )
        existing_root_report_json = progress.get("existing_root_report_json")
        if isinstance(existing_root_report_json, str) and existing_root_report_json:
            segment["existing_root_report_json"] = str(
                pathlib.Path(existing_root_report_json).expanduser().resolve(strict=False)
            )
        status = progress.get("status")
        if isinstance(status, str) and status:
            segment["status"] = status
        segments.append(segment)

    def append_candidate_command_segment(
        source: str,
        commands: object,
        *,
        target_report_json: object = None,
    ) -> None:
        if not isinstance(commands, list):
            return
        normalized_commands = filter_new_commands(commands)
        if not normalized_commands:
            return
        executable_commands = [
            build_executable_recovery_command(
                command,
                restore_missing_prior_family_chain_max_depth=restore_missing_prior_family_chain_max_depth,
            )
            for command in normalized_commands
        ]
        segment: dict[str, object] = {
            "source": source,
            "source_names": [source],
            "segment_kind": "candidate_commands",
            "commands": normalized_commands,
            "command_count": len(normalized_commands),
            "executable_commands": executable_commands,
            "executable_command_count": len(executable_commands),
            "ambiguous": len(normalized_commands) > 1,
        }
        if isinstance(target_report_json, str) and target_report_json:
            segment["target_report_json"] = str(
                pathlib.Path(target_report_json).expanduser().resolve(strict=False)
            )
        segments.append(segment)

    def collect_preferred_progress_follow_on_recorded_commands(
        target_report_json: object,
    ) -> list[str]:
        if not isinstance(preferred_recovery_progress, dict):
            return []
        if not isinstance(target_report_json, str) or not target_report_json:
            return []

        resolved_target_report_json = str(
            pathlib.Path(target_report_json).expanduser().resolve(strict=False)
        )
        resolved_current_target_report_json = (
            str(pathlib.Path(current_target_report_json).expanduser().resolve(strict=False))
            if isinstance(current_target_report_json, (str, pathlib.Path))
            else None
        )
        if not resolved_current_target_report_json:
            return []
        preferred_start_report_json = preferred_recovery_progress.get("start_report_json")
        if (
            not isinstance(preferred_start_report_json, str)
            or str(pathlib.Path(preferred_start_report_json).expanduser().resolve(strict=False))
            != resolved_current_target_report_json
        ):
            return []

        follow_on_commands: list[str] = []
        for step in normalize_recovery_progress_plan_steps(preferred_recovery_progress):
            if str(step.get("source") or "recorded") == "inferred_local_split_bundle":
                continue
            command = step.get("command")
            if not isinstance(command, str) or not command:
                continue

            prerequisite_report_json = step.get("prior_family_report_json")
            if not isinstance(prerequisite_report_json, str) or not prerequisite_report_json:
                command_details = extract_recorded_recovery_command_details(command)
                if not isinstance(command_details, dict):
                    continue
                prerequisite_report_json = str(command_details.get("prior_family_report_json") or "")
            if not prerequisite_report_json:
                continue

            resolved_prerequisite_report_json = str(
                pathlib.Path(prerequisite_report_json).expanduser().resolve(strict=False)
            )
            if resolved_prerequisite_report_json != resolved_target_report_json:
                continue
            target_family_report_json = step.get("target_family_report_json")
            if not isinstance(target_family_report_json, str) or not target_family_report_json:
                continue
            resolved_step_target_family_report_json = str(
                pathlib.Path(target_family_report_json).expanduser().resolve(strict=False)
            )
            if resolved_step_target_family_report_json != resolved_current_target_report_json:
                continue

            if resolved_target_report_json == resolved_current_target_report_json:
                continue
            follow_on_commands.append(command)

        return follow_on_commands

    def should_fold_preferred_progress_into_blocked_report_candidates(
        target_report_json: object,
    ) -> bool:
        return has_same_target_progress_handoff_shape(
            blocked_report_diagnostics,
            preferred_recovery_progress,
            current_target_report_json=current_target_report_json,
        )

    def merge_consecutive_candidate_segments_by_target_report() -> None:
        merged_segments: list[dict[str, object]] = []

        def normalize_source_names(segment: dict[str, object]) -> list[str]:
            source_names = segment.get("source_names")
            normalized_source_names: list[str] = []
            if isinstance(source_names, list):
                normalized_source_names.extend(
                    source_name
                    for source_name in source_names
                    if isinstance(source_name, str) and source_name
                )
            if not normalized_source_names:
                source = segment.get("source")
                if isinstance(source, str) and source:
                    normalized_source_names.append(source)
            return normalized_source_names

        def normalize_string_list(values: object) -> list[str]:
            if not isinstance(values, list):
                return []
            return [value for value in values if isinstance(value, str) and value]

        for raw_segment in segments:
            segment = dict(raw_segment)
            target_report_json = segment.get("target_report_json")
            if (
                segment.get("segment_kind") != "candidate_commands"
                or not isinstance(target_report_json, str)
                or not target_report_json
                or not merged_segments
            ):
                merged_segments.append(segment)
                continue

            previous_segment = merged_segments[-1]
            previous_target_report_json = previous_segment.get("target_report_json")
            if (
                previous_segment.get("segment_kind") != "candidate_commands"
                or previous_target_report_json != target_report_json
            ):
                merged_segments.append(segment)
                continue

            merged_source_names: list[str] = []
            for source_name in [
                *normalize_source_names(previous_segment),
                *normalize_source_names(segment),
            ]:
                if source_name not in merged_source_names:
                    merged_source_names.append(source_name)
            previous_segment["source"] = "prior_family_recovery_blocked_report_command_candidates"
            previous_segment["source_names"] = merged_source_names

            merged_commands: list[str] = []
            for command in [
                *normalize_string_list(previous_segment.get("commands")),
                *normalize_string_list(segment.get("commands")),
            ]:
                if command not in merged_commands:
                    merged_commands.append(command)
            previous_segment["commands"] = merged_commands
            previous_segment["command_count"] = len(merged_commands)

            merged_executable_commands: list[str] = []
            for command in [
                *normalize_string_list(previous_segment.get("executable_commands")),
                *normalize_string_list(segment.get("executable_commands")),
            ]:
                if command not in merged_executable_commands:
                    merged_executable_commands.append(command)
            previous_segment["executable_commands"] = merged_executable_commands
            previous_segment["executable_command_count"] = len(merged_executable_commands)
            previous_segment["ambiguous"] = len(merged_commands) > 1 or bool(
                previous_segment.get("ambiguous")
            ) or bool(segment.get("ambiguous"))

        segments[:] = merged_segments

    append_progress_segment(
        "prior_family_recovery_blocked_report_recovery",
        blocked_report_recovery_progress,
    )
    if isinstance(blocked_report_diagnostics, dict):
        blocked_report_target_report_json = blocked_report_diagnostics.get(
            "missing_prior_family_report_json"
        )
        append_candidate_command_segment(
            "prior_family_recovery_blocked_report_recorded_recovery_commands",
            [
                *(
                    blocked_report_diagnostics.get("recorded_recovery_commands")
                    if isinstance(blocked_report_diagnostics.get("recorded_recovery_commands"), list)
                    else []
                ),
                *(
                    collect_preferred_progress_follow_on_recorded_commands(
                        blocked_report_target_report_json
                    )
                    if should_fold_preferred_progress_into_blocked_report_candidates(
                        blocked_report_target_report_json
                    )
                    else []
                ),
            ],
            target_report_json=blocked_report_target_report_json,
        )
        append_candidate_command_segment(
            "prior_family_recovery_blocked_report_inferred_local_rebuild_commands",
            blocked_report_diagnostics.get("inferred_local_rebuild_commands"),
            target_report_json=blocked_report_target_report_json,
        )
    append_progress_segment("prior_family_recovery", preferred_recovery_progress)

    merge_consecutive_candidate_segments_by_target_report()
    annotate_prior_family_reconstruction_segments(segments)

    return segments


def collect_prior_family_reconstruction_segment_prerequisite_report_jsons(
    segment: dict[str, object],
) -> list[str]:
    prerequisite_report_jsons: list[str] = []
    seen_paths: set[str] = set()

    def append_path(path_value: object) -> None:
        if not isinstance(path_value, str) or not path_value:
            return
        resolved_path = str(pathlib.Path(path_value).expanduser().resolve(strict=False))
        if resolved_path in seen_paths:
            return
        seen_paths.add(resolved_path)
        prerequisite_report_jsons.append(resolved_path)

    commands = segment.get("commands")
    if isinstance(commands, list):
        for command in commands:
            if not isinstance(command, str) or not command:
                continue
            command_details = extract_recorded_recovery_command_details(command)
            if not isinstance(command_details, dict):
                continue
            append_path(command_details.get("prior_family_report_json"))

    return prerequisite_report_jsons


def collect_prior_family_reconstruction_segment_produced_report_jsons(
    segment: dict[str, object],
) -> list[str]:
    produced_report_jsons: list[str] = []
    seen_paths: set[str] = set()

    def append_path(path_value: object) -> None:
        if not isinstance(path_value, str) or not path_value:
            return
        resolved_path = str(pathlib.Path(path_value).expanduser().resolve(strict=False))
        if resolved_path in seen_paths:
            return
        seen_paths.add(resolved_path)
        produced_report_jsons.append(resolved_path)

    report_json_chain = segment.get("report_json_chain")
    if isinstance(report_json_chain, list) and len(report_json_chain) > 1:
        for report_json in report_json_chain[1:]:
            append_path(report_json)

    append_path(segment.get("target_report_json"))
    return produced_report_jsons


def collect_prior_family_reconstruction_segment_manual_intervention_reasons(
    segment: dict[str, object],
) -> list[str]:
    reasons: list[str] = []
    if bool(segment.get("ambiguous")):
        reasons.append("manual_choice_required")
    blocked_prerequisite_report_jsons = segment.get("blocked_prerequisite_report_jsons")
    if isinstance(blocked_prerequisite_report_jsons, list) and blocked_prerequisite_report_jsons:
        reasons.append("missing_prerequisite_report")
    return reasons



def annotate_prior_family_reconstruction_segments(
    segments: list[dict[str, object]],
) -> None:
    available_report_jsons: set[str] = set()
    prefix_is_auto_runnable = True

    for segment in segments:
        confirmed_existing_report_jsons: set[str] = set()
        existing_root_report_json = segment.get("existing_root_report_json")
        if isinstance(existing_root_report_json, str) and existing_root_report_json:
            confirmed_existing_report_jsons.add(
                str(pathlib.Path(existing_root_report_json).expanduser().resolve(strict=False))
            )

        prerequisite_report_jsons = collect_prior_family_reconstruction_segment_prerequisite_report_jsons(
            segment
        )
        if prerequisite_report_jsons:
            segment["prerequisite_report_jsons"] = prerequisite_report_jsons

        produced_report_jsons = collect_prior_family_reconstruction_segment_produced_report_jsons(segment)
        if produced_report_jsons:
            segment["produced_report_jsons"] = produced_report_jsons

        missing_prerequisite_report_jsons = [
            report_json
            for report_json in prerequisite_report_jsons
            if report_json not in confirmed_existing_report_jsons
            if report_json not in available_report_jsons
            and not pathlib.Path(report_json).exists()
        ]
        if missing_prerequisite_report_jsons:
            segment["blocked_prerequisite_report_jsons"] = missing_prerequisite_report_jsons

        manual_intervention_reasons = (
            collect_prior_family_reconstruction_segment_manual_intervention_reasons(segment)
        )
        if manual_intervention_reasons:
            segment["manual_intervention_reasons"] = manual_intervention_reasons
        manual_intervention_required = bool(manual_intervention_reasons)
        if manual_intervention_required:
            segment["manual_intervention_required"] = True

        auto_runnable = prefix_is_auto_runnable and not manual_intervention_required
        segment["auto_runnable"] = auto_runnable

        if auto_runnable:
            available_report_jsons.update(produced_report_jsons)
        if manual_intervention_required:
            prefix_is_auto_runnable = False



def collect_prior_family_reconstruction_segment_step_handoffs(
    segment: dict[str, object] | None,
) -> list[dict[str, object]]:
    if not isinstance(segment, dict):
        return []

    executable_commands = segment.get("executable_commands")
    raw_commands = executable_commands if isinstance(executable_commands, list) else segment.get("commands")
    commands = [
        command for command in raw_commands if isinstance(command, str) and command
    ] if isinstance(raw_commands, list) else []

    prerequisite_report_jsons = segment.get("prerequisite_report_jsons")
    normalized_prerequisite_report_jsons = [
        report_json
        for report_json in prerequisite_report_jsons
        if isinstance(report_json, str) and report_json
    ] if isinstance(prerequisite_report_jsons, list) else []

    produced_report_jsons = segment.get("produced_report_jsons")
    normalized_produced_report_jsons = [
        report_json
        for report_json in produced_report_jsons
        if isinstance(report_json, str) and report_json
    ] if isinstance(produced_report_jsons, list) else []

    blocked_prerequisite_report_jsons = segment.get("blocked_prerequisite_report_jsons")
    normalized_blocked_prerequisite_report_jsons = {
        report_json
        for report_json in blocked_prerequisite_report_jsons
        if isinstance(report_json, str) and report_json
    } if isinstance(blocked_prerequisite_report_jsons, list) else set()

    source = str(segment.get("source") or "")
    source_names = segment.get("source_names")
    normalized_source_names = [
        source_name for source_name in source_names if isinstance(source_name, str) and source_name
    ] if isinstance(source_names, list) else []
    target_report_json = segment.get("target_report_json")
    normalized_target_report_json = (
        str(target_report_json) if isinstance(target_report_json, str) and target_report_json else ""
    )

    handoff_count = max(
        len(commands),
        len(normalized_prerequisite_report_jsons),
        len(normalized_produced_report_jsons),
    )
    if handoff_count <= 0:
        return []

    step_handoffs: list[dict[str, object]] = []
    for handoff_index in range(handoff_count):
        handoff: dict[str, object] = {"step_index": handoff_index + 1}
        if source:
            handoff["source"] = source
        if normalized_source_names:
            handoff["source_names"] = normalized_source_names
        if handoff_index < len(commands):
            handoff["command"] = commands[handoff_index]
        if handoff_index < len(normalized_prerequisite_report_jsons):
            prerequisite_report_json = normalized_prerequisite_report_jsons[handoff_index]
            handoff["prerequisite_report_json"] = prerequisite_report_json
            if prerequisite_report_json in normalized_blocked_prerequisite_report_jsons:
                handoff["blocked_prerequisite_report_json"] = prerequisite_report_json
        if handoff_index < len(normalized_produced_report_jsons):
            produced_report_json = normalized_produced_report_jsons[handoff_index]
            handoff["produced_report_json"] = produced_report_json
        if normalized_target_report_json:
            produced_report_json = handoff.get("produced_report_json")
            if produced_report_json != normalized_target_report_json:
                handoff["target_report_json"] = normalized_target_report_json
        step_handoffs.append(handoff)

    return step_handoffs



def summarize_first_prior_family_reconstruction_manual_intervention(
    reconstruction_segments: Sequence[dict[str, object]],
) -> dict[str, object] | None:
    auto_runnable_command_count_before = 0

    for index, raw_segment in enumerate(reconstruction_segments, start=1):
        segment = raw_segment if isinstance(raw_segment, dict) else {}
        executable_commands = segment.get("executable_commands")
        if not isinstance(executable_commands, list):
            executable_commands = []
        normalized_executable_commands = [
            command for command in executable_commands if isinstance(command, str) and command
        ]
        manual_intervention_reasons = segment.get("manual_intervention_reasons")
        if not isinstance(manual_intervention_reasons, list) or not manual_intervention_reasons:
            manual_intervention_reasons = (
                collect_prior_family_reconstruction_segment_manual_intervention_reasons(segment)
            )
        manual_intervention_required = bool(segment.get("manual_intervention_required")) or bool(
            manual_intervention_reasons
        )
        if manual_intervention_required:
            manual_intervention_summary: dict[str, object] = {
                "segment_index": index,
                "source": str(segment.get("source") or f"segment_{index}"),
                "manual_choice_required": bool(segment.get("ambiguous")),
                "auto_runnable_command_count_before": auto_runnable_command_count_before,
            }
            source_names = segment.get("source_names")
            normalized_source_names: list[str] = []
            if isinstance(source_names, list) and source_names:
                normalized_source_names = [
                    source_name
                    for source_name in source_names
                    if isinstance(source_name, str) and source_name
                ]
            if not normalized_source_names:
                normalized_source_names = [str(segment.get("source") or f"segment_{index}")]
            if normalized_source_names:
                manual_intervention_summary["source_names"] = normalized_source_names
            status = segment.get("status")
            if isinstance(status, str) and status:
                manual_intervention_summary["status"] = status
            else:
                manual_intervention_summary["status"] = "blocked"
            command_count = int(segment.get("command_count") or 0)
            if command_count > 0:
                manual_intervention_summary["command_count"] = command_count
            if normalized_executable_commands:
                manual_intervention_summary["executable_commands"] = normalized_executable_commands
                manual_intervention_summary["executable_command_count"] = len(
                    normalized_executable_commands
                )
            if manual_intervention_reasons:
                manual_intervention_summary["reasons"] = [
                    reason for reason in manual_intervention_reasons if isinstance(reason, str) and reason
                ]
            prerequisite_report_jsons = segment.get("prerequisite_report_jsons")
            normalized_prerequisite_report_jsons: list[str] = []
            if isinstance(prerequisite_report_jsons, list) and prerequisite_report_jsons:
                normalized_prerequisite_report_jsons = [
                    report_json
                    for report_json in prerequisite_report_jsons
                    if isinstance(report_json, str) and report_json
                ]
                if normalized_prerequisite_report_jsons:
                    manual_intervention_summary["prerequisite_report_jsons"] = (
                        normalized_prerequisite_report_jsons
                    )
                    manual_intervention_summary["prerequisite_report_json_count"] = len(
                        normalized_prerequisite_report_jsons
                    )
            produced_report_jsons = segment.get("produced_report_jsons")
            normalized_produced_report_jsons: list[str] = []
            if isinstance(produced_report_jsons, list) and produced_report_jsons:
                normalized_produced_report_jsons = [
                    report_json
                    for report_json in produced_report_jsons
                    if isinstance(report_json, str) and report_json
                ]
                if normalized_produced_report_jsons:
                    manual_intervention_summary["produced_report_jsons"] = (
                        normalized_produced_report_jsons
                    )
                    manual_intervention_summary["produced_report_json_count"] = len(
                        normalized_produced_report_jsons
                    )
            report_json_chain = segment.get("report_json_chain")
            report_json_chain_values: list[str] = []
            if isinstance(report_json_chain, list) and report_json_chain:
                report_json_chain_values = [
                    report_json
                    for report_json in report_json_chain
                    if isinstance(report_json, str) and report_json
                ]
            elif normalized_prerequisite_report_jsons or normalized_produced_report_jsons:
                seen_report_jsons: set[str] = set()
                for report_json in [
                    *normalized_prerequisite_report_jsons,
                    *normalized_produced_report_jsons,
                ]:
                    if report_json in seen_report_jsons:
                        continue
                    seen_report_jsons.add(report_json)
                    report_json_chain_values.append(report_json)
            if report_json_chain_values:
                manual_intervention_summary["report_json_chain"] = report_json_chain_values
                report_json_chain_summary = render_report_json_chain(report_json_chain_values)
                if report_json_chain_summary is not None:
                    if command_count > 0:
                        report_json_chain_summary += f" ({command_count} command(s))"
                    manual_intervention_summary[
                        "report_json_chain_summary"
                    ] = report_json_chain_summary
                manual_intervention_summary.update(
                    summarize_manual_intervention_report_json_chain_details(
                        report_json_chain_values
                    )
                )
            target_report_json = segment.get("target_report_json")
            if isinstance(target_report_json, str) and target_report_json:
                manual_intervention_summary["target_report_json"] = target_report_json
                target_report_json_exists = report_json_path_exists(target_report_json)
                if target_report_json_exists is not None:
                    manual_intervention_summary["target_report_json_exists"] = target_report_json_exists
            blocked_prerequisite_report_jsons = segment.get("blocked_prerequisite_report_jsons")
            if (
                isinstance(blocked_prerequisite_report_jsons, list)
                and blocked_prerequisite_report_jsons
            ):
                normalized_blocked_prerequisite_report_jsons = [
                    report_json
                    for report_json in blocked_prerequisite_report_jsons
                    if isinstance(report_json, str) and report_json
                ]
                manual_intervention_summary["blocked_prerequisite_report_jsons"] = (
                    normalized_blocked_prerequisite_report_jsons
                )
                manual_intervention_summary[
                    "primary_blocked_prerequisite_report_json"
                ] = normalized_blocked_prerequisite_report_jsons[0]
                primary_blocked_prerequisite_report_json_exists = report_json_path_exists(
                    normalized_blocked_prerequisite_report_jsons[0]
                )
                if primary_blocked_prerequisite_report_json_exists is not None:
                    manual_intervention_summary[
                        "primary_blocked_prerequisite_report_json_exists"
                    ] = primary_blocked_prerequisite_report_json_exists
            step_handoffs = collect_prior_family_reconstruction_segment_step_handoffs(segment)
            if step_handoffs:
                manual_intervention_summary["step_handoffs"] = step_handoffs
                manual_intervention_summary["step_handoff_count"] = len(step_handoffs)
            return manual_intervention_summary
        segment_auto_runnable = segment.get("auto_runnable")
        if not isinstance(segment_auto_runnable, bool):
            segment_auto_runnable = True
        if segment_auto_runnable:
            auto_runnable_command_count_before += len(normalized_executable_commands)

    return None



def copy_prior_family_reconstruction_summary_fields(
    summary: dict[str, object],
    prior_family_report_json: pathlib.Path,
    preferred_recovery_progress: dict[str, object] | None,
    blocked_report_diagnostics: dict[str, object] | None,
    blocked_report_recovery_progress: dict[str, object] | None,
    *,
    restore_missing_prior_family_chain_max_depth: int,
) -> None:
    reconstruction_segments = collect_prior_family_reconstruction_segments(
        preferred_recovery_progress,
        blocked_report_diagnostics,
        blocked_report_recovery_progress,
        current_target_report_json=prior_family_report_json,
        restore_missing_prior_family_chain_max_depth=restore_missing_prior_family_chain_max_depth,
    )
    summary["prior_family_recovery_reconstruction_segments"] = reconstruction_segments
    summary["prior_family_recovery_reconstruction_present"] = bool(reconstruction_segments)

    reconstruction_commands: list[str] = []
    reconstruction_executable_commands: list[str] = []
    reconstruction_auto_runnable_commands: list[str] = []
    ambiguous_segment_count = 0
    manual_intervention_segment_count = 0
    for segment in reconstruction_segments:
        if bool(segment.get("ambiguous")):
            ambiguous_segment_count += 1
        if bool(segment.get("manual_intervention_required")):
            manual_intervention_segment_count += 1
        commands = segment.get("commands")
        if not isinstance(commands, list):
            commands = []
        for command in commands:
            if isinstance(command, str) and command:
                reconstruction_commands.append(command)
        executable_commands = segment.get("executable_commands")
        if not isinstance(executable_commands, list):
            executable_commands = []
        for command in executable_commands:
            if isinstance(command, str) and command:
                reconstruction_executable_commands.append(command)
                if bool(segment.get("auto_runnable")):
                    reconstruction_auto_runnable_commands.append(command)
    summary["prior_family_recovery_reconstruction_commands"] = reconstruction_commands
    summary["prior_family_recovery_reconstruction_command_count"] = len(reconstruction_commands)
    summary["prior_family_recovery_reconstruction_executable_commands"] = reconstruction_executable_commands
    summary["prior_family_recovery_reconstruction_executable_command_count"] = len(
        reconstruction_executable_commands
    )
    summary["prior_family_recovery_reconstruction_auto_runnable_commands"] = (
        reconstruction_auto_runnable_commands
    )
    summary["prior_family_recovery_reconstruction_auto_runnable_command_count"] = len(
        reconstruction_auto_runnable_commands
    )
    summary["prior_family_recovery_reconstruction_ambiguous_segment_count"] = ambiguous_segment_count
    summary["prior_family_recovery_reconstruction_manual_intervention_segment_count"] = (
        manual_intervention_segment_count
    )
    summary["prior_family_recovery_reconstruction_requires_manual_choice"] = ambiguous_segment_count > 0
    summary["prior_family_recovery_reconstruction_requires_manual_intervention"] = (
        manual_intervention_segment_count > 0
    )
    first_manual_intervention = summarize_first_prior_family_reconstruction_manual_intervention(
        reconstruction_segments
    )
    if isinstance(first_manual_intervention, dict):
        summary[
            "prior_family_recovery_reconstruction_first_manual_intervention_segment_index"
        ] = int(first_manual_intervention.get("segment_index") or 0)
        summary[
            "prior_family_recovery_reconstruction_first_manual_intervention_source"
        ] = str(first_manual_intervention.get("source") or "")
        source_names = first_manual_intervention.get("source_names")
        if isinstance(source_names, list) and source_names:
            normalized_source_names = [
                source_name for source_name in source_names if isinstance(source_name, str) and source_name
            ]
            if normalized_source_names:
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_source_names"
                ] = normalized_source_names
        summary[
            "prior_family_recovery_reconstruction_first_manual_intervention_manual_choice_required"
        ] = bool(first_manual_intervention.get("manual_choice_required"))
        summary[
            "prior_family_recovery_reconstruction_first_manual_intervention_auto_runnable_command_count_before"
        ] = int(first_manual_intervention.get("auto_runnable_command_count_before") or 0)
        status = first_manual_intervention.get("status")
        if isinstance(status, str) and status:
            summary[
                "prior_family_recovery_reconstruction_first_manual_intervention_status"
            ] = status
        command_count = first_manual_intervention.get("command_count")
        if command_count is not None:
            summary[
                "prior_family_recovery_reconstruction_first_manual_intervention_command_count"
            ] = int(command_count or 0)
        report_json_chain_summary = first_manual_intervention.get("report_json_chain_summary")
        if isinstance(report_json_chain_summary, str) and report_json_chain_summary:
            summary[
                "prior_family_recovery_reconstruction_first_manual_intervention_report_json_chain_summary"
            ] = report_json_chain_summary
        report_json_chain = first_manual_intervention.get("report_json_chain")
        if isinstance(report_json_chain, list) and report_json_chain:
            normalized_report_json_chain = [
                report_json
                for report_json in report_json_chain
                if isinstance(report_json, str) and report_json
            ]
            if normalized_report_json_chain:
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_report_json_chain"
                ] = normalized_report_json_chain
        report_json_chain_count = first_manual_intervention.get("report_json_chain_count")
        if report_json_chain_count is not None:
            summary[
                "prior_family_recovery_reconstruction_first_manual_intervention_report_json_chain_count"
            ] = int(report_json_chain_count or 0)
        root_report_json = first_manual_intervention.get("root_report_json")
        if isinstance(root_report_json, str) and root_report_json:
            summary[
                "prior_family_recovery_reconstruction_first_manual_intervention_root_report_json"
            ] = root_report_json
            summary[
                "prior_family_recovery_reconstruction_first_manual_intervention_root_report_json_exists"
            ] = bool(first_manual_intervention.get("root_report_json_exists"))
        first_candidate_limit_report_json_index = first_manual_intervention.get(
            "first_candidate_limit_report_json_index"
        )
        if first_candidate_limit_report_json_index is not None:
            summary[
                "prior_family_recovery_reconstruction_first_manual_intervention_first_candidate_limit_report_json_index"
            ] = int(first_candidate_limit_report_json_index or 0)
        first_candidate_limit_report_json = first_manual_intervention.get(
            "first_candidate_limit_report_json"
        )
        if isinstance(first_candidate_limit_report_json, str) and first_candidate_limit_report_json:
            summary[
                "prior_family_recovery_reconstruction_first_manual_intervention_first_candidate_limit_report_json"
            ] = first_candidate_limit_report_json
        summary[
            "prior_family_recovery_reconstruction_first_manual_intervention_bundle_summary_detour_present"
        ] = bool(first_manual_intervention.get("bundle_summary_detour_present"))
        bundle_summary_detour_report_jsons = first_manual_intervention.get(
            "bundle_summary_detour_report_jsons"
        )
        if isinstance(bundle_summary_detour_report_jsons, list) and bundle_summary_detour_report_jsons:
            normalized_bundle_summary_detour_report_jsons = [
                report_json
                for report_json in bundle_summary_detour_report_jsons
                if isinstance(report_json, str) and report_json
            ]
            if normalized_bundle_summary_detour_report_jsons:
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_bundle_summary_detour_report_jsons"
                ] = normalized_bundle_summary_detour_report_jsons
        first_non_monotonic_report_json_pair = first_manual_intervention.get(
            "first_non_monotonic_report_json_pair"
        )
        if isinstance(first_non_monotonic_report_json_pair, list) and first_non_monotonic_report_json_pair:
            normalized_first_non_monotonic_report_json_pair = [
                report_json
                for report_json in first_non_monotonic_report_json_pair
                if isinstance(report_json, str) and report_json
            ]
            if normalized_first_non_monotonic_report_json_pair:
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_first_non_monotonic_report_json_pair"
                ] = normalized_first_non_monotonic_report_json_pair
        prerequisite_report_json_count = first_manual_intervention.get(
            "prerequisite_report_json_count"
        )
        if prerequisite_report_json_count is not None:
            summary[
                "prior_family_recovery_reconstruction_first_manual_intervention_prerequisite_report_json_count"
            ] = int(prerequisite_report_json_count or 0)
        prerequisite_report_jsons = first_manual_intervention.get("prerequisite_report_jsons")
        if isinstance(prerequisite_report_jsons, list) and prerequisite_report_jsons:
            normalized_prerequisite_report_jsons = [
                report_json
                for report_json in prerequisite_report_jsons
                if isinstance(report_json, str) and report_json
            ]
            if normalized_prerequisite_report_jsons:
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_prerequisite_report_jsons"
                ] = normalized_prerequisite_report_jsons
        produced_report_json_count = first_manual_intervention.get(
            "produced_report_json_count"
        )
        if produced_report_json_count is not None:
            summary[
                "prior_family_recovery_reconstruction_first_manual_intervention_produced_report_json_count"
            ] = int(produced_report_json_count or 0)
        produced_report_jsons = first_manual_intervention.get("produced_report_jsons")
        if isinstance(produced_report_jsons, list) and produced_report_jsons:
            normalized_produced_report_jsons = [
                report_json
                for report_json in produced_report_jsons
                if isinstance(report_json, str) and report_json
            ]
            if normalized_produced_report_jsons:
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_produced_report_jsons"
                ] = normalized_produced_report_jsons
        reasons = first_manual_intervention.get("reasons")
        if isinstance(reasons, list) and reasons:
            summary[
                "prior_family_recovery_reconstruction_first_manual_intervention_reasons"
            ] = reasons
        target_report_json = first_manual_intervention.get("target_report_json")
        if isinstance(target_report_json, str) and target_report_json:
            summary[
                "prior_family_recovery_reconstruction_first_manual_intervention_target_report_json"
            ] = target_report_json
            summary[
                "prior_family_recovery_reconstruction_first_manual_intervention_target_report_json_exists"
            ] = bool(first_manual_intervention.get("target_report_json_exists"))
        executable_commands = first_manual_intervention.get("executable_commands")
        if isinstance(executable_commands, list) and executable_commands:
            normalized_executable_commands = [
                command for command in executable_commands if isinstance(command, str) and command
            ]
            if normalized_executable_commands:
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_executable_commands"
                ] = normalized_executable_commands
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_executable_command_count"
                ] = len(normalized_executable_commands)
        step_handoff_count = first_manual_intervention.get("step_handoff_count")
        if step_handoff_count is not None:
            summary[
                "prior_family_recovery_reconstruction_first_manual_intervention_step_handoff_count"
            ] = int(step_handoff_count or 0)
        step_handoffs = first_manual_intervention.get("step_handoffs")
        if isinstance(step_handoffs, list) and step_handoffs:
            normalized_step_handoffs: list[dict[str, object]] = []
            for raw_handoff in step_handoffs:
                if not isinstance(raw_handoff, dict):
                    continue
                normalized_handoff: dict[str, object] = {}
                step_index = raw_handoff.get("step_index")
                if step_index is not None:
                    normalized_handoff["step_index"] = int(step_index or 0)
                for key in (
                    "source",
                    "command",
                    "prerequisite_report_json",
                    "produced_report_json",
                    "target_report_json",
                    "blocked_prerequisite_report_json",
                ):
                    value = raw_handoff.get(key)
                    if isinstance(value, str) and value:
                        normalized_handoff[key] = value
                source_names = raw_handoff.get("source_names")
                if isinstance(source_names, list) and source_names:
                    normalized_source_names = [
                        source_name
                        for source_name in source_names
                        if isinstance(source_name, str) and source_name
                    ]
                    if normalized_source_names:
                        normalized_handoff["source_names"] = normalized_source_names
                if normalized_handoff:
                    normalized_step_handoffs.append(normalized_handoff)
            if normalized_step_handoffs:
                summary[
                    "prior_family_recovery_reconstruction_first_manual_intervention_step_handoffs"
                ] = normalized_step_handoffs
        blocked_prerequisite_report_jsons = first_manual_intervention.get(
            "blocked_prerequisite_report_jsons"
        )
        if (
            isinstance(blocked_prerequisite_report_jsons, list)
            and blocked_prerequisite_report_jsons
        ):
            summary[
                "prior_family_recovery_reconstruction_first_manual_intervention_blocked_prerequisite_report_jsons"
            ] = blocked_prerequisite_report_jsons
        primary_blocked_prerequisite_report_json = first_manual_intervention.get(
            "primary_blocked_prerequisite_report_json"
        )
        if (
            isinstance(primary_blocked_prerequisite_report_json, str)
            and primary_blocked_prerequisite_report_json
        ):
            summary[
                "prior_family_recovery_reconstruction_first_manual_intervention_primary_blocked_prerequisite_report_json"
            ] = primary_blocked_prerequisite_report_json
            summary[
                "prior_family_recovery_reconstruction_first_manual_intervention_primary_blocked_prerequisite_report_json_exists"
            ] = bool(first_manual_intervention.get("primary_blocked_prerequisite_report_json_exists"))


def build_prior_family_reconstruction_script_path(summary_path: pathlib.Path) -> pathlib.Path:
    summary_name = summary_path.name
    summary_suffix = "-live-guard-summary.json"
    if summary_name.endswith(summary_suffix):
        return summary_path.with_name(
            summary_name[: -len(summary_suffix)] + "-live-guard-reconstruction.sh"
        )
    return summary_path.with_name(summary_name + ".reconstruction.sh")


def build_prior_family_first_manual_intervention_summary_path(
    summary_path: pathlib.Path,
) -> pathlib.Path:
    summary_name = summary_path.name
    summary_suffix = "-live-guard-summary.json"
    if summary_name.endswith(summary_suffix):
        return summary_path.with_name(
            summary_name[: -len(summary_suffix)] + "-live-guard-first-manual-intervention.json"
        )
    return summary_path.with_name(summary_name + ".first-manual-intervention.json")


def normalize_recovery_progress_summary_payload(
    summary: dict[str, object],
    *,
    prefix: str,
    source_key: str,
    candidate_sources_key: str | None = None,
) -> dict[str, object] | None:
    payload: dict[str, object] = {}

    source = summary.get(source_key)
    if isinstance(source, str) and source:
        payload["source"] = source

    if candidate_sources_key is not None:
        candidate_sources = summary.get(candidate_sources_key)
        if isinstance(candidate_sources, list):
            normalized_candidate_sources = [
                source_name
                for source_name in candidate_sources
                if isinstance(source_name, str) and source_name
            ]
            if normalized_candidate_sources:
                payload["candidate_sources"] = normalized_candidate_sources

    for field_name in (
        "status",
        "start_report_json",
        "configured_max_depth",
        "existing_root_report_json",
        "blocked_report_json",
        "loop_report_json",
        "next_missing_report_json",
        "required_depth",
        "error_message",
        "terminal_state",
        "terminal_status",
        "terminal_report_json",
        "terminal_existing_root_report_json",
        "terminal_blocked_report_json",
        "terminal_loop_report_json",
        "terminal_probe_limit_report_json",
        "terminal_error_message",
        "terminal_iterations",
    ):
        value = summary.get(f"{prefix}{field_name}")
        if value is not None:
            payload[field_name] = value

    report_json_chain = summary.get(f"{prefix}report_json_chain")
    if isinstance(report_json_chain, list) and report_json_chain:
        normalized_report_json_chain = [
            report_json
            for report_json in report_json_chain
            if isinstance(report_json, str) and report_json
        ]
        if normalized_report_json_chain:
            payload["report_json_chain"] = normalized_report_json_chain

    report_json_chain_summary = summary.get(f"{prefix}report_json_chain_summary")
    if isinstance(report_json_chain_summary, str) and report_json_chain_summary:
        payload["report_json_chain_summary"] = report_json_chain_summary

    commands = summary.get(f"{prefix}commands")
    if isinstance(commands, list) and commands:
        normalized_commands = [command for command in commands if isinstance(command, str) and command]
        if normalized_commands:
            payload["commands"] = normalized_commands
            payload["command_count"] = len(normalized_commands)

    plan_step_count = summary.get(f"{prefix}plan_step_count")
    if plan_step_count is not None:
        payload["plan_step_count"] = int(plan_step_count or 0)

    step_source_counts = summary.get(f"{prefix}step_source_counts")
    if isinstance(step_source_counts, dict) and step_source_counts:
        normalized_step_source_counts: dict[str, int] = {}
        for source_name, count in step_source_counts.items():
            if not isinstance(source_name, str) or not source_name:
                continue
            try:
                normalized_step_source_counts[source_name] = int(count or 0)
            except (TypeError, ValueError):
                continue
        if normalized_step_source_counts:
            payload["step_source_counts"] = normalized_step_source_counts

    for field_name in (
        "recorded_target_family_report_jsons",
        "inferred_target_family_report_jsons",
    ):
        values = summary.get(f"{prefix}{field_name}")
        if isinstance(values, list) and values:
            normalized_values = [value for value in values if isinstance(value, str) and value]
            if normalized_values:
                payload[field_name] = normalized_values

    raw_plan_steps = summary.get(f"{prefix}plan_steps")
    if isinstance(raw_plan_steps, list) and raw_plan_steps:
        normalized_plan_steps: list[dict[str, object]] = []
        for raw_step in raw_plan_steps:
            if not isinstance(raw_step, dict):
                continue
            normalized_step: dict[str, object] = {}
            for field_name in (
                "source",
                "helper_name",
                "command",
                "prior_family_report_json",
                "output_prefix",
                "target_family_report_json",
            ):
                value = raw_step.get(field_name)
                if isinstance(value, str) and value:
                    normalized_step[field_name] = value
            if normalized_step:
                normalized_plan_steps.append(normalized_step)
        if normalized_plan_steps:
            payload["plan_steps"] = normalized_plan_steps

    return payload or None


def normalize_blocked_report_diagnostics_summary_payload(
    summary: dict[str, object],
) -> dict[str, object] | None:
    payload: dict[str, object] = {}

    for field_name in BLOCKED_REPORT_DIAGNOSTICS_SCALAR_FIELDS:
        value = summary.get(f"prior_family_recovery_blocked_report_{field_name}")
        if value is not None:
            payload[field_name] = value

    for field_name in BLOCKED_REPORT_DIAGNOSTICS_LIST_FIELDS:
        value = summary.get(f"prior_family_recovery_blocked_report_{field_name}")
        if isinstance(value, list):
            payload[field_name] = list(value)

    for field_name in BLOCKED_REPORT_DIAGNOSTICS_RECORD_LIST_FIELDS:
        value = summary.get(f"prior_family_recovery_blocked_report_{field_name}")
        if not isinstance(value, list):
            continue
        normalized_records = [
            normalized_record
            for normalized_record in (
                normalize_recorded_recovery_command_record(record, relative_to=REPO_ROOT)
                for record in value
            )
            if normalized_record is not None
        ]
        if normalized_records:
            payload[field_name] = normalized_records

    return payload or None


def resolve_blocked_report_mixed_source_merge_present(summary: dict[str, object]) -> bool:
    explicit_value = summary.get("prior_family_recovery_blocked_report_mixed_source_merge_present")
    if explicit_value is not None:
        return bool(explicit_value)

    selected_source_names = summary.get("prior_family_recovery_blocked_report_selected_source_names")
    if isinstance(selected_source_names, list):
        normalized_selected_source_names = [
            source_name
            for source_name in selected_source_names
            if isinstance(source_name, str) and source_name
        ]
        if len(normalized_selected_source_names) > 1:
            return True

    merge_status = summary.get("prior_family_recovery_blocked_report_merge_status")
    if isinstance(merge_status, str) and merge_status and merge_status != "single_source":
        return True

    for field_name in (
        "prior_family_recovery_blocked_report_mixed_source_command_merge_sources",
        "prior_family_recovery_blocked_report_mixed_source_recovery_progress_merge_sources",
    ):
        merge_sources = summary.get(field_name)
        if isinstance(merge_sources, list) and any(
            isinstance(source_name, str) and source_name for source_name in merge_sources
        ):
            return True

    merge_field_names_by_source = summary.get(
        "prior_family_recovery_blocked_report_merge_field_names_by_source"
    )
    if isinstance(merge_field_names_by_source, dict):
        normalized_source_names = [
            source_name
            for source_name, field_names in merge_field_names_by_source.items()
            if isinstance(source_name, str)
            and source_name
            and isinstance(field_names, list)
            and any(isinstance(field_name, str) and field_name for field_name in field_names)
        ]
        if len(normalized_source_names) > 1:
            return True

    return False


def render_prior_family_first_manual_intervention_summary(
    *,
    summary_path: pathlib.Path,
    prior_family_report_json: pathlib.Path,
    summary: dict[str, object],
) -> dict[str, object] | None:
    segment_index = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_segment_index"
    )
    if segment_index is None:
        return None

    manual_choice_required = bool(
        summary.get(
            "prior_family_recovery_reconstruction_first_manual_intervention_manual_choice_required"
        )
    )
    reasons = summary.get("prior_family_recovery_reconstruction_first_manual_intervention_reasons")
    if not isinstance(reasons, list):
        reasons = []
    normalized_reasons = [reason for reason in reasons if isinstance(reason, str) and reason]
    checkpoint_status = (
        normalized_reasons[0]
        if normalized_reasons
        else ("manual_choice_required" if manual_choice_required else "manual_intervention_required")
    )

    payload: dict[str, object] = {
        "summary_json_path": str(summary_path),
        "requested_prior_family_report_json": str(prior_family_report_json),
        "checkpoint_status": checkpoint_status,
        "segment_index": int(segment_index or 0),
        "source": str(
            summary.get("prior_family_recovery_reconstruction_first_manual_intervention_source") or ""
        ),
        "manual_choice_required": manual_choice_required,
        "auto_runnable_command_count_before": int(
            summary.get(
                "prior_family_recovery_reconstruction_first_manual_intervention_auto_runnable_command_count_before"
            )
            or 0
        ),
        "reconstruction_requires_manual_choice": bool(
            summary.get("prior_family_recovery_reconstruction_requires_manual_choice")
        ),
        "reconstruction_requires_manual_intervention": bool(
            summary.get("prior_family_recovery_reconstruction_requires_manual_intervention")
        ),
        "reconstruction_auto_runnable_command_count": int(
            summary.get("prior_family_recovery_reconstruction_auto_runnable_command_count") or 0
        ),
        "reconstruction_executable_command_count": int(
            summary.get("prior_family_recovery_reconstruction_executable_command_count") or 0
        ),
        "reconstruction_segment_count": int(
            len(summary.get("prior_family_recovery_reconstruction_segments") or [])
        ),
    }
    if "prior_family_report_exists" in summary:
        payload["requested_prior_family_report_exists"] = bool(
            summary.get("prior_family_report_exists")
        )
    source_names = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_source_names"
    )
    if isinstance(source_names, list) and source_names:
        normalized_source_names = [
            source_name for source_name in source_names if isinstance(source_name, str) and source_name
        ]
        if normalized_source_names:
            payload["source_names"] = normalized_source_names
    status = summary.get("prior_family_recovery_reconstruction_first_manual_intervention_status")
    if isinstance(status, str) and status:
        payload["status"] = status
    command_count = summary.get("prior_family_recovery_reconstruction_first_manual_intervention_command_count")
    if command_count is not None:
        payload["command_count"] = int(command_count or 0)
    report_json_chain_summary = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_report_json_chain_summary"
    )
    if isinstance(report_json_chain_summary, str) and report_json_chain_summary:
        payload["report_json_chain_summary"] = report_json_chain_summary
    report_json_chain = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_report_json_chain"
    )
    if isinstance(report_json_chain, list) and report_json_chain:
        normalized_report_json_chain = [
            report_json for report_json in report_json_chain if isinstance(report_json, str) and report_json
        ]
        if normalized_report_json_chain:
            payload["report_json_chain"] = normalized_report_json_chain
    report_json_chain_count = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_report_json_chain_count"
    )
    if report_json_chain_count is not None:
        payload["report_json_chain_count"] = int(report_json_chain_count or 0)
    root_report_json = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_root_report_json"
    )
    if isinstance(root_report_json, str) and root_report_json:
        payload["root_report_json"] = root_report_json
        payload["root_report_json_exists"] = bool(
            summary.get(
                "prior_family_recovery_reconstruction_first_manual_intervention_root_report_json_exists"
            )
        )
    first_candidate_limit_report_json_index = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_first_candidate_limit_report_json_index"
    )
    if first_candidate_limit_report_json_index is not None:
        payload["first_candidate_limit_report_json_index"] = int(
            first_candidate_limit_report_json_index or 0
        )
    first_candidate_limit_report_json = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_first_candidate_limit_report_json"
    )
    if isinstance(first_candidate_limit_report_json, str) and first_candidate_limit_report_json:
        payload["first_candidate_limit_report_json"] = first_candidate_limit_report_json
    payload["bundle_summary_detour_present"] = bool(
        summary.get(
            "prior_family_recovery_reconstruction_first_manual_intervention_bundle_summary_detour_present"
        )
    )
    bundle_summary_detour_report_jsons = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_bundle_summary_detour_report_jsons"
    )
    if isinstance(bundle_summary_detour_report_jsons, list) and bundle_summary_detour_report_jsons:
        normalized_bundle_summary_detour_report_jsons = [
            report_json
            for report_json in bundle_summary_detour_report_jsons
            if isinstance(report_json, str) and report_json
        ]
        if normalized_bundle_summary_detour_report_jsons:
            payload["bundle_summary_detour_report_jsons"] = normalized_bundle_summary_detour_report_jsons
    first_non_monotonic_report_json_pair = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_first_non_monotonic_report_json_pair"
    )
    if isinstance(first_non_monotonic_report_json_pair, list) and first_non_monotonic_report_json_pair:
        normalized_first_non_monotonic_report_json_pair = [
            report_json
            for report_json in first_non_monotonic_report_json_pair
            if isinstance(report_json, str) and report_json
        ]
        if normalized_first_non_monotonic_report_json_pair:
            payload[
                "first_non_monotonic_report_json_pair"
            ] = normalized_first_non_monotonic_report_json_pair
    prerequisite_report_json_count = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_prerequisite_report_json_count"
    )
    if prerequisite_report_json_count is not None:
        payload["prerequisite_report_json_count"] = int(prerequisite_report_json_count or 0)
    prerequisite_report_jsons = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_prerequisite_report_jsons"
    )
    if isinstance(prerequisite_report_jsons, list) and prerequisite_report_jsons:
        normalized_prerequisite_report_jsons = [
            report_json
            for report_json in prerequisite_report_jsons
            if isinstance(report_json, str) and report_json
        ]
        if normalized_prerequisite_report_jsons:
            payload["prerequisite_report_jsons"] = normalized_prerequisite_report_jsons
    produced_report_json_count = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_produced_report_json_count"
    )
    if produced_report_json_count is not None:
        payload["produced_report_json_count"] = int(produced_report_json_count or 0)
    produced_report_jsons = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_produced_report_jsons"
    )
    if isinstance(produced_report_jsons, list) and produced_report_jsons:
        normalized_produced_report_jsons = [
            report_json
            for report_json in produced_report_jsons
            if isinstance(report_json, str) and report_json
        ]
        if normalized_produced_report_jsons:
            payload["produced_report_jsons"] = normalized_produced_report_jsons
    if normalized_reasons:
        payload["reasons"] = normalized_reasons

    target_report_json = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_target_report_json"
    )
    if isinstance(target_report_json, str) and target_report_json:
        payload["target_report_json"] = target_report_json
        target_report_json_exists = summary.get(
            "prior_family_recovery_reconstruction_first_manual_intervention_target_report_json_exists"
        )
        if target_report_json_exists is None:
            target_report_json_exists = report_json_path_exists(target_report_json)
        if target_report_json_exists is not None:
            payload["target_report_json_exists"] = bool(target_report_json_exists)

    executable_commands = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_executable_commands"
    )
    if isinstance(executable_commands, list) and executable_commands:
        normalized_executable_commands = [
            command for command in executable_commands if isinstance(command, str) and command
        ]
        if normalized_executable_commands:
            payload["executable_commands"] = normalized_executable_commands
            payload["executable_command_count"] = len(normalized_executable_commands)

    step_handoff_count = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_step_handoff_count"
    )
    if step_handoff_count is not None:
        payload["step_handoff_count"] = int(step_handoff_count or 0)

    step_handoffs = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_step_handoffs"
    )
    if isinstance(step_handoffs, list) and step_handoffs:
        normalized_step_handoffs: list[dict[str, object]] = []
        for raw_handoff in step_handoffs:
            if not isinstance(raw_handoff, dict):
                continue
            normalized_handoff: dict[str, object] = {}
            step_index = raw_handoff.get("step_index")
            if step_index is not None:
                normalized_handoff["step_index"] = int(step_index or 0)
            for key in (
                "source",
                "command",
                "prerequisite_report_json",
                "produced_report_json",
                "target_report_json",
                "blocked_prerequisite_report_json",
            ):
                value = raw_handoff.get(key)
                if isinstance(value, str) and value:
                    normalized_handoff[key] = value
            source_names = raw_handoff.get("source_names")
            if isinstance(source_names, list) and source_names:
                normalized_source_names = [
                    source_name for source_name in source_names if isinstance(source_name, str) and source_name
                ]
                if normalized_source_names:
                    normalized_handoff["source_names"] = normalized_source_names
            if normalized_handoff:
                normalized_step_handoffs.append(normalized_handoff)
        if normalized_step_handoffs:
            payload["step_handoffs"] = normalized_step_handoffs

    blocked_prerequisite_report_jsons = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_blocked_prerequisite_report_jsons"
    )
    if isinstance(blocked_prerequisite_report_jsons, list) and blocked_prerequisite_report_jsons:
        normalized_blocked_prerequisite_report_jsons = [
            report_json
            for report_json in blocked_prerequisite_report_jsons
            if isinstance(report_json, str) and report_json
        ]
        if normalized_blocked_prerequisite_report_jsons:
            payload["blocked_prerequisite_report_jsons"] = normalized_blocked_prerequisite_report_jsons

    primary_blocked_prerequisite_report_json = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_primary_blocked_prerequisite_report_json"
    )
    if (
        isinstance(primary_blocked_prerequisite_report_json, str)
        and primary_blocked_prerequisite_report_json
    ):
        payload[
            "primary_blocked_prerequisite_report_json"
        ] = primary_blocked_prerequisite_report_json
        primary_blocked_prerequisite_report_json_exists = summary.get(
            "prior_family_recovery_reconstruction_first_manual_intervention_primary_blocked_prerequisite_report_json_exists"
        )
        if primary_blocked_prerequisite_report_json_exists is None:
            primary_blocked_prerequisite_report_json_exists = report_json_path_exists(
                primary_blocked_prerequisite_report_json
            )
        if primary_blocked_prerequisite_report_json_exists is not None:
            payload["primary_blocked_prerequisite_report_json_exists"] = bool(
                primary_blocked_prerequisite_report_json_exists
            )

    reconstruction_script_path = summary.get("prior_family_recovery_reconstruction_script_path")
    if isinstance(reconstruction_script_path, str) and reconstruction_script_path:
        payload["reconstruction_script_path"] = reconstruction_script_path

    recovery_document_path = summary.get("prior_family_recovery_document_path")
    if isinstance(recovery_document_path, str) and recovery_document_path:
        payload["recovery_document_path"] = recovery_document_path

    blocked_report_json = summary.get("prior_family_recovery_blocked_report_json")
    if isinstance(blocked_report_json, str) and blocked_report_json:
        payload["blocked_report_json"] = blocked_report_json
    blocked_report_diagnostics_source = summary.get(
        "prior_family_recovery_blocked_report_diagnostics_source"
    )
    if isinstance(blocked_report_diagnostics_source, str) and blocked_report_diagnostics_source:
        payload["blocked_report_diagnostics_source"] = blocked_report_diagnostics_source
    blocked_report_diagnostics_candidate_sources = summary.get(
        "prior_family_recovery_blocked_report_diagnostics_candidate_sources"
    )
    if isinstance(blocked_report_diagnostics_candidate_sources, list):
        payload["blocked_report_diagnostics_candidate_sources"] = [
            source_name
            for source_name in blocked_report_diagnostics_candidate_sources
            if isinstance(source_name, str) and source_name
        ]
    blocked_report_recovery_progress_source = summary.get(
        "prior_family_recovery_blocked_report_recovery_progress_source"
    )
    if (
        isinstance(blocked_report_recovery_progress_source, str)
        and blocked_report_recovery_progress_source
    ):
        payload["blocked_report_recovery_progress_source"] = blocked_report_recovery_progress_source
    blocked_report_recovery_progress_candidate_sources = summary.get(
        "prior_family_recovery_blocked_report_recovery_progress_candidate_sources"
    )
    if isinstance(blocked_report_recovery_progress_candidate_sources, list):
        payload["blocked_report_recovery_progress_candidate_sources"] = [
            source_name
            for source_name in blocked_report_recovery_progress_candidate_sources
            if isinstance(source_name, str) and source_name
        ]
    blocked_report_diagnostics_payload = normalize_blocked_report_diagnostics_summary_payload(summary)
    if blocked_report_diagnostics_payload is not None:
        payload["blocked_report_diagnostics"] = blocked_report_diagnostics_payload
    blocked_report_recovery_progress_payload = normalize_recovery_progress_summary_payload(
        summary,
        prefix="prior_family_recovery_blocked_report_recovery_",
        source_key="prior_family_recovery_blocked_report_recovery_progress_source",
        candidate_sources_key="prior_family_recovery_blocked_report_recovery_progress_candidate_sources",
    )
    if blocked_report_recovery_progress_payload is not None:
        payload["blocked_report_recovery_progress"] = blocked_report_recovery_progress_payload

    blocked_report_merge_status = summary.get("prior_family_recovery_blocked_report_merge_status")
    if isinstance(blocked_report_merge_status, str) and blocked_report_merge_status:
        payload["blocked_report_merge_status"] = blocked_report_merge_status
    blocked_report_merge_summary = summary.get("prior_family_recovery_blocked_report_merge_summary")
    if isinstance(blocked_report_merge_summary, str) and blocked_report_merge_summary:
        payload["blocked_report_merge_summary"] = blocked_report_merge_summary
    blocked_report_selected_source_names = summary.get(
        "prior_family_recovery_blocked_report_selected_source_names"
    )
    if isinstance(blocked_report_selected_source_names, list):
        payload["blocked_report_selected_source_names"] = [
            source_name
            for source_name in blocked_report_selected_source_names
            if isinstance(source_name, str) and source_name
        ]
    blocked_report_mixed_source_command_merge_sources = summary.get(
        "prior_family_recovery_blocked_report_mixed_source_command_merge_sources"
    )
    if isinstance(blocked_report_mixed_source_command_merge_sources, list):
        payload["blocked_report_mixed_source_command_merge_sources"] = [
            source_name
            for source_name in blocked_report_mixed_source_command_merge_sources
            if isinstance(source_name, str) and source_name
        ]
    blocked_report_mixed_source_recovery_progress_merge_sources = summary.get(
        "prior_family_recovery_blocked_report_mixed_source_recovery_progress_merge_sources"
    )
    if isinstance(blocked_report_mixed_source_recovery_progress_merge_sources, list):
        payload["blocked_report_mixed_source_recovery_progress_merge_sources"] = [
            source_name
            for source_name in blocked_report_mixed_source_recovery_progress_merge_sources
            if isinstance(source_name, str) and source_name
        ]
    blocked_report_merge_field_sources = summary.get(
        "prior_family_recovery_blocked_report_merge_field_sources"
    )
    if isinstance(blocked_report_merge_field_sources, dict):
        normalized_blocked_report_merge_field_sources = {
            field_name: source_name
            for field_name, source_name in blocked_report_merge_field_sources.items()
            if isinstance(field_name, str)
            and field_name
            and isinstance(source_name, str)
            and source_name
        }
        if normalized_blocked_report_merge_field_sources:
            payload["blocked_report_merge_field_sources"] = (
                normalized_blocked_report_merge_field_sources
            )
    blocked_report_merge_field_names_by_source = summary.get(
        "prior_family_recovery_blocked_report_merge_field_names_by_source"
    )
    if isinstance(blocked_report_merge_field_names_by_source, dict):
        normalized_blocked_report_merge_field_names_by_source: dict[str, list[str]] = {}
        for source_name, field_names in blocked_report_merge_field_names_by_source.items():
            if not isinstance(source_name, str) or not source_name or not isinstance(field_names, list):
                continue
            normalized_field_names = [
                field_name
                for field_name in field_names
                if isinstance(field_name, str) and field_name
            ]
            if normalized_field_names:
                normalized_blocked_report_merge_field_names_by_source[source_name] = (
                    normalized_field_names
                )
        if normalized_blocked_report_merge_field_names_by_source:
            payload["blocked_report_merge_field_names_by_source"] = (
                normalized_blocked_report_merge_field_names_by_source
            )
    payload["blocked_report_mixed_source_merge_present"] = (
        resolve_blocked_report_mixed_source_merge_present(summary)
    )

    return payload


def write_prior_family_first_manual_intervention_summary(
    *,
    summary_path: pathlib.Path,
    prior_family_report_json: pathlib.Path,
    summary: dict[str, object],
) -> pathlib.Path | None:
    payload = render_prior_family_first_manual_intervention_summary(
        summary_path=summary_path,
        prior_family_report_json=prior_family_report_json,
        summary=summary,
    )
    if payload is None:
        return None

    output_path = build_prior_family_first_manual_intervention_summary_path(summary_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return output_path


def render_prior_family_reconstruction_script(
    reconstruction_segments: Sequence[dict[str, object]],
    *,
    summary_path: pathlib.Path,
    prior_family_report_json: pathlib.Path,
) -> str:
    lines = [
        "#!/usr/bin/env bash",
        "set -euo pipefail",
        "",
        "# Generated by scripts/refresh_query_expand_broader_family_from_live_guard.py",
        f"# Summary JSON: {summary_path}",
        f"# Requested prior family report: {prior_family_report_json}",
    ]

    first_manual_intervention = summarize_first_prior_family_reconstruction_manual_intervention(
        reconstruction_segments
    )
    if isinstance(first_manual_intervention, dict):
        lines.append(
            "# First manual intervention checkpoint: "
            f"segment {int(first_manual_intervention.get('segment_index') or 0)} "
            f"({first_manual_intervention.get('source') or 'unknown'})"
        )
        lines.append(
            "# Auto-runnable commands before checkpoint: "
            f"{int(first_manual_intervention.get('auto_runnable_command_count_before') or 0)}"
        )
        status = first_manual_intervention.get("status")
        if isinstance(status, str) and status:
            lines.append(f"# Manual intervention segment status: {status}")
        command_count = first_manual_intervention.get("command_count")
        if command_count is not None:
            lines.append(
                "# Manual intervention segment command count: "
                f"{int(command_count or 0)}"
            )
        report_json_chain_summary = first_manual_intervention.get("report_json_chain_summary")
        if isinstance(report_json_chain_summary, str) and report_json_chain_summary:
            lines.append("# Manual intervention report chain: " + report_json_chain_summary)
        report_json_chain_count = first_manual_intervention.get("report_json_chain_count")
        if report_json_chain_count is not None:
            lines.append(
                "# Manual intervention report chain count: "
                f"{int(report_json_chain_count or 0)}"
            )
        root_report_json = first_manual_intervention.get("root_report_json")
        if isinstance(root_report_json, str) and root_report_json:
            lines.append(f"# Manual intervention root report: {root_report_json}")
            lines.append(
                "# Manual intervention root report exists: "
                f"{str(bool(first_manual_intervention.get('root_report_json_exists'))).lower()}"
            )
        first_candidate_limit_report_json_index = first_manual_intervention.get(
            "first_candidate_limit_report_json_index"
        )
        first_candidate_limit_report_json = first_manual_intervention.get(
            "first_candidate_limit_report_json"
        )
        if (
            first_candidate_limit_report_json_index is not None
            and isinstance(first_candidate_limit_report_json, str)
            and first_candidate_limit_report_json
        ):
            lines.append(
                "# First candidate-limit report entry: "
                f"step {int(first_candidate_limit_report_json_index or 0)} ({first_candidate_limit_report_json})"
            )
        bundle_summary_detour_report_jsons = first_manual_intervention.get(
            "bundle_summary_detour_report_jsons"
        )
        if isinstance(bundle_summary_detour_report_jsons, list) and bundle_summary_detour_report_jsons:
            lines.append(
                "# Bundle-summary detour reports: " + ", ".join(
                    str(report_json)
                    for report_json in bundle_summary_detour_report_jsons
                    if isinstance(report_json, str) and report_json
                )
            )
        first_non_monotonic_report_json_pair = first_manual_intervention.get(
            "first_non_monotonic_report_json_pair"
        )
        if (
            isinstance(first_non_monotonic_report_json_pair, list)
            and len(first_non_monotonic_report_json_pair) >= 2
        ):
            lines.append(
                "# First non-monotonic report pair: "
                f"{first_non_monotonic_report_json_pair[0]} -> {first_non_monotonic_report_json_pair[1]}"
            )
        reasons = first_manual_intervention.get("reasons")
        if isinstance(reasons, list) and reasons:
            lines.append("# Manual intervention reason(s): " + ", ".join(str(reason) for reason in reasons))
        if bool(first_manual_intervention.get("manual_choice_required")):
            lines.append("# Manual choice required: true")
        source_names = first_manual_intervention.get("source_names")
        normalized_source_names: list[str] = []
        if isinstance(source_names, list) and source_names:
            normalized_source_names = [
                source_name for source_name in source_names if isinstance(source_name, str) and source_name
            ]
        if normalized_source_names:
            lines.append(
                "# Manual intervention source names: " + ", ".join(normalized_source_names)
            )
            lines.append(
                "# Manual intervention mixed-source handoff: "
                + str(len(normalized_source_names) > 1).lower()
            )
        target_report_json = first_manual_intervention.get("target_report_json")
        if isinstance(target_report_json, str) and target_report_json:
            lines.append(f"# Manual intervention target report: {target_report_json}")
            lines.append(
                "# Manual intervention target report exists: "
                f"{str(bool(first_manual_intervention.get('target_report_json_exists'))).lower()}"
            )
        executable_commands = first_manual_intervention.get("executable_commands")
        if isinstance(executable_commands, list) and executable_commands:
            normalized_executable_commands = [
                str(command) for command in executable_commands if isinstance(command, str) and command
            ]
            if normalized_executable_commands:
                lines.append(
                    "# Manual intervention checkpoint executable command count: "
                    f"{len(normalized_executable_commands)}"
                )
                if (
                    len(normalized_executable_commands) == 1
                    and not bool(first_manual_intervention.get("manual_choice_required"))
                ):
                    lines.append(
                        "# Manual intervention checkpoint blocked command: "
                        f"{normalized_executable_commands[0]}"
                    )
                else:
                    lines.append("# Manual intervention checkpoint command(s):")
                    for command in normalized_executable_commands:
                        lines.append(f"#   {command}")
        primary_blocked_prerequisite_report_json = first_manual_intervention.get(
            "primary_blocked_prerequisite_report_json"
        )
        if (
            isinstance(primary_blocked_prerequisite_report_json, str)
            and primary_blocked_prerequisite_report_json
        ):
            lines.append(
                "# Primary blocked prerequisite report: "
                f"{primary_blocked_prerequisite_report_json}"
            )
            lines.append(
                "# Primary blocked prerequisite report exists: "
                f"{str(bool(first_manual_intervention.get('primary_blocked_prerequisite_report_json_exists'))).lower()}"
            )
        blocked_prerequisite_report_jsons = first_manual_intervention.get(
            "blocked_prerequisite_report_jsons"
        )
        if (
            isinstance(blocked_prerequisite_report_jsons, list)
            and blocked_prerequisite_report_jsons
        ):
            lines.append(
                "# Manual intervention missing prerequisite report(s): "
                + ", ".join(
                    str(report_json)
                    for report_json in blocked_prerequisite_report_jsons
                    if isinstance(report_json, str) and report_json
                )
            )
    lines.extend(
        [
            "# Unambiguous segments are directly runnable below.",
            "# Ambiguous segments stay commented and stop the script for manual choice.",
        ]
    )

    for index, raw_segment in enumerate(reconstruction_segments, start=1):
        segment = raw_segment if isinstance(raw_segment, dict) else {}
        source = str(segment.get("source") or f"segment_{index}")
        status = str(segment.get("status") or "")
        command_count = int(segment.get("command_count") or 0)
        executable_commands = segment.get("executable_commands")
        if not isinstance(executable_commands, list):
            executable_commands = []
        normalized_executable_commands = [
            command for command in executable_commands if isinstance(command, str) and command
        ]
        report_json_chain = segment.get("report_json_chain")
        target_report_json = segment.get("target_report_json")
        is_ambiguous = bool(segment.get("ambiguous"))
        blocked_prerequisite_report_jsons = segment.get("blocked_prerequisite_report_jsons")
        if not isinstance(blocked_prerequisite_report_jsons, list):
            blocked_prerequisite_report_jsons = []
        blocked_prerequisite_report_jsons = [
            report_json
            for report_json in blocked_prerequisite_report_jsons
            if isinstance(report_json, str) and report_json
        ]
        manual_intervention_required = bool(segment.get("manual_intervention_required"))

        lines.append("")
        header = f"# Segment {index}: source={source}; command_count={command_count}"
        source_names = segment.get("source_names")
        normalized_source_names = []
        if isinstance(source_names, list):
            normalized_source_names = [
                source_name for source_name in source_names if isinstance(source_name, str) and source_name
            ]
        if status:
            header += f"; status={status}"
        if is_ambiguous:
            header += "; manual_choice_required=true"
        if manual_intervention_required and not is_ambiguous:
            header += "; manual_intervention_required=true"
        lines.append(header)
        if len(normalized_source_names) > 1:
            lines.append("# Combined source names: " + ", ".join(normalized_source_names))
        if isinstance(report_json_chain, list) and report_json_chain:
            lines.append("# Report chain: " + " -> ".join(str(part) for part in report_json_chain))
        if isinstance(target_report_json, str) and target_report_json:
            lines.append(f"# Target report: {target_report_json}")
        if blocked_prerequisite_report_jsons:
            lines.append(
                "# Missing prerequisite report(s): "
                + ", ".join(blocked_prerequisite_report_jsons)
            )

        if is_ambiguous:
            lines.append("# Manual choice required: pick exactly one command below, run it yourself, then resume later segments.")
            for command in normalized_executable_commands:
                lines.append(f"#   {command}")
            lines.append(
                f'echo "manual choice required for reconstruction segment {index} ({source}); inspect the commented commands above" >&2'
            )
            lines.append("exit 1")
            continue

        if blocked_prerequisite_report_jsons:
            lines.append(
                "# Manual intervention required: reconstruct the missing prerequisite report(s) above before running these commands."
            )
            for command in normalized_executable_commands:
                lines.append(f"#   {command}")
            lines.append(
                f'echo "reconstruction segment {index} ({source}) still depends on missing prerequisite report(s): '
                + ", ".join(blocked_prerequisite_report_jsons)
                + '" >&2'
            )
            lines.append("exit 1")
            continue

        for command in normalized_executable_commands:
            lines.append(command)

    return "\n".join(lines) + "\n"


def write_prior_family_reconstruction_script(
    *,
    summary_path: pathlib.Path,
    prior_family_report_json: pathlib.Path,
    reconstruction_segments: Sequence[dict[str, object]],
) -> pathlib.Path | None:
    if not reconstruction_segments:
        return None

    script_path = build_prior_family_reconstruction_script_path(summary_path)
    script_content = render_prior_family_reconstruction_script(
        reconstruction_segments,
        summary_path=summary_path,
        prior_family_report_json=prior_family_report_json,
    )
    script_path.parent.mkdir(parents=True, exist_ok=True)
    script_path.write_text(script_content, encoding="utf-8")
    script_path.chmod(0o755)
    return script_path


def build_prior_family_recovery_document_path(summary_path: pathlib.Path) -> pathlib.Path:
    summary_name = summary_path.name
    summary_suffix = "-live-guard-summary.json"
    if summary_name.endswith(summary_suffix):
        return summary_path.with_name(summary_name[: -len(summary_suffix)] + "-live-guard-recovery.md")
    return summary_path.with_name(summary_name + ".recovery.md")


def render_prior_family_recovery_document(
    *,
    summary_path: pathlib.Path,
    prior_family_report_json: pathlib.Path,
    summary: dict[str, object],
) -> str:
    def append_optional_bullet(lines: list[str], label: str, value: object) -> None:
        if value is None:
            return
        if isinstance(value, str) and not value:
            return
        lines.append(f"- {label}: `{value}`")

    lines = [
        "# Prior family recovery handoff",
        "",
        f"- Summary JSON: `{summary_path}`",
        f"- Requested prior family report: `{prior_family_report_json}`",
        f"- Summary status: `{summary.get('status') or 'unknown'}`",
        f"- Restore missing prior family chain requested: `{bool(summary.get('restore_missing_prior_family_chain_requested'))}`",
        f"- Restore missing prior family chain max depth: `{int(summary.get('restore_missing_prior_family_chain_max_depth') or 0)}`",
    ]
    append_optional_bullet(lines, "Recovery progress source", summary.get("prior_family_recovery_progress_source"))
    append_optional_bullet(
        lines,
        "Blocked report diagnostics source",
        summary.get("prior_family_recovery_blocked_report_diagnostics_source"),
    )
    append_optional_bullet(
        lines,
        "Blocked report merge status",
        summary.get("prior_family_recovery_blocked_report_merge_status"),
    )
    append_optional_bullet(
        lines,
        "Blocked report merge summary",
        summary.get("prior_family_recovery_blocked_report_merge_summary"),
    )
    blocked_report_diagnostics_candidate_sources = summary.get(
        "prior_family_recovery_blocked_report_diagnostics_candidate_sources"
    )
    if (
        isinstance(blocked_report_diagnostics_candidate_sources, list)
        and blocked_report_diagnostics_candidate_sources
    ):
        lines.append(
            "- Blocked report diagnostics candidate sources: `"
            + " | ".join(
                str(source_name)
                for source_name in blocked_report_diagnostics_candidate_sources
                if isinstance(source_name, str) and source_name
            )
            + "`"
        )
    blocked_report_selected_source_names = summary.get(
        "prior_family_recovery_blocked_report_selected_source_names"
    )
    if isinstance(blocked_report_selected_source_names, list) and blocked_report_selected_source_names:
        lines.append(
            "- Blocked report selected source names: `"
            + " | ".join(
                str(source_name)
                for source_name in blocked_report_selected_source_names
                if isinstance(source_name, str) and source_name
            )
            + "`"
        )
    blocked_report_mixed_source_command_merge_sources = summary.get(
        "prior_family_recovery_blocked_report_mixed_source_command_merge_sources"
    )
    if (
        isinstance(blocked_report_mixed_source_command_merge_sources, list)
        and blocked_report_mixed_source_command_merge_sources
    ):
        lines.append(
            "- Blocked report mixed-source command merge sources: `"
            + " | ".join(
                str(source_name)
                for source_name in blocked_report_mixed_source_command_merge_sources
                if isinstance(source_name, str) and source_name
            )
            + "`"
        )
    blocked_report_mixed_source_recovery_progress_merge_sources = summary.get(
        "prior_family_recovery_blocked_report_mixed_source_recovery_progress_merge_sources"
    )
    if (
        isinstance(blocked_report_mixed_source_recovery_progress_merge_sources, list)
        and blocked_report_mixed_source_recovery_progress_merge_sources
    ):
        lines.append(
            "- Blocked report mixed-source recovery-progress merge sources: `"
            + " | ".join(
                str(source_name)
                for source_name in blocked_report_mixed_source_recovery_progress_merge_sources
                if isinstance(source_name, str) and source_name
            )
            + "`"
        )
    blocked_report_recovery_progress_candidate_sources = summary.get(
        "prior_family_recovery_blocked_report_recovery_progress_candidate_sources"
    )
    if (
        isinstance(blocked_report_recovery_progress_candidate_sources, list)
        and blocked_report_recovery_progress_candidate_sources
    ):
        lines.append(
            "- Blocked report recovery-progress candidate sources: `"
            + " | ".join(
                str(source_name)
                for source_name in blocked_report_recovery_progress_candidate_sources
                if isinstance(source_name, str) and source_name
            )
            + "`"
        )
    append_optional_bullet(
        lines,
        "Blocked report recovery progress source",
        summary.get("prior_family_recovery_blocked_report_recovery_progress_source"),
    )
    append_optional_bullet(lines, "Recovery status", summary.get("prior_family_recovery_status"))
    append_optional_bullet(lines, "Start report", summary.get("prior_family_recovery_start_report_json"))
    append_optional_bullet(lines, "Blocked report", summary.get("prior_family_recovery_blocked_report_json"))
    append_optional_bullet(lines, "Existing root report", summary.get("prior_family_recovery_existing_root_report_json"))
    append_optional_bullet(
        lines,
        "Report chain summary",
        summary.get("prior_family_recovery_report_json_chain_summary"),
    )
    append_optional_bullet(lines, "Recovery error", summary.get("prior_family_recovery_error"))
    append_optional_bullet(
        lines,
        "Reconstruction script",
        summary.get("prior_family_recovery_reconstruction_script_path"),
    )
    append_optional_bullet(
        lines,
        "First manual intervention summary",
        summary.get("prior_family_recovery_reconstruction_first_manual_intervention_summary_path"),
    )
    lines.append(
        "- Reconstruction requires manual choice: "
        f"`{bool(summary.get('prior_family_recovery_reconstruction_requires_manual_choice'))}`"
    )
    lines.append(
        "- Reconstruction requires manual intervention: "
        f"`{bool(summary.get('prior_family_recovery_reconstruction_requires_manual_intervention'))}`"
    )
    lines.append(
        "- Recovery plan step count: "
        f"`{int(summary.get('prior_family_recovery_plan_step_count') or 0)}`"
    )
    lines.append(
        "- Auto-runnable reconstruction command count: "
        f"`{int(summary.get('prior_family_recovery_reconstruction_auto_runnable_command_count') or 0)}`"
    )
    lines.append(
        "- Blocked report mixed-source merge present: "
        f"`{resolve_blocked_report_mixed_source_merge_present(summary)}`"
    )

    blocked_report_merge_field_sources = summary.get(
        "prior_family_recovery_blocked_report_merge_field_sources"
    )
    if isinstance(blocked_report_merge_field_sources, dict) and blocked_report_merge_field_sources:
        lines.append("")
        lines.append("## Blocked report merge field sources")
        lines.append("")
        for field_name, source_name in blocked_report_merge_field_sources.items():
            if isinstance(field_name, str) and field_name and isinstance(source_name, str) and source_name:
                lines.append(f"- `{field_name}` <- `{source_name}`")

    blocked_report_merge_field_names_by_source = summary.get(
        "prior_family_recovery_blocked_report_merge_field_names_by_source"
    )
    if (
        isinstance(blocked_report_merge_field_names_by_source, dict)
        and blocked_report_merge_field_names_by_source
    ):
        lines.append("")
        lines.append("## Blocked report merge field names by source")
        lines.append("")
        for source_name, field_names in blocked_report_merge_field_names_by_source.items():
            if not isinstance(source_name, str) or not source_name or not isinstance(field_names, list):
                continue
            normalized_field_names = [
                field_name for field_name in field_names if isinstance(field_name, str) and field_name
            ]
            if normalized_field_names:
                lines.append(
                    f"- `{source_name}`: `{' | '.join(normalized_field_names)}`"
                )

    first_manual_intervention_segment_index = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_segment_index"
    )
    if first_manual_intervention_segment_index is not None:
        lines.append(
            "- First manual intervention segment: "
            f"`{int(first_manual_intervention_segment_index or 0)}`"
        )
    first_manual_intervention_primary_blocked_prerequisite_report_json = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_primary_blocked_prerequisite_report_json"
    )
    if (
        isinstance(first_manual_intervention_primary_blocked_prerequisite_report_json, str)
        and first_manual_intervention_primary_blocked_prerequisite_report_json
    ):
        lines.append(
            "- Primary blocked prerequisite report: "
            f"`{first_manual_intervention_primary_blocked_prerequisite_report_json}`"
        )
    first_manual_intervention_source = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_source"
    )
    if isinstance(first_manual_intervention_source, str) and first_manual_intervention_source:
        lines.append(
            "- First manual intervention source: "
            f"`{first_manual_intervention_source}`"
        )
    first_manual_intervention_status = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_status"
    )
    if isinstance(first_manual_intervention_status, str) and first_manual_intervention_status:
        lines.append(
            "- First manual intervention status: "
            f"`{first_manual_intervention_status}`"
        )
    first_manual_intervention_command_count = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_command_count"
    )
    if first_manual_intervention_command_count is not None:
        lines.append(
            "- First manual intervention command count: "
            f"`{int(first_manual_intervention_command_count or 0)}`"
        )
    first_manual_intervention_report_json_chain_summary = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_report_json_chain_summary"
    )
    if (
        isinstance(first_manual_intervention_report_json_chain_summary, str)
        and first_manual_intervention_report_json_chain_summary
    ):
        lines.append(
            "- First manual intervention report chain: "
            f"`{first_manual_intervention_report_json_chain_summary}`"
        )
    first_manual_intervention_report_json_chain = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_report_json_chain"
    )
    if isinstance(first_manual_intervention_report_json_chain, list) and first_manual_intervention_report_json_chain:
        lines.append("- First manual intervention report chain entries:")
        for report_json in first_manual_intervention_report_json_chain:
            if isinstance(report_json, str) and report_json:
                lines.append(f"  - `{report_json}`")
    first_manual_intervention_report_json_chain_count = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_report_json_chain_count"
    )
    if first_manual_intervention_report_json_chain_count is not None:
        lines.append(
            "- First manual intervention report chain count: "
            f"`{int(first_manual_intervention_report_json_chain_count or 0)}`"
        )
    first_manual_intervention_root_report_json = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_root_report_json"
    )
    if (
        isinstance(first_manual_intervention_root_report_json, str)
        and first_manual_intervention_root_report_json
    ):
        lines.append(
            "- First manual intervention root report: "
            f"`{first_manual_intervention_root_report_json}`"
        )
        lines.append(
            "- First manual intervention root report exists: "
            f"`{str(bool(summary.get('prior_family_recovery_reconstruction_first_manual_intervention_root_report_json_exists'))).lower()}`"
        )
    first_candidate_limit_report_json_index = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_first_candidate_limit_report_json_index"
    )
    first_candidate_limit_report_json = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_first_candidate_limit_report_json"
    )
    if (
        first_candidate_limit_report_json_index is not None
        and isinstance(first_candidate_limit_report_json, str)
        and first_candidate_limit_report_json
    ):
        lines.append(
            "- First candidate-limit report entry: "
            f"`{int(first_candidate_limit_report_json_index or 0)}` (`{first_candidate_limit_report_json}`)"
        )
    if summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_bundle_summary_detour_present"
    ) is not None:
        lines.append(
            "- Bundle-summary detour present: "
            f"`{str(bool(summary.get('prior_family_recovery_reconstruction_first_manual_intervention_bundle_summary_detour_present'))).lower()}`"
        )
    bundle_summary_detour_report_jsons = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_bundle_summary_detour_report_jsons"
    )
    if isinstance(bundle_summary_detour_report_jsons, list) and bundle_summary_detour_report_jsons:
        lines.append("- Bundle-summary detour report(s):")
        for report_json in bundle_summary_detour_report_jsons:
            if isinstance(report_json, str) and report_json:
                lines.append(f"  - `{report_json}`")
    first_non_monotonic_report_json_pair = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_first_non_monotonic_report_json_pair"
    )
    if (
        isinstance(first_non_monotonic_report_json_pair, list)
        and len(first_non_monotonic_report_json_pair) >= 2
    ):
        lines.append(
            "- First non-monotonic report pair: "
            f"`{first_non_monotonic_report_json_pair[0]} -> {first_non_monotonic_report_json_pair[1]}`"
        )

    step_source_counts = summary.get("prior_family_recovery_step_source_counts")
    if isinstance(step_source_counts, dict) and step_source_counts:
        lines.append("")
        lines.append("## Recovery plan step source counts")
        lines.append("")
        for source_name, count in step_source_counts.items():
            lines.append(f"- `{source_name}`: `{count}`")

    report_json_chain = summary.get("prior_family_recovery_report_json_chain")
    if isinstance(report_json_chain, list) and report_json_chain:
        lines.append("")
        lines.append("## Recovery report chain")
        lines.append("")
        for index, report_json in enumerate(report_json_chain, start=1):
            lines.append(f"{index}. `{report_json}`")

    plan_steps = summary.get("prior_family_recovery_plan_steps")
    if isinstance(plan_steps, list) and plan_steps:
        lines.append("")
        lines.append("## Recovery plan steps")
        lines.append("")
        for index, raw_step in enumerate(plan_steps, start=1):
            step = raw_step if isinstance(raw_step, dict) else {}
            command = step.get("command")
            target_report_json = step.get("target_family_report_json")
            source = step.get("source")
            label_parts = [f"{index}."]
            if source:
                label_parts.append(f"[{source}]")
            if target_report_json:
                label_parts.append(f"target `{target_report_json}`")
            lines.append(" ".join(label_parts))
            if isinstance(command, str) and command:
                lines.append(f"   - command: `{command}`")

    first_manual_intervention_reasons = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_reasons"
    )
    first_manual_intervention_target_report_json = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_target_report_json"
    )
    first_manual_intervention_executable_commands = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_executable_commands"
    )
    first_manual_intervention_prerequisite_report_jsons = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_prerequisite_report_jsons"
    )
    first_manual_intervention_produced_report_jsons = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_produced_report_jsons"
    )
    first_manual_intervention_blocked_prerequisite_report_jsons = summary.get(
        "prior_family_recovery_reconstruction_first_manual_intervention_blocked_prerequisite_report_jsons"
    )
    if (
        first_manual_intervention_segment_index is not None
        or first_manual_intervention_source
        or first_manual_intervention_reasons
        or first_manual_intervention_target_report_json
        or first_manual_intervention_executable_commands
        or first_manual_intervention_primary_blocked_prerequisite_report_json
        or first_manual_intervention_blocked_prerequisite_report_jsons
    ):
        lines.append("")
        lines.append("## First manual intervention checkpoint")
        lines.append("")
        if first_manual_intervention_segment_index is not None:
            lines.append(
                "- Segment index: "
                f"`{int(first_manual_intervention_segment_index or 0)}`"
            )
        if isinstance(first_manual_intervention_source, str) and first_manual_intervention_source:
            lines.append(f"- Source: `{first_manual_intervention_source}`")
        first_manual_intervention_source_names = summary.get(
            "prior_family_recovery_reconstruction_first_manual_intervention_source_names"
        )
        normalized_first_manual_intervention_source_names: list[str] = []
        if isinstance(first_manual_intervention_source_names, list):
            normalized_first_manual_intervention_source_names = [
                source_name
                for source_name in first_manual_intervention_source_names
                if isinstance(source_name, str) and source_name
            ]
        first_manual_intervention_summary_path = summary.get(
            "prior_family_recovery_reconstruction_first_manual_intervention_summary_path"
        )
        if (
            isinstance(first_manual_intervention_summary_path, str)
            and first_manual_intervention_summary_path
        ):
            lines.append(
                f"- Checkpoint summary JSON: `{first_manual_intervention_summary_path}`"
            )
        if "prior_family_report_exists" in summary:
            lines.append(
                "- Requested prior family report exists: "
                f"`{bool(summary.get('prior_family_report_exists'))}`"
            )
        blocked_report_json = summary.get("prior_family_recovery_blocked_report_json")
        if isinstance(blocked_report_json, str) and blocked_report_json:
            lines.append(f"- Blocked report: `{blocked_report_json}`")
        blocked_report_diagnostics_source = summary.get(
            "prior_family_recovery_blocked_report_diagnostics_source"
        )
        if isinstance(blocked_report_diagnostics_source, str) and blocked_report_diagnostics_source:
            lines.append(
                "- Blocked report diagnostics source: "
                f"`{blocked_report_diagnostics_source}`"
            )
        if isinstance(first_manual_intervention_reasons, list) and first_manual_intervention_reasons:
            lines.append(
                "- Reason(s): `"
                + ", ".join(
                    str(reason) for reason in first_manual_intervention_reasons if isinstance(reason, str) and reason
                )
                + "`"
            )
        if normalized_first_manual_intervention_source_names:
            if len(normalized_first_manual_intervention_source_names) > 1:
                lines.append(
                    "- Combined source names: `"
                    + " | ".join(normalized_first_manual_intervention_source_names)
                    + "`"
                )
            lines.append(
                "- Source names: `"
                + " | ".join(normalized_first_manual_intervention_source_names)
                + "`"
            )
            lines.append(
                "- Mixed-source handoff: `"
                + str(len(normalized_first_manual_intervention_source_names) > 1)
                + "`"
            )
        lines.append(
            "- Manual choice required: "
            f"`{bool(summary.get('prior_family_recovery_reconstruction_first_manual_intervention_manual_choice_required'))}`"
        )
        lines.append(
            "- Auto-runnable commands before checkpoint: "
            f"`{int(summary.get('prior_family_recovery_reconstruction_first_manual_intervention_auto_runnable_command_count_before') or 0)}`"
        )
        first_manual_intervention_prerequisite_report_json_count = summary.get(
            "prior_family_recovery_reconstruction_first_manual_intervention_prerequisite_report_json_count"
        )
        if first_manual_intervention_prerequisite_report_json_count is not None:
            lines.append(
                "- Prerequisite report count: "
                f"`{int(first_manual_intervention_prerequisite_report_json_count or 0)}`"
            )
        if (
            isinstance(first_manual_intervention_prerequisite_report_jsons, list)
            and first_manual_intervention_prerequisite_report_jsons
        ):
            lines.append("- Prerequisite reports:")
            for report_json in first_manual_intervention_prerequisite_report_jsons:
                if isinstance(report_json, str) and report_json:
                    lines.append(f"  - `{report_json}`")
        first_manual_intervention_produced_report_json_count = summary.get(
            "prior_family_recovery_reconstruction_first_manual_intervention_produced_report_json_count"
        )
        if first_manual_intervention_produced_report_json_count is not None:
            lines.append(
                "- Produced report count: "
                f"`{int(first_manual_intervention_produced_report_json_count or 0)}`"
            )
        if (
            isinstance(first_manual_intervention_produced_report_jsons, list)
            and first_manual_intervention_produced_report_jsons
        ):
            lines.append("- Produced reports:")
            for report_json in first_manual_intervention_produced_report_jsons:
                if isinstance(report_json, str) and report_json:
                    lines.append(f"  - `{report_json}`")
        if (
            isinstance(first_manual_intervention_target_report_json, str)
            and first_manual_intervention_target_report_json
        ):
            lines.append(
                f"- Target report: `{first_manual_intervention_target_report_json}`"
            )
            lines.append(
                "- Target report exists: "
                f"`{str(bool(summary.get('prior_family_recovery_reconstruction_first_manual_intervention_target_report_json_exists'))).lower()}`"
            )
        if (
            isinstance(first_manual_intervention_executable_commands, list)
            and first_manual_intervention_executable_commands
        ):
            lines.append(
                "- Checkpoint executable command count: "
                f"`{int(summary.get('prior_family_recovery_reconstruction_first_manual_intervention_executable_command_count') or 0)}`"
            )
            lines.append("- Checkpoint executable command(s):")
            for command in first_manual_intervention_executable_commands:
                if isinstance(command, str) and command:
                    lines.append(f"  - `{command}`")
        if (
            isinstance(first_manual_intervention_primary_blocked_prerequisite_report_json, str)
            and first_manual_intervention_primary_blocked_prerequisite_report_json
        ):
            lines.append(
                "- Primary blocked prerequisite report: "
                f"`{first_manual_intervention_primary_blocked_prerequisite_report_json}`"
            )
            lines.append(
                "- Primary blocked prerequisite report exists: "
                f"`{str(bool(summary.get('prior_family_recovery_reconstruction_first_manual_intervention_primary_blocked_prerequisite_report_json_exists'))).lower()}`"
            )
        if (
            isinstance(first_manual_intervention_blocked_prerequisite_report_jsons, list)
            and first_manual_intervention_blocked_prerequisite_report_jsons
        ):
            lines.append("- Missing prerequisite reports:")
            for report_json in first_manual_intervention_blocked_prerequisite_report_jsons:
                if isinstance(report_json, str) and report_json:
                    lines.append(f"  - `{report_json}`")

    blocked_report_diagnostics = summary.get("prior_family_recovery_blocked_report_diagnostics")
    if isinstance(blocked_report_diagnostics, dict) and blocked_report_diagnostics:
        lines.append("")
        lines.append("## Blocked report diagnostics")
        lines.append("")
        missing_prior_family_report_json = blocked_report_diagnostics.get(
            "missing_prior_family_report_json"
        )
        if missing_prior_family_report_json:
            lines.append(
                f"- Missing prior family report: `{missing_prior_family_report_json}`"
            )
        dependency_chain_lines = blocked_report_diagnostics.get("dependency_chain_lines")
        if isinstance(dependency_chain_lines, list) and dependency_chain_lines:
            lines.append("")
            lines.append("### Dependency chain notes")
            lines.append("")
            for line in dependency_chain_lines:
                lines.append(f"- {line}")
        for field_name in (
            "recorded_recovery_commands",
            "inferred_local_rebuild_commands",
        ):
            commands = blocked_report_diagnostics.get(field_name)
            if not isinstance(commands, list) or not commands:
                continue
            lines.append("")
            lines.append(f"### {field_name}")
            lines.append("")
            for command in commands:
                lines.append(f"- `{command}`")

    blocked_report_recovery_progress = normalize_recovery_progress_summary_payload(
        summary,
        prefix="prior_family_recovery_blocked_report_recovery_",
        source_key="prior_family_recovery_blocked_report_recovery_progress_source",
        candidate_sources_key="prior_family_recovery_blocked_report_recovery_progress_candidate_sources",
    )
    if isinstance(blocked_report_recovery_progress, dict) and blocked_report_recovery_progress:
        lines.append("")
        lines.append("## Blocked report recovery progress")
        lines.append("")
        for label, field_name in (
            ("Source", "source"),
            ("Status", "status"),
            ("Start report", "start_report_json"),
            ("Blocked report", "blocked_report_json"),
            ("Existing root report", "existing_root_report_json"),
            ("Next missing report", "next_missing_report_json"),
            ("Report chain summary", "report_json_chain_summary"),
        ):
            value = blocked_report_recovery_progress.get(field_name)
            if value is not None and (not isinstance(value, str) or value):
                lines.append(f"- {label}: `{value}`")
        candidate_sources = blocked_report_recovery_progress.get("candidate_sources")
        if isinstance(candidate_sources, list) and candidate_sources:
            lines.append(
                "- Candidate sources: `"
                + " | ".join(
                    str(source_name)
                    for source_name in candidate_sources
                    if isinstance(source_name, str) and source_name
                )
                + "`"
            )
        if "plan_step_count" in blocked_report_recovery_progress:
            lines.append(
                "- Recovery plan step count: "
                f"`{int(blocked_report_recovery_progress.get('plan_step_count') or 0)}`"
            )
        report_json_chain = blocked_report_recovery_progress.get("report_json_chain")
        if isinstance(report_json_chain, list) and report_json_chain:
            lines.append("- Recovery report chain:")
            for report_json in report_json_chain:
                if isinstance(report_json, str) and report_json:
                    lines.append(f"  - `{report_json}`")
        step_source_counts = blocked_report_recovery_progress.get("step_source_counts")
        if isinstance(step_source_counts, dict) and step_source_counts:
            lines.append("- Recovery step source counts:")
            for source_name, count in step_source_counts.items():
                if isinstance(source_name, str) and source_name:
                    lines.append(f"  - `{source_name}`: `{int(count or 0)}`")
        plan_steps = blocked_report_recovery_progress.get("plan_steps")
        if isinstance(plan_steps, list) and plan_steps:
            lines.append("- Recovery plan steps:")
            for index, raw_step in enumerate(plan_steps, start=1):
                step = raw_step if isinstance(raw_step, dict) else {}
                source = step.get("source")
                target_report_json = step.get("target_family_report_json")
                label_parts = [f"  - {index}."]
                if isinstance(source, str) and source:
                    label_parts.append(f"[{source}]")
                if isinstance(target_report_json, str) and target_report_json:
                    label_parts.append(f"target `{target_report_json}`")
                lines.append(" ".join(label_parts))
                command = step.get("command")
                if isinstance(command, str) and command:
                    lines.append(f"    - command: `{command}`")

    reconstruction_segments = summary.get("prior_family_recovery_reconstruction_segments")
    if isinstance(reconstruction_segments, list) and reconstruction_segments:
        lines.append("")
        lines.append("## Reconstruction segments")
        lines.append("")
        for index, raw_segment in enumerate(reconstruction_segments, start=1):
            segment = raw_segment if isinstance(raw_segment, dict) else {}
            source = segment.get("source") or f"segment_{index}"
            status = segment.get("status") or ""
            command_count = int(segment.get("command_count") or 0)
            manual_choice = bool(segment.get("ambiguous"))
            header = f"### Segment {index} — `{source}`"
            lines.append(header)
            lines.append("")
            lines.append(f"- Status: `{status or 'unknown'}`")
            source_names = segment.get("source_names")
            if isinstance(source_names, list):
                normalized_source_names = [
                    source_name for source_name in source_names if isinstance(source_name, str) and source_name
                ]
                if len(normalized_source_names) > 1:
                    lines.append(
                        "- Combined source names: `" + " | ".join(normalized_source_names) + "`"
                    )
            lines.append(f"- Command count: `{command_count}`")
            lines.append(f"- Manual choice required: `{manual_choice}`")
            lines.append(
                f"- Manual intervention required: `{bool(segment.get('manual_intervention_required'))}`"
            )
            manual_intervention_reasons = segment.get("manual_intervention_reasons")
            if isinstance(manual_intervention_reasons, list) and manual_intervention_reasons:
                lines.append(
                    "- Manual intervention reason(s): `"
                    + ", ".join(
                        str(reason)
                        for reason in manual_intervention_reasons
                        if isinstance(reason, str) and reason
                    )
                    + "`"
                )
            lines.append(f"- Auto-runnable from script start: `{bool(segment.get('auto_runnable'))}`")
            target_report_json = segment.get("target_report_json")
            if target_report_json:
                lines.append(f"- Target report: `{target_report_json}`")
            blocked_prerequisite_report_jsons = segment.get("blocked_prerequisite_report_jsons")
            if isinstance(blocked_prerequisite_report_jsons, list) and blocked_prerequisite_report_jsons:
                lines.append("- Missing prerequisite reports:")
                for report_json in blocked_prerequisite_report_jsons:
                    lines.append(f"  - `{report_json}`")
            report_chain = segment.get("report_json_chain")
            if isinstance(report_chain, list) and report_chain:
                lines.append("- Report chain:")
                for report_json in report_chain:
                    lines.append(f"  - `{report_json}`")
            executable_commands = segment.get("executable_commands")
            if isinstance(executable_commands, list) and executable_commands:
                lines.append("- Executable commands:")
                for command in executable_commands:
                    lines.append(f"  - `{command}`")
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def write_prior_family_recovery_document(
    *,
    summary_path: pathlib.Path,
    prior_family_report_json: pathlib.Path,
    summary: dict[str, object],
) -> pathlib.Path:
    document_path = build_prior_family_recovery_document_path(summary_path)
    document_content = render_prior_family_recovery_document(
        summary_path=summary_path,
        prior_family_report_json=prior_family_report_json,
        summary=summary,
    )
    document_path.parent.mkdir(parents=True, exist_ok=True)
    document_path.write_text(document_content, encoding="utf-8")
    return document_path


def is_selectable_recovery_progress_candidate(progress: object) -> bool:
    return isinstance(progress, dict) and bool(
        progress.get("recovery_report_json_chain") or progress.get("status")
    )



def select_preferred_recovery_progress_candidate(
    *candidates: tuple[str, object],
) -> tuple[str, dict[str, object]] | None:
    for source_name, candidate in candidates:
        if is_selectable_recovery_progress_candidate(candidate) and candidate.get("recovery_report_json_chain"):
            return source_name, candidate
    for source_name, candidate in candidates:
        if is_selectable_recovery_progress_candidate(candidate):
            return source_name, candidate
    return None



def select_preferred_recovery_progress_for_summary(
    recovery_diagnostics: dict[str, object],
) -> tuple[str, dict[str, object]] | None:
    return select_preferred_recovery_progress_candidate(
        ("selected_recovery_progress", recovery_diagnostics.get("selected_recovery_progress")),
        ("inspection", recovery_diagnostics.get("inspection")),
        (
            "shared_candidate_prior_family_recovery_progress",
            recovery_diagnostics.get("shared_candidate_prior_family_recovery_progress"),
        ),
    )


def collect_recovery_progress_candidate_sources(
    recovery_diagnostics: dict[str, object],
) -> list[str]:
    candidate_sources: list[str] = []
    for source_name in (
        "selected_recovery_progress",
        "inspection",
        "shared_candidate_prior_family_recovery_progress",
    ):
        if is_selectable_recovery_progress_candidate(recovery_diagnostics.get(source_name)):
            candidate_sources.append(source_name)
    return candidate_sources


def is_meaningful_blocked_report_diagnostics_scalar(field_value: object) -> bool:
    if field_value is None:
        return False
    if isinstance(field_value, bool):
        return field_value
    if isinstance(field_value, (int, float)):
        return field_value > 0
    if isinstance(field_value, str):
        return bool(field_value.strip())
    return True



def is_selectable_blocked_report_diagnostics_candidate(diagnostics: object) -> bool:
    if not isinstance(diagnostics, dict):
        return False

    if is_meaningful_blocked_report_diagnostics_scalar(
        diagnostics.get("missing_prior_family_report_json")
    ):
        return True

    for field_name in (
        "recovery_command_candidate_count",
        "recorded_recovery_command_count",
        "inferred_local_rebuild_command_count",
    ):
        if is_meaningful_blocked_report_diagnostics_scalar(diagnostics.get(field_name)):
            return True

    for field_name in (
        "recorded_recovery_commands",
        "inferred_local_rebuild_commands",
        "dependency_chain_lines",
    ):
        field_value = diagnostics.get(field_name)
        if isinstance(field_value, list) and bool(field_value):
            return True

    return any(
        is_selectable_recovery_progress_candidate(diagnostics.get(field_name))
        for field_name in (
            "selected_recovery_progress",
            "shared_candidate_prior_family_recovery_progress",
        )
    )



def extract_blocked_report_diagnostics_from_progress(
    source_name: str,
    progress: object,
) -> tuple[str, dict[str, object]] | None:
    if not isinstance(progress, dict):
        return None

    blocked_report_diagnostics = progress.get("blocked_report_diagnostics")
    if is_selectable_blocked_report_diagnostics_candidate(blocked_report_diagnostics):
        return f"{source_name}.blocked_report_diagnostics", blocked_report_diagnostics

    terminal_blocked_report_diagnostics = progress.get("terminal_blocked_report_diagnostics")
    if is_selectable_blocked_report_diagnostics_candidate(terminal_blocked_report_diagnostics):
        return (
            f"{source_name}.terminal_blocked_report_diagnostics",
            terminal_blocked_report_diagnostics,
        )

    terminal_state = progress.get("terminal_state")
    if isinstance(terminal_state, dict):
        nested_blocked_report_diagnostics = terminal_state.get("blocked_report_diagnostics")
        if is_selectable_blocked_report_diagnostics_candidate(nested_blocked_report_diagnostics):
            return (
                f"{source_name}.terminal_state.blocked_report_diagnostics",
                nested_blocked_report_diagnostics,
            )

    return None


def collect_blocked_report_diagnostics_candidates_for_summary(
    recovery_diagnostics: dict[str, object],
    preferred_recovery_progress: tuple[str, dict[str, object]] | None,
) -> list[tuple[str, dict[str, object]]]:
    candidate_sources: list[tuple[str, dict[str, object]]] = []
    seen_sources: set[str] = set()

    candidate_progresses: list[tuple[str, object]] = []
    if preferred_recovery_progress is not None:
        candidate_progresses.append(preferred_recovery_progress)
    candidate_progresses.extend(
        [
            ("inspection", recovery_diagnostics.get("inspection")),
            ("selected_recovery_progress", recovery_diagnostics.get("selected_recovery_progress")),
            (
                "shared_candidate_prior_family_recovery_progress",
                recovery_diagnostics.get("shared_candidate_prior_family_recovery_progress"),
            ),
        ]
    )

    for source_name, candidate in candidate_progresses:
        blocked_report_diagnostics = extract_blocked_report_diagnostics_from_progress(source_name, candidate)
        if blocked_report_diagnostics is None:
            continue
        nested_source_name, nested_diagnostics = blocked_report_diagnostics
        if nested_source_name in seen_sources:
            continue
        seen_sources.add(nested_source_name)
        candidate_sources.append((nested_source_name, nested_diagnostics))

    return candidate_sources


BLOCKED_REPORT_DIAGNOSTICS_SCALAR_FIELDS = (
    "missing_prior_family_report_json",
    "missing_prior_family_report_exists",
    "recovery_command_candidate_count",
    "recorded_recovery_command_count",
    "inferred_local_rebuild_command_count",
)
BLOCKED_REPORT_DIAGNOSTICS_LIST_FIELDS = (
    "recorded_recovery_commands",
    "inferred_local_rebuild_commands",
    "dependency_chain_lines",
)
BLOCKED_REPORT_DIAGNOSTICS_RECORD_LIST_FIELDS = (
    "recorded_recovery_command_records",
)
BLOCKED_REPORT_DIAGNOSTICS_NESTED_PROGRESS_FIELDS = (
    "selected_recovery_progress",
    "shared_candidate_prior_family_recovery_progress",
)
BLOCKED_REPORT_DIAGNOSTICS_COMMAND_EVIDENCE_FIELDS = (
    "recovery_command_candidate_count",
    "recorded_recovery_command_count",
    "inferred_local_rebuild_command_count",
    "recorded_recovery_command_records",
    "recorded_recovery_commands",
    "inferred_local_rebuild_commands",
    "dependency_chain_lines",
)


def has_meaningful_blocked_report_diagnostics_command_evidence(
    diagnostics: dict[str, object] | None,
) -> bool:
    if not isinstance(diagnostics, dict):
        return False

    for field_name in (
        "recovery_command_candidate_count",
        "recorded_recovery_command_count",
        "inferred_local_rebuild_command_count",
    ):
        if is_meaningful_blocked_report_diagnostics_scalar(diagnostics.get(field_name)):
            return True

    for field_name in (
        "recorded_recovery_command_records",
        "recorded_recovery_commands",
        "inferred_local_rebuild_commands",
        "dependency_chain_lines",
    ):
        field_value = diagnostics.get(field_name)
        if isinstance(field_value, list) and field_value:
            return True

    return False


def has_complete_blocked_report_diagnostics_context_metadata(
    diagnostics: dict[str, object] | None,
) -> bool:
    if not isinstance(diagnostics, dict):
        return False

    missing_prior_family_report_json = diagnostics.get("missing_prior_family_report_json")
    if not isinstance(missing_prior_family_report_json, str) or not missing_prior_family_report_json:
        return False

    return isinstance(diagnostics.get("missing_prior_family_report_exists"), bool)


def normalize_blocked_report_diagnostics_list_field(
    field_name: str,
    values: object,
) -> list[str]:
    if not isinstance(values, list):
        return []

    normalized_values: list[str] = []
    seen_values: set[str] = set()
    for value in values:
        if not isinstance(value, str):
            continue
        stripped_value = value.strip()
        if not stripped_value:
            continue
        normalized_value = stripped_value
        if field_name == "dependency_chain_lines":
            normalized_value = value
        if normalized_value in seen_values:
            continue
        seen_values.add(normalized_value)
        normalized_values.append(normalized_value)

    return normalized_values


def merge_blocked_report_diagnostics_list_field(
    field_name: str,
    primary_values: object,
    fallback_values: object,
) -> list[str]:
    merged_values: list[str] = []
    seen_values: set[str] = set()

    for value_list in (primary_values, fallback_values):
        for value in normalize_blocked_report_diagnostics_list_field(field_name, value_list):
            if value in seen_values:
                continue
            seen_values.add(value)
            merged_values.append(value)

    return merged_values


def finalize_blocked_report_diagnostics_command_evidence(
    diagnostics: dict[str, object] | None,
) -> dict[str, object] | None:
    if not isinstance(diagnostics, dict):
        return diagnostics

    finalized_diagnostics = dict(diagnostics)

    normalized_recorded_recovery_command_records = merge_recorded_recovery_command_records(
        finalized_diagnostics.get("recorded_recovery_command_records"),
        [],
        relative_to=REPO_ROOT,
    )
    if normalized_recorded_recovery_command_records or isinstance(
        finalized_diagnostics.get("recorded_recovery_command_records"),
        list,
    ):
        finalized_diagnostics["recorded_recovery_command_records"] = (
            normalized_recorded_recovery_command_records
        )

    recorded_commands_from_records = [
        command
        for command in (
            record.get("command") for record in normalized_recorded_recovery_command_records
        )
        if isinstance(command, str) and normalize_recovery_command_text(command)
    ]
    recorded_recovery_commands = merge_blocked_report_diagnostics_list_field(
        "recorded_recovery_commands",
        finalized_diagnostics.get("recorded_recovery_commands"),
        recorded_commands_from_records,
    )
    inferred_local_rebuild_commands = normalize_blocked_report_diagnostics_list_field(
        "inferred_local_rebuild_commands",
        finalized_diagnostics.get("inferred_local_rebuild_commands"),
    )
    dependency_chain_lines = normalize_blocked_report_diagnostics_list_field(
        "dependency_chain_lines",
        finalized_diagnostics.get("dependency_chain_lines"),
    )

    for field_name, normalized_values in (
        ("recorded_recovery_commands", recorded_recovery_commands),
        ("inferred_local_rebuild_commands", inferred_local_rebuild_commands),
        ("dependency_chain_lines", dependency_chain_lines),
    ):
        if normalized_values or isinstance(finalized_diagnostics.get(field_name), list):
            finalized_diagnostics[field_name] = normalized_values

    def normalize_nonnegative_int(value: object) -> int:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return max(0, int(value))
        return 0

    current_recorded_recovery_command_count = normalize_nonnegative_int(
        finalized_diagnostics.get("recorded_recovery_command_count")
    )
    current_inferred_local_rebuild_command_count = normalize_nonnegative_int(
        finalized_diagnostics.get("inferred_local_rebuild_command_count")
    )
    current_recovery_command_candidate_count = normalize_nonnegative_int(
        finalized_diagnostics.get("recovery_command_candidate_count")
    )

    recorded_recovery_command_count = max(
        current_recorded_recovery_command_count,
        len(recorded_recovery_commands),
        len(normalized_recorded_recovery_command_records),
    )
    inferred_local_rebuild_command_count = max(
        current_inferred_local_rebuild_command_count,
        len(inferred_local_rebuild_commands),
    )
    recovery_command_candidate_count = max(
        current_recovery_command_candidate_count,
        recorded_recovery_command_count + inferred_local_rebuild_command_count,
    )

    for field_name, current_value, finalized_value in (
        (
            "recorded_recovery_command_count",
            finalized_diagnostics.get("recorded_recovery_command_count"),
            recorded_recovery_command_count,
        ),
        (
            "inferred_local_rebuild_command_count",
            finalized_diagnostics.get("inferred_local_rebuild_command_count"),
            inferred_local_rebuild_command_count,
        ),
        (
            "recovery_command_candidate_count",
            finalized_diagnostics.get("recovery_command_candidate_count"),
            recovery_command_candidate_count,
        ),
    ):
        if current_value is not None or finalized_value > 0:
            finalized_diagnostics[field_name] = finalized_value

    return finalized_diagnostics


def normalize_recorded_recovery_command_records_list(
    records: object,
    *,
    relative_to: pathlib.Path,
) -> list[dict[str, str]]:
    if not isinstance(records, list):
        return []
    return [
        normalized_record
        for normalized_record in (
            normalize_recorded_recovery_command_record(record, relative_to=relative_to)
            for record in records
        )
        if normalized_record is not None
    ]


def build_recorded_recovery_command_record_key(
    record: dict[str, str],
) -> tuple[str, str, str, str, str, str] | None:
    command = record.get("command")
    helper_name = record.get("helper_name")
    prior_family_report_json = record.get("prior_family_report_json")
    output_prefix = record.get("output_prefix")
    target_family_report_json = record.get("target_family_report_json")
    if not all(
        isinstance(field_value, str) and field_value.strip()
        for field_value in (
            command,
            helper_name,
            prior_family_report_json,
            output_prefix,
            target_family_report_json,
        )
    ):
        return None
    normalized_command = normalize_recovery_command_text(command)
    if not normalized_command:
        return None
    bundle_label = record.get("bundle_label")
    normalized_bundle_label = bundle_label.strip() if isinstance(bundle_label, str) else ""
    return (
        normalized_command,
        helper_name.strip(),
        str(pathlib.Path(prior_family_report_json).expanduser().resolve(strict=False)),
        str(pathlib.Path(output_prefix).expanduser().resolve(strict=False)),
        str(pathlib.Path(target_family_report_json).expanduser().resolve(strict=False)),
        normalized_bundle_label,
    )


def merge_recorded_recovery_command_records(
    primary_records: object,
    fallback_records: object,
    *,
    relative_to: pathlib.Path,
) -> list[dict[str, str]]:
    merged_order: list[tuple[str, str, str, str, str, str]] = []
    merged_records_by_key: dict[tuple[str, str, str, str, str, str], dict[str, str]] = {}

    for record_list in (primary_records, fallback_records):
        for normalized_record in normalize_recorded_recovery_command_records_list(
            record_list,
            relative_to=relative_to,
        ):
            record_key = build_recorded_recovery_command_record_key(normalized_record)
            if record_key is None:
                continue
            current_record = merged_records_by_key.get(record_key)
            if current_record is None:
                merged_order.append(record_key)
                merged_records_by_key[record_key] = normalized_record
                continue
            if should_prefer_recorded_recovery_command_record(current_record, normalized_record):
                merged_records_by_key[record_key] = normalized_record

    return [merged_records_by_key[record_key] for record_key in merged_order]


def has_complete_blocked_report_record_provenance(
    diagnostics: dict[str, object] | None,
) -> bool:
    if not isinstance(diagnostics, dict):
        return False

    normalized_records = merge_recorded_recovery_command_records(
        diagnostics.get("recorded_recovery_command_records"),
        [],
        relative_to=REPO_ROOT,
    )
    if not normalized_records:
        return False

    expected_record_count = 0
    recorded_recovery_command_count = diagnostics.get("recorded_recovery_command_count")
    if (
        isinstance(recorded_recovery_command_count, (int, float))
        and not isinstance(recorded_recovery_command_count, bool)
        and recorded_recovery_command_count > 0
    ):
        expected_record_count = max(expected_record_count, int(recorded_recovery_command_count))

    recorded_recovery_commands = diagnostics.get("recorded_recovery_commands")
    if isinstance(recorded_recovery_commands, list):
        expected_record_count = max(
            expected_record_count,
            len(
                {
                    normalized_command
                    for command in recorded_recovery_commands
                    if (
                        isinstance(command, str)
                        and (normalized_command := normalize_recovery_command_text(command))
                    )
                }
            ),
        )

    if expected_record_count <= 0:
        return True

    return len(normalized_records) >= expected_record_count


def iter_blocked_report_diagnostics_recovery_progress_steps(
    progress: dict[str, object] | None,
) -> Iterator[dict[str, object]]:
    if not isinstance(progress, dict):
        return

    blocked_report_targets: set[str] = set()
    for field_name in ("blocked_report_json", "terminal_blocked_report_json"):
        field_value = progress.get(field_name)
        if isinstance(field_value, str) and field_value.strip():
            blocked_report_targets.add(
                str(pathlib.Path(field_value).expanduser().resolve(strict=False))
            )

    for step in normalize_recovery_progress_plan_steps(progress):
        target_family_report_json = step.get("target_family_report_json")
        if blocked_report_targets and isinstance(target_family_report_json, str) and target_family_report_json.strip():
            resolved_target_family_report_json = str(
                pathlib.Path(target_family_report_json).expanduser().resolve(strict=False)
            )
            if resolved_target_family_report_json not in blocked_report_targets:
                continue
        yield step


def collect_recorded_recovery_command_records_for_recovery_progress(
    progress: dict[str, object] | None,
    *,
    search_paths: Sequence[pathlib.Path] | None = None,
) -> list[dict[str, str]]:
    if not isinstance(progress, dict):
        return []

    normalized_records_by_step: dict[tuple[str, str, str, str, str], dict[str, str]] = {}
    for record in collect_recorded_recovery_command_records(search_paths=search_paths):
        command = record.get("command")
        helper_name = record.get("helper_name")
        prior_family_report_json = record.get("prior_family_report_json")
        output_prefix = record.get("output_prefix")
        target_family_report_json = record.get("target_family_report_json")
        if not all(
            isinstance(field_value, str) and field_value.strip()
            for field_value in (
                command,
                helper_name,
                prior_family_report_json,
                output_prefix,
                target_family_report_json,
            )
        ):
            continue
        normalized_record = normalize_recorded_recovery_command_record(record, relative_to=REPO_ROOT)
        if normalized_record is None:
            continue
        normalized_command = normalize_recovery_command_text(command)
        if not normalized_command:
            continue
        normalized_records_by_step[
            (
                normalized_command,
                helper_name.strip(),
                str(pathlib.Path(prior_family_report_json).expanduser().resolve(strict=False)),
                str(pathlib.Path(output_prefix).expanduser().resolve(strict=False)),
                str(pathlib.Path(target_family_report_json).expanduser().resolve(strict=False)),
            )
        ] = normalized_record

    matched_records: list[dict[str, str]] = []
    seen_keys: set[tuple[str, str, str, str, str]] = set()
    for step in normalize_recovery_progress_plan_steps(progress):
        if str(step.get("source") or "recorded") == "inferred_local_split_bundle":
            continue
        command = step.get("command")
        helper_name = step.get("helper_name")
        prior_family_report_json = step.get("prior_family_report_json")
        output_prefix = step.get("output_prefix")
        target_family_report_json = step.get("target_family_report_json")
        if not all(
            isinstance(field_value, str) and field_value.strip()
            for field_value in (
                command,
                helper_name,
                prior_family_report_json,
                output_prefix,
                target_family_report_json,
            )
        ):
            continue
        normalized_command = normalize_recovery_command_text(command)
        if not normalized_command:
            continue
        step_key = (
            normalized_command,
            helper_name.strip(),
            str(pathlib.Path(prior_family_report_json).expanduser().resolve(strict=False)),
            str(pathlib.Path(output_prefix).expanduser().resolve(strict=False)),
            str(pathlib.Path(target_family_report_json).expanduser().resolve(strict=False)),
        )
        if step_key in seen_keys:
            continue
        record = normalized_records_by_step.get(step_key)
        if record is None:
            continue
        seen_keys.add(step_key)
        matched_records.append(record)

    return matched_records


def extract_blocked_report_diagnostics_command_evidence_from_recovery_progress(
    progress: dict[str, object] | None,
    *,
    search_paths: Sequence[pathlib.Path] | None = None,
) -> dict[str, object] | None:
    if not isinstance(progress, dict):
        return None

    recorded_recovery_commands: list[str] = []
    inferred_local_rebuild_commands: list[str] = []
    seen_commands: set[str] = set()
    for step in iter_blocked_report_diagnostics_recovery_progress_steps(progress):
        normalized_command = normalize_recovery_command_text(step.get("command"))
        if not normalized_command or normalized_command in seen_commands:
            continue
        seen_commands.add(normalized_command)
        if str(step.get("source") or "recorded") == "inferred_local_split_bundle":
            inferred_local_rebuild_commands.append(normalized_command)
        else:
            recorded_recovery_commands.append(normalized_command)

    recovery_command_candidate_count = (
        len(recorded_recovery_commands) + len(inferred_local_rebuild_commands)
    )
    recorded_recovery_command_records = collect_recorded_recovery_command_records_for_recovery_progress(
        progress,
        search_paths=search_paths,
    )
    if recovery_command_candidate_count <= 0 and not recorded_recovery_command_records:
        return None

    evidence: dict[str, object] = {}
    if recovery_command_candidate_count > 0:
        evidence.update(
            {
                "recovery_command_candidate_count": recovery_command_candidate_count,
                "recorded_recovery_command_count": len(recorded_recovery_commands),
                "inferred_local_rebuild_command_count": len(inferred_local_rebuild_commands),
                "recorded_recovery_commands": recorded_recovery_commands,
                "inferred_local_rebuild_commands": inferred_local_rebuild_commands,
            }
        )
    if recorded_recovery_command_records:
        evidence["recorded_recovery_command_records"] = recorded_recovery_command_records
    missing_prior_family_report_json = progress.get("blocked_report_json")
    if not isinstance(missing_prior_family_report_json, str) or not missing_prior_family_report_json:
        missing_prior_family_report_json = progress.get("terminal_blocked_report_json")
    if isinstance(missing_prior_family_report_json, str) and missing_prior_family_report_json:
        resolved_missing_prior_family_report_json = pathlib.Path(
            missing_prior_family_report_json
        ).expanduser().resolve(strict=False)
        evidence["missing_prior_family_report_json"] = str(resolved_missing_prior_family_report_json)
        evidence["missing_prior_family_report_exists"] = resolved_missing_prior_family_report_json.exists()

    return evidence


def promote_recovery_progress_command_evidence_into_blocked_report_diagnostics(
    blocked_report_diagnostics: dict[str, object] | None,
    *progress_candidates: dict[str, object] | None,
) -> dict[str, object] | None:
    promoted_diagnostics, _ = (
        promote_recovery_progress_command_evidence_into_blocked_report_diagnostics_with_metadata(
            blocked_report_diagnostics,
            *(
                (f"recovery_progress[{index}]", progress)
                for index, progress in enumerate(progress_candidates)
            ),
        )
    )
    return promoted_diagnostics


def promote_recovery_progress_command_evidence_into_blocked_report_diagnostics_with_metadata(
    blocked_report_diagnostics: dict[str, object] | None,
    *progress_candidates: tuple[str, dict[str, object] | None],
) -> tuple[dict[str, object] | None, dict[str, set[str]]]:
    if not isinstance(blocked_report_diagnostics, dict):
        return blocked_report_diagnostics, {}
    blocked_report_diagnostics = finalize_blocked_report_diagnostics_command_evidence(
        blocked_report_diagnostics
    )

    promoted_diagnostics = dict(blocked_report_diagnostics)
    contributed_field_names_by_source: dict[str, set[str]] = {}
    promotable_field_names = (
        *BLOCKED_REPORT_DIAGNOSTICS_SCALAR_FIELDS,
        *BLOCKED_REPORT_DIAGNOSTICS_LIST_FIELDS,
        *BLOCKED_REPORT_DIAGNOSTICS_RECORD_LIST_FIELDS,
    )

    for progress_source_name, progress in progress_candidates:
        if progress_source_name.startswith("blocked_report_recovery_progress.") and has_meaningful_blocked_report_diagnostics_command_evidence(
            promoted_diagnostics
        ):
            continue
        evidence = extract_blocked_report_diagnostics_command_evidence_from_recovery_progress(progress)
        if evidence is None:
            continue
        field_snapshot_before = {
            field_name: json.dumps(promoted_diagnostics.get(field_name), sort_keys=True)
            for field_name in promotable_field_names
        }

        for field_name in (
            "missing_prior_family_report_json",
            "missing_prior_family_report_exists",
        ):
            if promoted_diagnostics.get(field_name) is None and evidence.get(field_name) is not None:
                promoted_diagnostics[field_name] = evidence[field_name]

        for field_name in (
            "recovery_command_candidate_count",
            "recorded_recovery_command_count",
            "inferred_local_rebuild_command_count",
        ):
            current_value = promoted_diagnostics.get(field_name)
            fallback_value = evidence.get(field_name)
            if current_value is None and fallback_value is not None:
                promoted_diagnostics[field_name] = fallback_value
                continue
            if (
                isinstance(current_value, (int, float))
                and not isinstance(current_value, bool)
                and isinstance(fallback_value, (int, float))
                and not isinstance(fallback_value, bool)
                and fallback_value > current_value
            ):
                promoted_diagnostics[field_name] = fallback_value

        for field_name in (
            "recorded_recovery_commands",
            "inferred_local_rebuild_commands",
            "dependency_chain_lines",
        ):
            merged_list = merge_blocked_report_diagnostics_list_field(
                field_name,
                promoted_diagnostics.get(field_name),
                evidence.get(field_name),
            )
            if merged_list or isinstance(promoted_diagnostics.get(field_name), list):
                promoted_diagnostics[field_name] = merged_list

        merged_record_list = merge_recorded_recovery_command_records(
            promoted_diagnostics.get("recorded_recovery_command_records"),
            evidence.get("recorded_recovery_command_records"),
            relative_to=REPO_ROOT,
        )
        if merged_record_list or isinstance(
            promoted_diagnostics.get("recorded_recovery_command_records"), list
        ):
            promoted_diagnostics["recorded_recovery_command_records"] = merged_record_list

        promoted_diagnostics = finalize_blocked_report_diagnostics_command_evidence(
            promoted_diagnostics
        )
        contributed_field_names = contributed_field_names_by_source.setdefault(
            progress_source_name,
            set(),
        )
        for field_name in promotable_field_names:
            if json.dumps(promoted_diagnostics.get(field_name), sort_keys=True) != field_snapshot_before.get(
                field_name
            ):
                contributed_field_names.add(field_name)
        if not contributed_field_names:
            contributed_field_names_by_source.pop(progress_source_name, None)

    return promoted_diagnostics, contributed_field_names_by_source


def augment_blocked_report_diagnostics_merge_metadata(
    primary_source_name: str,
    merge_metadata: dict[str, object] | None,
    additional_contributed_field_names_by_source: dict[str, set[str]],
) -> dict[str, object]:
    contributed_field_names_by_source: dict[str, set[str]] = {}

    if isinstance(merge_metadata, dict):
        raw_field_names_by_source = merge_metadata.get("merge_field_names_by_source")
        if isinstance(raw_field_names_by_source, dict):
            for source_name, field_names in raw_field_names_by_source.items():
                if not isinstance(source_name, str) or not source_name:
                    continue
                if not isinstance(field_names, list):
                    continue
                normalized_field_names = {
                    field_name
                    for field_name in field_names
                    if isinstance(field_name, str) and field_name
                }
                if normalized_field_names:
                    contributed_field_names_by_source[source_name] = normalized_field_names

    for source_name, field_names in additional_contributed_field_names_by_source.items():
        if not source_name or not field_names:
            continue
        contributed_field_names_by_source.setdefault(source_name, set()).update(field_names)

    return summarize_blocked_report_diagnostics_merge_metadata(
        primary_source_name,
        contributed_field_names_by_source,
    )


def summarize_blocked_report_diagnostics_merge_metadata(
    primary_source_name: str,
    contributed_field_names_by_source: dict[str, set[str]],
) -> dict[str, object]:
    selected_source_names = [primary_source_name]
    selected_source_names.extend(
        source_name
        for source_name in contributed_field_names_by_source
        if source_name and source_name != primary_source_name
    )
    mixed_source_merge_present = len(selected_source_names) > 1

    merge_field_sources: dict[str, str] = {}
    merge_field_names_by_source: dict[str, list[str]] = {}
    for source_name, field_names in contributed_field_names_by_source.items():
        if not field_names:
            continue
        merge_field_names_by_source[source_name] = sorted(field_names)
        for field_name in sorted(field_names):
            merge_field_sources.setdefault(field_name, source_name)
    command_merge_sources = sorted(
        source_name
        for source_name, field_names in contributed_field_names_by_source.items()
        if any(field_name in BLOCKED_REPORT_DIAGNOSTICS_COMMAND_EVIDENCE_FIELDS for field_name in field_names)
    )
    recovery_progress_merge_sources = sorted(
        source_name
        for source_name, field_names in contributed_field_names_by_source.items()
        if any(field_name in BLOCKED_REPORT_DIAGNOSTICS_NESTED_PROGRESS_FIELDS for field_name in field_names)
    )

    if not mixed_source_merge_present:
        merge_status = "single_source"
        merge_summary = f"single-source blocked-report diagnostics from {primary_source_name}"
    elif command_merge_sources and recovery_progress_merge_sources:
        merge_status = "mixed_source_commands_and_recovery_progress"
        merge_summary = (
            "mixed-source blocked-report diagnostics kept "
            f"{primary_source_name} and merged command/dependency fields from "
            f"{', '.join(command_merge_sources)} plus nested recovery progress from "
            f"{', '.join(recovery_progress_merge_sources)}"
        )
    elif command_merge_sources:
        merge_status = "mixed_source_command_handoff"
        merge_summary = (
            "mixed-source blocked-report diagnostics kept "
            f"{primary_source_name} and merged command/dependency fields from "
            f"{', '.join(command_merge_sources)}"
        )
    elif recovery_progress_merge_sources:
        merge_status = "mixed_source_recovery_progress_handoff"
        merge_summary = (
            "mixed-source blocked-report diagnostics kept "
            f"{primary_source_name} and merged nested recovery progress from "
            f"{', '.join(recovery_progress_merge_sources)}"
        )
    else:
        merge_status = "mixed_source_metadata_handoff"
        merge_summary = (
            "mixed-source blocked-report diagnostics kept "
            f"{primary_source_name} and merged metadata-only fields from "
            f"{', '.join(selected_source_names[1:])}"
        )

    return {
        "selected_source_names": selected_source_names,
        "selected_source_count": len(selected_source_names),
        "mixed_source_merge_present": mixed_source_merge_present,
        "command_merge_sources": command_merge_sources,
        "recovery_progress_merge_sources": recovery_progress_merge_sources,
        "merge_field_sources": merge_field_sources,
        "merge_field_names_by_source": merge_field_names_by_source,
        "merge_status": merge_status,
        "merge_summary": merge_summary,
    }


def merge_blocked_report_diagnostics_candidates_for_summary(
    primary_source_name: str,
    primary_diagnostics: dict[str, object],
    fallback_diagnostics_candidates: Sequence[tuple[str, dict[str, object]]],
) -> tuple[dict[str, object], dict[str, object]]:
    merged_diagnostics = finalize_blocked_report_diagnostics_command_evidence(primary_diagnostics) or {}
    contributed_field_names_by_source: dict[str, set[str]] = {}

    for fallback_source_name, fallback_diagnostics in fallback_diagnostics_candidates:
        if not isinstance(fallback_diagnostics, dict):
            continue
        fallback_diagnostics = (
            finalize_blocked_report_diagnostics_command_evidence(fallback_diagnostics) or {}
        )

        contributed_field_names = contributed_field_names_by_source.setdefault(
            fallback_source_name,
            set(),
        )
        command_evidence_field_snapshot_before = {
            field_name: json.dumps(merged_diagnostics.get(field_name), sort_keys=True)
            for field_name in BLOCKED_REPORT_DIAGNOSTICS_COMMAND_EVIDENCE_FIELDS
        }

        for field_name in BLOCKED_REPORT_DIAGNOSTICS_SCALAR_FIELDS:
            current_value = merged_diagnostics.get(field_name)
            fallback_value = fallback_diagnostics.get(field_name)
            if current_value is None and fallback_value is not None:
                merged_diagnostics[field_name] = fallback_value
                contributed_field_names.add(field_name)
                continue
            if isinstance(current_value, (int, float)) and not isinstance(current_value, bool) and current_value <= 0:
                if isinstance(fallback_value, (int, float)) and not isinstance(fallback_value, bool) and fallback_value > 0:
                    merged_diagnostics[field_name] = fallback_value
                    contributed_field_names.add(field_name)
                    continue
            if (
                field_name in BLOCKED_REPORT_DIAGNOSTICS_COMMAND_EVIDENCE_FIELDS
                and isinstance(current_value, (int, float))
                and not isinstance(current_value, bool)
                and isinstance(fallback_value, (int, float))
                and not isinstance(fallback_value, bool)
                and fallback_value > current_value
            ):
                merged_diagnostics[field_name] = fallback_value
                contributed_field_names.add(field_name)

        for field_name in BLOCKED_REPORT_DIAGNOSTICS_LIST_FIELDS:
            merged_list = merge_blocked_report_diagnostics_list_field(
                field_name,
                merged_diagnostics.get(field_name),
                fallback_diagnostics.get(field_name),
            )
            normalized_current_value = normalize_blocked_report_diagnostics_list_field(
                field_name,
                merged_diagnostics.get(field_name),
            )
            if merged_list != normalized_current_value or (
                field_name not in merged_diagnostics and isinstance(fallback_diagnostics.get(field_name), list)
            ):
                merged_diagnostics[field_name] = merged_list
                contributed_field_names.add(field_name)

        for field_name in BLOCKED_REPORT_DIAGNOSTICS_NESTED_PROGRESS_FIELDS:
            if is_selectable_recovery_progress_candidate(merged_diagnostics.get(field_name)):
                continue
            fallback_value = fallback_diagnostics.get(field_name)
            if is_selectable_recovery_progress_candidate(fallback_value):
                merged_diagnostics[field_name] = fallback_value
                contributed_field_names.add(field_name)

        for field_name in BLOCKED_REPORT_DIAGNOSTICS_RECORD_LIST_FIELDS:
            fallback_value = fallback_diagnostics.get(field_name)
            if not isinstance(fallback_value, list):
                continue
            current_value = merged_diagnostics.get(field_name)
            normalized_current_records = merge_recorded_recovery_command_records(
                current_value,
                [],
                relative_to=REPO_ROOT,
            )
            merged_record_list = merge_recorded_recovery_command_records(
                current_value,
                fallback_value,
                relative_to=REPO_ROOT,
            )
            if merged_record_list and merged_record_list != normalized_current_records:
                merged_diagnostics[field_name] = merged_record_list
                contributed_field_names.add(field_name)

        merged_diagnostics = finalize_blocked_report_diagnostics_command_evidence(
            merged_diagnostics
        ) or {}
        for field_name in BLOCKED_REPORT_DIAGNOSTICS_COMMAND_EVIDENCE_FIELDS:
            if json.dumps(merged_diagnostics.get(field_name), sort_keys=True) != command_evidence_field_snapshot_before.get(
                field_name
            ):
                contributed_field_names.add(field_name)

        if not contributed_field_names:
            contributed_field_names_by_source.pop(fallback_source_name, None)

    merge_metadata = summarize_blocked_report_diagnostics_merge_metadata(
        primary_source_name,
        contributed_field_names_by_source,
    )
    return merged_diagnostics, merge_metadata


def select_preferred_blocked_report_diagnostics_for_summary(
    recovery_diagnostics: dict[str, object],
    preferred_recovery_progress: tuple[str, dict[str, object]] | None,
) -> tuple[str, dict[str, object], dict[str, object]] | None:
    candidates = collect_blocked_report_diagnostics_candidates_for_summary(
        recovery_diagnostics,
        preferred_recovery_progress,
    )
    if not candidates:
        return None

    primary_source_name, primary_diagnostics = candidates[0]
    merged_diagnostics, merge_metadata = merge_blocked_report_diagnostics_candidates_for_summary(
        primary_source_name,
        primary_diagnostics,
        candidates[1:],
    )
    merged_diagnostics = finalize_blocked_report_diagnostics_command_evidence(merged_diagnostics)
    if not isinstance(merged_diagnostics, dict):
        return None
    return primary_source_name, merged_diagnostics, merge_metadata


def collect_blocked_report_diagnostics_candidate_sources(
    recovery_diagnostics: dict[str, object],
    preferred_recovery_progress: tuple[str, dict[str, object]] | None,
) -> list[str]:
    return [
        source_name
        for source_name, _ in collect_blocked_report_diagnostics_candidates_for_summary(
            recovery_diagnostics,
            preferred_recovery_progress,
        )
    ]


def copy_blocked_report_diagnostics_summary_fields(
    summary: dict[str, object],
    blocked_report_diagnostics: dict[str, object],
) -> None:
    for field_name in BLOCKED_REPORT_DIAGNOSTICS_SCALAR_FIELDS:
        field_value = blocked_report_diagnostics.get(field_name)
        if field_value is not None:
            summary[f"prior_family_recovery_blocked_report_{field_name}"] = field_value

    for field_name in BLOCKED_REPORT_DIAGNOSTICS_LIST_FIELDS:
        field_value = blocked_report_diagnostics.get(field_name)
        if isinstance(field_value, list):
            summary[f"prior_family_recovery_blocked_report_{field_name}"] = list(field_value)

    for field_name in BLOCKED_REPORT_DIAGNOSTICS_RECORD_LIST_FIELDS:
        field_value = blocked_report_diagnostics.get(field_name)
        if not isinstance(field_value, list):
            continue
        normalized_records = [
            normalized_record
            for normalized_record in (
                normalize_recorded_recovery_command_record(record, relative_to=REPO_ROOT)
                for record in field_value
            )
            if normalized_record is not None
        ]
        if normalized_records:
            summary[f"prior_family_recovery_blocked_report_{field_name}"] = normalized_records


def apply_blocked_report_target_context_to_recovery_progress(
    blocked_report_diagnostics: dict[str, object],
    recovery_progress: dict[str, object] | None,
) -> dict[str, object] | None:
    if not isinstance(recovery_progress, dict):
        return recovery_progress

    missing_prior_family_report_json = blocked_report_diagnostics.get(
        "missing_prior_family_report_json"
    )
    if not isinstance(missing_prior_family_report_json, str) or not missing_prior_family_report_json:
        return recovery_progress
    if isinstance(recovery_progress.get("blocked_report_json"), str) and recovery_progress.get(
        "blocked_report_json"
    ):
        return recovery_progress
    if isinstance(recovery_progress.get("terminal_blocked_report_json"), str) and recovery_progress.get(
        "terminal_blocked_report_json"
    ):
        return recovery_progress

    contextualized_progress = dict(recovery_progress)
    recovery_plan_steps = contextualized_progress.get("recovery_plan_steps")
    if isinstance(recovery_plan_steps, list):
        normalized_missing_report = str(
            pathlib.Path(missing_prior_family_report_json).expanduser().resolve(strict=False)
        )
        matching_step_present = False
        for step in recovery_plan_steps:
            if not isinstance(step, dict):
                continue
            target_family_report_json = step.get("target_family_report_json")
            if not isinstance(target_family_report_json, str) or not target_family_report_json.strip():
                continue
            if (
                str(pathlib.Path(target_family_report_json).expanduser().resolve(strict=False))
                == normalized_missing_report
            ):
                matching_step_present = True
                break
        if not matching_step_present:
            return recovery_progress

    contextualized_progress["blocked_report_json"] = missing_prior_family_report_json
    return contextualized_progress


def has_same_target_progress_handoff_shape(
    blocked_report_diagnostics: dict[str, object],
    recovery_progress: dict[str, object] | None,
    *,
    current_target_report_json: pathlib.Path | str | None = None,
) -> bool:
    if not isinstance(blocked_report_diagnostics, dict):
        return False
    if not isinstance(recovery_progress, dict):
        return False

    missing_prior_family_report_json = blocked_report_diagnostics.get(
        "missing_prior_family_report_json"
    )
    if not isinstance(missing_prior_family_report_json, str) or not missing_prior_family_report_json:
        return False
    if not isinstance(current_target_report_json, (str, pathlib.Path)):
        return False

    resolved_missing_report = str(
        pathlib.Path(missing_prior_family_report_json).expanduser().resolve(strict=False)
    )
    resolved_current_target_report_json = str(
        pathlib.Path(current_target_report_json).expanduser().resolve(strict=False)
    )
    if resolved_missing_report == resolved_current_target_report_json:
        return False

    start_report_json = recovery_progress.get("start_report_json")
    if (
        not isinstance(start_report_json, str)
        or str(pathlib.Path(start_report_json).expanduser().resolve(strict=False))
        != resolved_current_target_report_json
    ):
        return False

    has_recorded_commands = bool(
        blocked_report_diagnostics.get("recorded_recovery_commands")
        if isinstance(blocked_report_diagnostics.get("recorded_recovery_commands"), list)
        else []
    )
    has_inferred_commands = bool(
        blocked_report_diagnostics.get("inferred_local_rebuild_commands")
        if isinstance(blocked_report_diagnostics.get("inferred_local_rebuild_commands"), list)
        else []
    )
    return has_recorded_commands and has_inferred_commands


def select_preferred_blocked_report_recovery_progress_for_summary(
    blocked_report_diagnostics: dict[str, object],
) -> tuple[str, dict[str, object]] | None:
    blocked_report_missing_prior_family_report_json = blocked_report_diagnostics.get(
        "missing_prior_family_report_json"
    )
    recovery_progress_candidates: list[tuple[str, dict[str, object]]] = []
    for source_name in (
        "selected_recovery_progress",
        "shared_candidate_prior_family_recovery_progress",
    ):
        recovery_progress = blocked_report_diagnostics.get(source_name)
        if not is_selectable_recovery_progress_candidate(recovery_progress):
            continue
        contextualized_progress = apply_blocked_report_target_context_to_recovery_progress(
            blocked_report_diagnostics,
            recovery_progress,
        )
        if not isinstance(contextualized_progress, dict):
            continue
        progress_blocked_report_json = contextualized_progress.get("blocked_report_json")
        progress_terminal_blocked_report_json = contextualized_progress.get(
            "terminal_blocked_report_json"
        )
        if isinstance(blocked_report_missing_prior_family_report_json, str) and blocked_report_missing_prior_family_report_json:
            if progress_blocked_report_json != blocked_report_missing_prior_family_report_json and progress_terminal_blocked_report_json != blocked_report_missing_prior_family_report_json:
                recovery_progress_candidates.append((source_name, contextualized_progress))
                continue
        if has_meaningful_blocked_report_diagnostics_command_evidence(
            extract_blocked_report_diagnostics_command_evidence_from_recovery_progress(
                contextualized_progress
            )
        ):
            return source_name, contextualized_progress
        recovery_progress_candidates.append((source_name, contextualized_progress))

    if recovery_progress_candidates:
        return recovery_progress_candidates[0]
    return None


def collect_blocked_report_recovery_progress_candidate_sources(
    blocked_report_diagnostics: dict[str, object],
) -> list[str]:
    candidate_sources: list[str] = []
    for source_name in (
        "selected_recovery_progress",
        "shared_candidate_prior_family_recovery_progress",
    ):
        if is_selectable_recovery_progress_candidate(blocked_report_diagnostics.get(source_name)):
            candidate_sources.append(source_name)
    return candidate_sources


def build_missing_prior_family_report_message(missing_prior_family_report_json: pathlib.Path) -> str:
    report_diagnostics = build_missing_prior_family_report_diagnostics(missing_prior_family_report_json)
    resolved_path = pathlib.Path(str(report_diagnostics["missing_prior_family_report_json"]))
    recorded_recovery_commands = list(report_diagnostics["recorded_recovery_commands"])
    inferred_recovery_commands = list(report_diagnostics["inferred_local_rebuild_commands"])
    if not report_diagnostics["recovery_command_candidate_count"]:
        output_prefix = infer_report_output_prefix(resolved_path)
        return (
            f"missing prior family report json: {resolved_path}; rerun the recorded rebuild command for "
            f"{output_prefix} or pass a valid prior family report json explicitly"
        )

    recovery_sections: list[str] = []
    if recorded_recovery_commands:
        recovery_sections.append(
            "recorded recovery command(s) for this output prefix:\n"
            + "\n".join(f"  - {command}" for command in recorded_recovery_commands)
        )
    if inferred_recovery_commands:
        recovery_sections.append(
            "inferred local rebuild command(s) from nearby split-bundle mtimes:\n"
            + "\n".join(f"  - {command}" for command in inferred_recovery_commands)
        )

    dependency_chain_lines = list(report_diagnostics["dependency_chain_lines"])
    dependency_chain_section = ""
    if dependency_chain_lines:
        dependency_chain_section = (
            "\nrecorded recovery chain still depends on additional missing prior family report(s):\n"
            + "\n".join(dependency_chain_lines)
        )

    shared_progress_section = ""
    shared_prior_family_report_jsons = {
        str(pathlib.Path(str(record["prior_family_report_json"])).expanduser().resolve(strict=False))
        for record in report_diagnostics["recovery_command_candidates"]
        if record.get("prior_family_report_json")
    }
    if len(shared_prior_family_report_jsons) == 1:
        shared_prior_family_report_json = pathlib.Path(next(iter(shared_prior_family_report_jsons)))
        if shared_prior_family_report_json != resolved_path:
            shared_progress = inspect_missing_prior_family_recovery_progress(
                shared_prior_family_report_json,
                max_depth=8,
            )
            shared_progress_lines = summarize_shared_missing_prior_family_progress_lines(
                shared_prior_family_report_json,
                shared_progress,
            )
            if shared_progress_lines:
                shared_progress_section = (
                    "\nall candidate recovery commands still converge on the same upstream blocker path:\n"
                    + "\n".join(shared_progress_lines)
                )

    return (
        f"missing prior family report json: {resolved_path}\n"
        f"{'\n'.join(recovery_sections)}\n"
        f"{dependency_chain_section}"
        f"{shared_progress_section}\n"
        "rerun one of the recovery commands or pass a valid prior family report json explicitly"
    )


def resolve_missing_prior_family_recovery_step(
    missing_prior_family_report_json: pathlib.Path,
) -> dict[str, object]:
    resolved_missing_report = missing_prior_family_report_json.expanduser().resolve(strict=False)
    recovery_command_candidates = find_prior_family_recovery_command_candidates(
        resolved_missing_report,
        max_matches=3,
    )
    if not recovery_command_candidates:
        if resolved_missing_report.exists():
            return {
                "status": "existing_root",
                "report_json": str(resolved_missing_report),
            }
        return {
            "status": "blocked",
            "report_json": str(resolved_missing_report),
            "error_message": build_missing_prior_family_report_message(resolved_missing_report),
        }

    recorded_candidates = [
        candidate
        for candidate in recovery_command_candidates
        if candidate.get("source") == "recorded"
    ]
    inferred_candidates = [
        candidate
        for candidate in recovery_command_candidates
        if candidate.get("source") == "inferred_local_split_bundle"
    ]
    if recorded_candidates:
        selected_candidate = recorded_candidates[0]
    elif len(inferred_candidates) == 1:
        selected_candidate = inferred_candidates[0]
    else:
        return {
            "status": "blocked",
            "report_json": str(resolved_missing_report),
            "error_message": build_missing_prior_family_report_message(resolved_missing_report),
        }

    recovery_command = str(selected_candidate["command"])
    command_details = extract_recorded_recovery_command_details(recovery_command)
    if command_details is None:
        command_details = {
            "helper_name": str(selected_candidate["helper_name"]),
            "prior_family_report_json": str(selected_candidate["prior_family_report_json"]),
            "output_prefix": str(selected_candidate["output_prefix"]),
        }

    output_prefix = pathlib.Path(command_details["output_prefix"]).expanduser().resolve(strict=False)
    _, target_family_report_json, _ = build_report_paths(output_prefix)
    prior_family_report_json = pathlib.Path(command_details["prior_family_report_json"]).expanduser().resolve(
        strict=False
    )
    return {
        "status": "step",
        "command": recovery_command,
        "helper_name": command_details["helper_name"],
        "prior_family_report_json": str(prior_family_report_json),
        "output_prefix": str(output_prefix),
        "target_family_report_json": str(target_family_report_json.resolve(strict=False)),
        "source": str(selected_candidate.get("source", "recorded")),
    }


def inspect_missing_prior_family_recovery_terminal_state(
    missing_prior_family_report_json: pathlib.Path,
    *,
    visited_reports: set[str] | None = None,
    max_iterations: int = 64,
) -> dict[str, object]:
    current_missing_report = missing_prior_family_report_json.expanduser().resolve(strict=False)
    seen_reports = set(visited_reports or set())

    for iteration in range(1, max(1, max_iterations) + 1):
        report_key = str(current_missing_report)
        if report_key in seen_reports:
            return {
                "status": "loop",
                "iterations": iteration,
                "report_json": report_key,
            }
        seen_reports.add(report_key)

        resolution = resolve_missing_prior_family_recovery_step(current_missing_report)
        resolution_status = str(resolution["status"])
        if resolution_status != "step":
            return {
                **resolution,
                "iterations": iteration,
            }

        prior_family_report_json = pathlib.Path(
            str(resolution["prior_family_report_json"])
        ).expanduser().resolve(strict=False)
        if prior_family_report_json.exists():
            return {
                "status": "existing_root",
                "iterations": iteration,
                "report_json": str(prior_family_report_json),
            }
        current_missing_report = prior_family_report_json

    return {
        "status": "probe_limit",
        "iterations": max(1, max_iterations),
        "report_json": str(current_missing_report),
    }


def inspect_missing_prior_family_recovery_progress(
    missing_prior_family_report_json: pathlib.Path,
    *,
    max_depth: int = 6,
) -> dict[str, object]:
    start_missing_report = missing_prior_family_report_json.expanduser().resolve(strict=False)
    if start_missing_report.exists():
        return {
            "status": "existing_root",
            "start_report_json": str(start_missing_report),
            "configured_max_depth": max(1, max_depth),
            "recovery_plan_steps": [],
            "existing_root_report_json": str(start_missing_report),
        }

    configured_max_depth = max(1, max_depth)
    current_missing_report = start_missing_report
    visited_reports: set[str] = set()
    latest_to_earliest_plan: list[dict[str, str]] = []

    for _ in range(configured_max_depth):
        report_key = str(current_missing_report)
        if report_key in visited_reports:
            return {
                "status": "loop",
                "start_report_json": str(start_missing_report),
                "configured_max_depth": configured_max_depth,
                "recovery_plan_steps": list(reversed(latest_to_earliest_plan)),
                "loop_report_json": str(current_missing_report),
            }
        visited_reports.add(report_key)

        resolution = resolve_missing_prior_family_recovery_step(current_missing_report)
        resolution_status = str(resolution["status"])
        if resolution_status == "existing_root":
            return {
                "status": "existing_root",
                "start_report_json": str(start_missing_report),
                "configured_max_depth": configured_max_depth,
                "recovery_plan_steps": list(reversed(latest_to_earliest_plan)),
                "existing_root_report_json": str(resolution["report_json"]),
            }
        if resolution_status == "blocked":
            return {
                "status": "blocked",
                "start_report_json": str(start_missing_report),
                "configured_max_depth": configured_max_depth,
                "recovery_plan_steps": list(reversed(latest_to_earliest_plan)),
                "blocked_report_json": str(resolution["report_json"]),
                "error_message": str(resolution["error_message"]),
            }

        prior_family_report_json = pathlib.Path(
            str(resolution["prior_family_report_json"])
        ).expanduser().resolve(strict=False)
        latest_to_earliest_plan.append(
            {
                "command": str(resolution["command"]),
                "helper_name": str(resolution["helper_name"]),
                "prior_family_report_json": str(prior_family_report_json),
                "output_prefix": str(resolution["output_prefix"]),
                "target_family_report_json": str(resolution["target_family_report_json"]),
                "source": str(resolution["source"]),
            }
        )

        if prior_family_report_json.exists():
            return {
                "status": "existing_root",
                "start_report_json": str(start_missing_report),
                "configured_max_depth": configured_max_depth,
                "recovery_plan_steps": list(reversed(latest_to_earliest_plan)),
                "existing_root_report_json": str(prior_family_report_json),
            }
        current_missing_report = prior_family_report_json

    terminal_state = inspect_missing_prior_family_recovery_terminal_state(
        current_missing_report,
        visited_reports=visited_reports,
        max_iterations=max(8, configured_max_depth * 8),
    )
    return {
        "status": "depth_exhausted",
        "start_report_json": str(start_missing_report),
        "configured_max_depth": configured_max_depth,
        "recovery_plan_steps": list(reversed(latest_to_earliest_plan)),
        "next_missing_report_json": str(current_missing_report),
        "required_depth": configured_max_depth + int(terminal_state["iterations"]),
        "terminal_state": terminal_state,
    }


def build_missing_prior_family_recovery_plan(
    missing_prior_family_report_json: pathlib.Path,
    *,
    max_depth: int = 6,
) -> list[dict[str, str]]:
    inspection = inspect_missing_prior_family_recovery_progress(
        missing_prior_family_report_json,
        max_depth=max_depth,
    )
    inspection_status = str(inspection["status"])
    if inspection_status == "existing_root":
        return list(inspection["recovery_plan_steps"])
    if inspection_status == "blocked":
        raise FileNotFoundError(str(inspection["error_message"]))
    if inspection_status == "loop":
        raise RuntimeError(
            "missing prior family recovery plan loops back to a previously visited report: "
            f"{inspection['loop_report_json']}"
        )
    if inspection_status != "depth_exhausted":
        raise RuntimeError(
            "missing prior family recovery plan ended in an unexpected inspection state: "
            f"{inspection_status}"
        )

    current_missing_report = str(inspection["next_missing_report_json"])
    required_depth = int(inspection["required_depth"])
    terminal_state = dict(inspection["terminal_state"])
    terminal_status = str(terminal_state["status"])
    terminal_report = str(terminal_state["report_json"])
    if terminal_status == "blocked":
        raise FileNotFoundError(
            "missing prior family recovery plan exhausted the configured max depth before reaching the next decisive blocker; "
            f"rerun with --restore-missing-prior-family-chain-max-depth {required_depth} to surface "
            f"the deeper blocker at {terminal_report}\n"
            f"{terminal_state['error_message']}"
        )
    if terminal_status == "existing_root":
        raise RuntimeError(
            "missing prior family recovery plan exceeded the configured max depth before reaching an existing root: "
            f"{current_missing_report}; rerun with --restore-missing-prior-family-chain-max-depth {required_depth} "
            f"to reach {terminal_report}"
        )
    if terminal_status == "loop":
        raise RuntimeError(
            "missing prior family recovery plan loops back to a previously visited report while probing beyond the configured max depth: "
            f"{terminal_report}"
        )
    raise RuntimeError(
        "missing prior family recovery plan exceeded the configured max depth before reaching an existing root: "
        f"{current_missing_report}; rerun with a larger --restore-missing-prior-family-chain-max-depth"
    )


def build_missing_prior_family_recovery_diagnostics(
    missing_prior_family_report_json: pathlib.Path,
    *,
    max_depth: int = 6,
) -> dict[str, object]:
    resolved_missing_report = missing_prior_family_report_json.expanduser().resolve(strict=False)
    selected_recovery_progress_max_depth = max(8, max(1, max_depth) * 8)
    report_diagnostics = build_missing_prior_family_report_diagnostics(
        resolved_missing_report,
        include_selected_recovery_progress=True,
        selected_recovery_progress_max_depth=selected_recovery_progress_max_depth,
    )
    inspection = inspect_missing_prior_family_recovery_progress(
        resolved_missing_report,
        max_depth=max_depth,
    )

    inspection_status = str(inspection["status"])
    if inspection_status == "blocked":
        blocked_report = pathlib.Path(str(inspection["blocked_report_json"])).expanduser().resolve(strict=False)
        if blocked_report != resolved_missing_report:
            inspection["blocked_report_diagnostics"] = build_missing_prior_family_report_diagnostics(
                blocked_report,
                include_selected_recovery_progress=True,
                selected_recovery_progress_max_depth=selected_recovery_progress_max_depth,
            )
    elif inspection_status == "depth_exhausted":
        terminal_state = inspection.get("terminal_state")
        if isinstance(terminal_state, dict) and str(terminal_state.get("status")) == "blocked":
            blocked_report = pathlib.Path(str(terminal_state["report_json"])).expanduser().resolve(strict=False)
            if blocked_report != resolved_missing_report:
                terminal_state["blocked_report_diagnostics"] = build_missing_prior_family_report_diagnostics(
                    blocked_report,
                    include_selected_recovery_progress=True,
                    selected_recovery_progress_max_depth=selected_recovery_progress_max_depth,
                )

    inspection = annotate_recovery_progress(inspection)

    return {
        **report_diagnostics,
        "inspection": inspection,
    }


def run_recorded_recovery_shell_command(command: str) -> subprocess.CompletedProcess[str]:
    print("+ bash -lc", command)
    return subprocess.run(
        ["bash", "-lc", command],
        check=False,
        capture_output=False,
        text=True,
        cwd=REPO_ROOT,
    )


def build_executable_recorded_recovery_command(
    command: str,
    *,
    helper_name: str,
    restore_missing_prior_family_chain_max_depth: int,
) -> str:
    normalized_command = normalize_recovery_command_text(command)
    if not normalized_command:
        return command

    helper_basename = pathlib.Path(helper_name).name
    if helper_basename != pathlib.Path(RECOVERY_REFRESH_HELPER).name:
        return normalized_command
    if "--restore-missing-prior-family-chain" in normalized_command:
        return normalized_command

    executable_command = f"{normalized_command} --restore-missing-prior-family-chain"
    if "--restore-missing-prior-family-chain-max-depth" not in normalized_command:
        executable_command += (
            f" --restore-missing-prior-family-chain-max-depth {max(1, restore_missing_prior_family_chain_max_depth)}"
        )
    return executable_command


def restore_missing_prior_family_recovery_chain(
    missing_prior_family_report_json: pathlib.Path,
    *,
    max_depth: int = 6,
) -> list[dict[str, object]]:
    target_report = missing_prior_family_report_json.expanduser().resolve(strict=False)
    if target_report.exists():
        return []

    recovery_plan = build_missing_prior_family_recovery_plan(target_report, max_depth=max_depth)
    if not recovery_plan:
        raise FileNotFoundError(build_missing_prior_family_report_message(target_report))

    restored_steps: list[dict[str, object]] = []
    for step in recovery_plan:
        target_family_report_json = pathlib.Path(
            str(step["target_family_report_json"])
        ).expanduser().resolve(strict=False)
        executable_command = build_executable_recorded_recovery_command(
            str(step["command"]),
            helper_name=str(step["helper_name"]),
            restore_missing_prior_family_chain_max_depth=max_depth,
        )
        if target_family_report_json.exists():
            restored_steps.append(
                {
                    **step,
                    "executed_command": executable_command,
                    "status": "already_present",
                    "returncode": 0,
                }
            )
            continue

        completed = run_recorded_recovery_shell_command(executable_command)
        step_result: dict[str, object] = {
            **step,
            "executed_command": executable_command,
            "returncode": completed.returncode,
        }
        if completed.returncode != 0:
            step_result["status"] = "failed"
            restored_steps.append(step_result)
            raise subprocess.CalledProcessError(
                completed.returncode,
                ["bash", "-lc", executable_command],
            )
        if not target_family_report_json.exists():
            step_result["status"] = "missing_expected_output"
            restored_steps.append(step_result)
            raise FileNotFoundError(
                "recorded recovery command completed without restoring expected family report json: "
                f"{target_family_report_json} via `{executable_command}`"
            )

        step_result["status"] = "restored"
        restored_steps.append(step_result)

    if not target_report.exists():
        raise FileNotFoundError(build_missing_prior_family_report_message(target_report))

    return restored_steps


def write_prior_family_recovery_failure_summary(
    *,
    summary_path: pathlib.Path,
    prior_family_report_json: pathlib.Path,
    restore_missing_prior_family_chain_requested: bool,
    restore_missing_prior_family_chain_max_depth: int,
    restored_prior_family_recovery_steps: Sequence[dict[str, object]],
    error_message: str,
) -> None:
    prior_family_recovery_diagnostics = build_missing_prior_family_recovery_diagnostics(
        prior_family_report_json,
        max_depth=max(1, restore_missing_prior_family_chain_max_depth),
    )
    preferred_recovery_progress_for_summary = select_preferred_recovery_progress_for_summary(
        prior_family_recovery_diagnostics,
    )
    preferred_recovery_progress: dict[str, object] | None = None
    if preferred_recovery_progress_for_summary is not None:
        _, preferred_recovery_progress = preferred_recovery_progress_for_summary
    blocked_report_diagnostics_for_summary = select_preferred_blocked_report_diagnostics_for_summary(
        prior_family_recovery_diagnostics,
        preferred_recovery_progress_for_summary,
    )
    blocked_report_diagnostics: dict[str, object] | None = None
    blocked_report_diagnostics_source: str | None = None
    blocked_report_diagnostics_merge_metadata: dict[str, object] | None = None
    blocked_report_recovery_progress_for_summary: tuple[str, dict[str, object]] | None = None
    if blocked_report_diagnostics_for_summary is not None:
        (
            blocked_report_diagnostics_source,
            blocked_report_diagnostics,
            blocked_report_diagnostics_merge_metadata,
        ) = blocked_report_diagnostics_for_summary
        blocked_report_recovery_progress_for_summary = (
            select_preferred_blocked_report_recovery_progress_for_summary(
                blocked_report_diagnostics,
            )
        )
        if blocked_report_recovery_progress_for_summary is not None and has_same_target_progress_handoff_shape(
            blocked_report_diagnostics,
            blocked_report_recovery_progress_for_summary[1],
            current_target_report_json=prior_family_report_json,
        ):
            blocked_report_recovery_progress_for_summary = None
        blocked_report_recovery_progress = None
        blocked_report_recovery_progress_evidence = None
        if blocked_report_recovery_progress_for_summary is not None:
            _, blocked_report_recovery_progress = blocked_report_recovery_progress_for_summary
            blocked_report_recovery_progress_evidence = (
                extract_blocked_report_diagnostics_command_evidence_from_recovery_progress(
                    blocked_report_recovery_progress
                )
            )
        promotion_progress_candidates: list[tuple[str, dict[str, object] | None]] = []
        if blocked_report_recovery_progress_for_summary is not None:
            blocked_report_recovery_progress_source, _ = blocked_report_recovery_progress_for_summary
            promotion_progress_candidates.append(
                (
                    f"blocked_report_recovery_progress.{blocked_report_recovery_progress_source}",
                    blocked_report_recovery_progress,
                )
            )
        if preferred_recovery_progress_for_summary is not None:
            preferred_recovery_progress_source, _ = preferred_recovery_progress_for_summary
            if not (
                blocked_report_recovery_progress_for_summary is not None
                and has_meaningful_blocked_report_diagnostics_command_evidence(
                    blocked_report_recovery_progress_evidence
                )
            ):
                promotion_progress_candidates.append(
                    (
                        f"prior_family_recovery_progress.{preferred_recovery_progress_source}",
                        preferred_recovery_progress,
                    )
                )
        (
            blocked_report_diagnostics,
            promoted_blocked_report_merge_fields_by_source,
        ) = promote_recovery_progress_command_evidence_into_blocked_report_diagnostics_with_metadata(
            blocked_report_diagnostics,
            *promotion_progress_candidates,
        )
        if promoted_blocked_report_merge_fields_by_source:
            blocked_report_diagnostics_merge_metadata = (
                augment_blocked_report_diagnostics_merge_metadata(
                    blocked_report_diagnostics_source,
                    blocked_report_diagnostics_merge_metadata,
                    promoted_blocked_report_merge_fields_by_source,
                )
            )
    summary = {
        "status": "missing_prior_family_report",
        "prior_family_report_json": str(prior_family_report_json),
        "prior_family_report_exists": prior_family_report_json.exists(),
        "restore_missing_prior_family_chain_requested": restore_missing_prior_family_chain_requested,
        "restore_missing_prior_family_chain_max_depth": max(1, restore_missing_prior_family_chain_max_depth),
        "restored_prior_family_recovery_steps": list(restored_prior_family_recovery_steps),
        "restored_prior_family_recovery_step_count": len(restored_prior_family_recovery_steps),
        "restored_prior_family_recovery_targets": [
            str(step.get("target_family_report_json")) for step in restored_prior_family_recovery_steps
        ],
        "prior_family_recovery_error": append_dependency_chain_truncation_note(
            error_message,
            prior_family_recovery_diagnostics.get("dependency_chain_lines", []),
        ),
        "prior_family_recovery_diagnostics": prior_family_recovery_diagnostics,
    }
    recovery_progress_candidate_sources = collect_recovery_progress_candidate_sources(
        prior_family_recovery_diagnostics,
    )
    summary["prior_family_recovery_progress_candidate_sources"] = recovery_progress_candidate_sources
    summary["prior_family_recovery_progress_present"] = bool(recovery_progress_candidate_sources)
    if preferred_recovery_progress_for_summary is not None and preferred_recovery_progress is not None:
        preferred_recovery_progress_source, _ = preferred_recovery_progress_for_summary
        summary["prior_family_recovery_progress_source"] = preferred_recovery_progress_source
        copy_preferred_recovery_progress_summary_fields(summary, preferred_recovery_progress)
        copy_recovery_progress_summary_chain_fields(
            summary,
            preferred_recovery_progress,
            prefix="prior_family_recovery_",
        )
    if blocked_report_diagnostics_for_summary is not None and blocked_report_diagnostics is not None:
        summary["prior_family_recovery_blocked_report_diagnostics_source"] = (
            blocked_report_diagnostics_source
        )
        copy_blocked_report_diagnostics_summary_fields(summary, blocked_report_diagnostics)
        if isinstance(blocked_report_diagnostics_merge_metadata, dict):
            summary["prior_family_recovery_blocked_report_merge_status"] = str(
                blocked_report_diagnostics_merge_metadata.get("merge_status") or "single_source"
            )
            summary["prior_family_recovery_blocked_report_merge_summary"] = str(
                blocked_report_diagnostics_merge_metadata.get("merge_summary")
                or f"single-source blocked-report diagnostics from {blocked_report_diagnostics_source}"
            )
            summary["prior_family_recovery_blocked_report_selected_source_names"] = list(
                blocked_report_diagnostics_merge_metadata.get("selected_source_names") or []
            )
            summary["prior_family_recovery_blocked_report_selected_source_count"] = int(
                blocked_report_diagnostics_merge_metadata.get("selected_source_count") or 0
            )
            summary["prior_family_recovery_blocked_report_mixed_source_merge_present"] = bool(
                blocked_report_diagnostics_merge_metadata.get("mixed_source_merge_present")
            )
            summary["prior_family_recovery_blocked_report_mixed_source_command_merge_sources"] = list(
                blocked_report_diagnostics_merge_metadata.get("command_merge_sources") or []
            )
            summary[
                "prior_family_recovery_blocked_report_mixed_source_recovery_progress_merge_sources"
            ] = list(
                blocked_report_diagnostics_merge_metadata.get("recovery_progress_merge_sources") or []
            )
            summary["prior_family_recovery_blocked_report_merge_field_sources"] = dict(
                blocked_report_diagnostics_merge_metadata.get("merge_field_sources") or {}
            )
            summary["prior_family_recovery_blocked_report_merge_field_names_by_source"] = dict(
                blocked_report_diagnostics_merge_metadata.get("merge_field_names_by_source") or {}
            )
    blocked_report_diagnostics_candidate_sources = collect_blocked_report_diagnostics_candidate_sources(
        prior_family_recovery_diagnostics,
        preferred_recovery_progress_for_summary,
    )
    summary[
        "prior_family_recovery_blocked_report_diagnostics_candidate_sources"
    ] = blocked_report_diagnostics_candidate_sources
    summary["prior_family_recovery_blocked_report_diagnostics_present"] = bool(
        blocked_report_diagnostics_candidate_sources
    )
    blocked_report_recovery_progress_candidate_sources: list[str] = []
    if blocked_report_diagnostics_for_summary is not None:
        blocked_report_recovery_progress_candidate_sources = (
            collect_blocked_report_recovery_progress_candidate_sources(
                blocked_report_diagnostics,
            )
        )
    summary[
        "prior_family_recovery_blocked_report_recovery_progress_candidate_sources"
    ] = blocked_report_recovery_progress_candidate_sources
    summary[
        "prior_family_recovery_blocked_report_recovery_progress_present"
    ] = bool(blocked_report_recovery_progress_candidate_sources)
    blocked_report_recovery_progress_evidence = None
    if blocked_report_recovery_progress_for_summary is not None:
        _, blocked_report_recovery_progress = blocked_report_recovery_progress_for_summary
        blocked_report_recovery_progress_evidence = (
            extract_blocked_report_diagnostics_command_evidence_from_recovery_progress(
                blocked_report_recovery_progress
            )
        )
    if blocked_report_recovery_progress_for_summary is not None:
        blocked_report_recovery_progress_source, blocked_report_recovery_progress = (
            blocked_report_recovery_progress_for_summary
        )
        summary[
            "prior_family_recovery_blocked_report_recovery_progress_source"
        ] = blocked_report_recovery_progress_source
        copy_recovery_progress_summary_fields(
            summary,
            blocked_report_recovery_progress,
            prefix="prior_family_recovery_blocked_report_recovery_",
        )
        copy_recovery_progress_summary_chain_fields(
            summary,
            blocked_report_recovery_progress,
            prefix="prior_family_recovery_blocked_report_recovery_",
        )
    copy_prior_family_reconstruction_summary_fields(
        summary,
        prior_family_report_json,
        preferred_recovery_progress,
        blocked_report_diagnostics if blocked_report_diagnostics_for_summary is not None else None,
        blocked_report_recovery_progress if blocked_report_recovery_progress_for_summary is not None else None,
        restore_missing_prior_family_chain_max_depth=max(1, restore_missing_prior_family_chain_max_depth),
    )
    reconstruction_script_path = write_prior_family_reconstruction_script(
        summary_path=summary_path,
        prior_family_report_json=prior_family_report_json,
        reconstruction_segments=summary.get("prior_family_recovery_reconstruction_segments", []),
    )
    summary["prior_family_recovery_reconstruction_script_present"] = (
        reconstruction_script_path is not None
    )
    if reconstruction_script_path is not None:
        summary["prior_family_recovery_reconstruction_script_path"] = str(reconstruction_script_path)
    recovery_document_path = build_prior_family_recovery_document_path(summary_path)
    summary["prior_family_recovery_document_present"] = True
    summary["prior_family_recovery_document_path"] = str(recovery_document_path)
    first_manual_intervention_summary_present = (
        summary.get(
            "prior_family_recovery_reconstruction_first_manual_intervention_segment_index"
        )
        is not None
    )
    summary["prior_family_recovery_reconstruction_first_manual_intervention_summary_present"] = (
        first_manual_intervention_summary_present
    )
    if first_manual_intervention_summary_present:
        summary[
            "prior_family_recovery_reconstruction_first_manual_intervention_summary_path"
        ] = str(build_prior_family_first_manual_intervention_summary_path(summary_path))
    write_prior_family_recovery_document(
        summary_path=summary_path,
        prior_family_report_json=prior_family_report_json,
        summary=summary,
    )
    first_manual_intervention_summary_path = write_prior_family_first_manual_intervention_summary(
        summary_path=summary_path,
        prior_family_report_json=prior_family_report_json,
        summary=summary,
    )
    summary["prior_family_recovery_reconstruction_first_manual_intervention_summary_present"] = (
        first_manual_intervention_summary_path is not None
    )
    if first_manual_intervention_summary_path is not None:
        summary[
            "prior_family_recovery_reconstruction_first_manual_intervention_summary_path"
        ] = str(first_manual_intervention_summary_path)
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def resolve_selection_mode(
    requested_selection_mode: str | None,
    *,
    prior_family_report: dict[str, object],
) -> tuple[str, str]:
    if requested_selection_mode:
        return requested_selection_mode, "explicit"

    prior_requested_selection_mode = str(prior_family_report.get("requested_selection_mode") or "").strip()
    if prior_requested_selection_mode:
        return prior_requested_selection_mode, "prior_family_report.requested_selection_mode"

    prior_selection_mode = str(prior_family_report.get("selection_mode") or "").strip()
    if prior_selection_mode:
        return prior_selection_mode, "prior_family_report.selection_mode"

    return DEFAULT_SELECTION_MODE, "default"


def resolve_test_name(
    requested_test_name: str | None,
    *,
    prior_family_report: dict[str, object],
) -> tuple[str, str]:
    if requested_test_name:
        return requested_test_name, "explicit"

    prior_live_guard_test_name = str(prior_family_report.get("live_guard_test_name") or "").strip()
    if prior_live_guard_test_name:
        return prior_live_guard_test_name, "prior_family_report.live_guard_test_name"

    prior_live_guard_command_test_name = extract_live_guard_test_name(
        prior_family_report.get("live_guard_command")
    )
    if prior_live_guard_command_test_name:
        return prior_live_guard_command_test_name, "prior_family_report.live_guard_command"

    return DEFAULT_TEST_NAME, "default"


def resolve_direct_variability_inputs(
    requested_direct_variability_inputs: list[str] | None,
    *,
    prior_family_report: dict[str, object],
) -> tuple[list[str], str]:
    if requested_direct_variability_inputs:
        return list(requested_direct_variability_inputs), "explicit"

    missing_saved_summary_message: str | None = None
    prior_direct_variability_summary_json = str(
        prior_family_report.get("direct_variability_summary_json") or ""
    ).strip()
    if prior_direct_variability_summary_json:
        candidate = pathlib.Path(prior_direct_variability_summary_json).expanduser().resolve()
        if candidate.exists():
            return [str(candidate)], "prior_family_report.direct_variability_summary_json"
        missing_saved_summary_message = (
            "prior family report recorded direct_variability_summary_json "
            f"{candidate}, but that path no longer exists"
        )

    prior_direct_variability_inputs = prior_family_report.get("direct_variability_inputs")
    if isinstance(prior_direct_variability_inputs, list):
        resolved_inputs: list[str] = []
        for index, entry in enumerate(prior_direct_variability_inputs):
            candidate_text = str(entry or "").strip()
            if not candidate_text:
                raise ValueError(
                    "prior family report recorded an empty direct_variability_inputs entry at index "
                    f"{index}; pass --direct-variability-summaries explicitly or rebuild the checked direct-variability inputs"
                )
            candidate = pathlib.Path(candidate_text).expanduser().resolve()
            if not candidate.exists():
                raise FileNotFoundError(
                    "prior family report recorded direct_variability_inputs["
                    f"{index}]={candidate}, but that path no longer exists; pass --direct-variability-summaries explicitly or rebuild the checked direct-variability inputs"
                )
            resolved_inputs.append(str(candidate))
        if resolved_inputs:
            if missing_saved_summary_message is not None:
                return (
                    resolved_inputs,
                    "prior_family_report.direct_variability_inputs_fallback_after_missing_direct_variability_summary_json",
                )
            return resolved_inputs, "prior_family_report.direct_variability_inputs"

    if missing_saved_summary_message is not None:
        raise FileNotFoundError(
            missing_saved_summary_message
            + "; pass --direct-variability-summaries explicitly, restore the saved summary, or rebuild the checked direct-variability inputs"
        )

    return [], "default_empty"


def resolve_maintained_report_dir(
    requested_maintained_report_dir: pathlib.Path | None,
    *,
    prior_family_report: dict[str, object],
) -> tuple[pathlib.Path, str]:
    if requested_maintained_report_dir is not None:
        return requested_maintained_report_dir.expanduser().resolve(), "explicit"

    prior_maintained_report_dir = str(prior_family_report.get("maintained_report_dir") or "").strip()
    if prior_maintained_report_dir:
        candidate = pathlib.Path(prior_maintained_report_dir).expanduser().resolve()
        if not candidate.exists():
            raise FileNotFoundError(
                "prior family report recorded maintained_report_dir "
                f"{candidate}, but that path no longer exists; pass --maintained-report-dir explicitly or rebuild the lane from a valid maintained artifact set"
            )
        return candidate, "prior_family_report.maintained_report_dir"

    return DEFAULT_MAINTAINED_REPORT_DIR.expanduser().resolve(), "default"


def _extract_prior_selected_bundle_dirs(prior_family_report: dict[str, object]) -> list[pathlib.Path]:
    selected_bundle_dirs = prior_family_report.get("selected_bundle_dirs")
    if not isinstance(selected_bundle_dirs, list):
        input_compatibility = prior_family_report.get("input_split_bundle_compatibility")
        if isinstance(input_compatibility, dict):
            selected_bundle_dirs = input_compatibility.get("selected_bundle_dirs")

    if not isinstance(selected_bundle_dirs, list):
        return []

    resolved_bundle_dirs: list[pathlib.Path] = []
    for bundle_dir in selected_bundle_dirs:
        bundle_dir_text = str(bundle_dir or "").strip()
        if not bundle_dir_text:
            continue
        resolved_bundle_dirs.append(pathlib.Path(bundle_dir_text).expanduser().resolve(strict=False))
    return resolved_bundle_dirs


def resolve_split_root(
    requested_split_root: pathlib.Path | None,
    *,
    prior_family_report: dict[str, object],
) -> tuple[pathlib.Path, str]:
    if requested_split_root is not None:
        return requested_split_root.expanduser().resolve(), "explicit"

    prior_selected_bundle_dirs = _extract_prior_selected_bundle_dirs(prior_family_report)
    if prior_selected_bundle_dirs:
        parent_dirs = {bundle_dir.parent.resolve(strict=False) for bundle_dir in prior_selected_bundle_dirs}
        if len(parent_dirs) != 1:
            parent_dir_list = ", ".join(sorted(str(path) for path in parent_dirs))
            raise ValueError(
                "prior family report selected_bundle_dirs span multiple parents, so split_root cannot be inferred uniquely: "
                f"{parent_dir_list}; pass --split-root explicitly"
            )
        candidate = next(iter(parent_dirs))
        if not candidate.exists():
            raise FileNotFoundError(
                "prior family report implied split_root "
                f"{candidate} from selected_bundle_dirs, but that path no longer exists; pass --split-root explicitly or rebuild the lane from a valid split bundle root"
            )
        return candidate, "prior_family_report.selected_bundle_dirs_common_parent"

    return DEFAULT_SPLIT_ROOT.expanduser().resolve(), "default"


def autodetect_qmd_dist_root() -> tuple[pathlib.Path | None, str | None]:
    candidates: list[tuple[str, pathlib.Path]] = []
    qmd_dist_root_env = os.environ.get("QMD_DIST_ROOT")
    if qmd_dist_root_env:
        candidates.append(("env:QMD_DIST_ROOT", pathlib.Path(qmd_dist_root_env).expanduser()))

    bun_install_env = os.environ.get("BUN_INSTALL")
    if bun_install_env:
        candidates.append(
            (
                "env:BUN_INSTALL",
                pathlib.Path(bun_install_env).expanduser()
                / "install"
                / "global"
                / "node_modules"
                / "@tobilu"
                / "qmd"
                / "dist",
            )
        )

    candidates.append(
        (
            "default-bun-global-install",
            pathlib.Path.home()
            / ".bun"
            / "install"
            / "global"
            / "node_modules"
            / "@tobilu"
            / "qmd"
            / "dist",
        )
    )

    seen_candidates: set[str] = set()
    for source, candidate in candidates:
        resolved_candidate = candidate.expanduser().resolve(strict=False)
        resolved_key = str(resolved_candidate)
        if resolved_key in seen_candidates:
            continue
        seen_candidates.add(resolved_key)
        if (resolved_candidate / "store.js").exists() and (resolved_candidate / "llm.js").exists():
            return resolved_candidate, source

    return None, None


def resolve_qmd_dist_root(
    requested_qmd_dist_root: pathlib.Path | None,
    *,
    prior_family_report: dict[str, object],
) -> tuple[pathlib.Path | None, str | None]:
    if requested_qmd_dist_root is not None:
        return requested_qmd_dist_root.expanduser().resolve(), "explicit"

    prior_qmd_dist_root = str(prior_family_report.get("qmd_dist_root") or "").strip()
    if prior_qmd_dist_root:
        candidate = pathlib.Path(prior_qmd_dist_root).expanduser().resolve()
        if not candidate.exists():
            raise FileNotFoundError(
                "prior family report recorded qmd_dist_root "
                f"{candidate}, but that path no longer exists; pass --qmd-dist-root explicitly or rebuild the lane from a valid qmd install"
            )
        return candidate, "prior_family_report.qmd_dist_root"

    return autodetect_qmd_dist_root()


def extract_bundle_label(stdout: str, stderr: str) -> str | None:
    combined = "\n".join(part for part in (stdout, stderr) if part)
    matches = list(BUNDLE_LINE_RE.finditer(combined))
    if not matches:
        return None
    return matches[-1].group("bundle_label")


def extract_bundle_path(stdout: str, stderr: str) -> str | None:
    combined = "\n".join(part for part in (stdout, stderr) if part)
    matches = list(BUNDLE_LINE_RE.finditer(combined))
    if not matches:
        return None
    return matches[-1].group("bundle_path")


def summarize_completed_process(
    completed: subprocess.CompletedProcess[str],
    bundle_label: str | None,
    bundle_path: str | None,
    stdout_path: pathlib.Path,
    stderr_path: pathlib.Path,
    command: Sequence[str],
) -> dict[str, object]:
    return {
        "command": list(command),
        "exit_code": completed.returncode,
        "status": "passed" if completed.returncode == 0 else "failed",
        "bundle_label": bundle_label,
        "bundle_path": bundle_path,
        "stdout_path": str(stdout_path),
        "stderr_path": str(stderr_path),
    }


def list_split_bundle_dirs(split_root: pathlib.Path) -> list[pathlib.Path]:
    if not split_root.exists():
        return []
    return sorted((path.resolve() for path in split_root.iterdir() if path.is_dir()), key=lambda path: path.name)



def discover_new_bundle_dirs(
    split_root: pathlib.Path,
    preexisting_bundle_dirs: set[pathlib.Path],
) -> list[pathlib.Path]:
    return [path for path in list_split_bundle_dirs(split_root) if path not in preexisting_bundle_dirs]


def emitted_bundle_path_exists(bundle_path: str | None) -> bool | None:
    if bundle_path is None:
        return None
    return pathlib.Path(bundle_path).expanduser().resolve(strict=False).exists()


def resolved_bundle_path(bundle_path: str | None) -> pathlib.Path | None:
    if bundle_path is None:
        return None
    return pathlib.Path(bundle_path).expanduser().resolve(strict=False)


def emitted_bundle_was_preexisting(
    bundle_path: str | None,
    preexisting_bundle_dirs: set[pathlib.Path],
) -> bool | None:
    resolved_path = resolved_bundle_path(bundle_path)
    if resolved_path is None:
        return None
    return resolved_path in preexisting_bundle_dirs


def matching_discovered_bundle_dirs(
    emitted_bundle_label: str | None,
    emitted_bundle_path: str | None,
    discovered_bundle_dirs: Sequence[pathlib.Path],
) -> list[pathlib.Path]:
    resolved_emitted_bundle_path = resolved_bundle_path(emitted_bundle_path)
    matches: list[pathlib.Path] = []
    for discovered_bundle_dir in discovered_bundle_dirs:
        if resolved_emitted_bundle_path is not None and discovered_bundle_dir == resolved_emitted_bundle_path:
            matches.append(discovered_bundle_dir)
            continue
        if emitted_bundle_label is not None and discovered_bundle_dir.name == emitted_bundle_label:
            matches.append(discovered_bundle_dir)
    return matches


def annotate_rebuilt_report(
    report_path: pathlib.Path,
    *,
    summary: dict[str, object],
    summary_path: pathlib.Path,
) -> None:
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if not isinstance(report, dict):
        raise ValueError(f"expected top-level object in rebuilt report {report_path}")

    report_path_str = str(report_path)
    is_pair_report = report_path_str == summary.get("pair_json")
    report_local_summary_prefix: str | None = None
    if report_path_str == summary.get("family_json"):
        report_local_summary_prefix = "authoritative_family"
    elif report_path_str == summary.get("current_code_reread_json"):
        report_local_summary_prefix = "matching_current_code_reread"

    report.update(
        {
            "live_guard_command": summary["command"],
            "live_guard_test_name": summary.get("test_name"),
            "live_guard_test_name_source": summary.get("test_name_source"),
            "live_guard_status": summary["status"],
            "live_guard_exit_code": summary["exit_code"],
            "live_guard_bundle_label": summary["bundle_label"],
            "live_guard_bundle_path": summary["bundle_path"],
            "live_guard_emitted_bundle_line_present": summary.get("emitted_bundle_line_present"),
            "live_guard_emitted_bundle_label": summary.get("emitted_bundle_label"),
            "live_guard_emitted_bundle_path": summary.get("emitted_bundle_path"),
            "live_guard_emitted_bundle_path_exists": summary.get("emitted_bundle_path_exists"),
            "live_guard_emitted_bundle_was_preexisting": summary.get(
                "emitted_bundle_was_preexisting"
            ),
            "live_guard_emitted_bundle_matches_discovered_bundle": summary.get(
                "emitted_bundle_matches_discovered_bundle"
            ),
            "live_guard_prior_family_report_json": summary["prior_family_report_json"],
            "live_guard_selection_mode": summary["selection_mode"],
            "live_guard_selection_mode_source": summary["selection_mode_source"],
            "live_guard_maintained_report_dir": summary["maintained_report_dir"],
            "live_guard_maintained_report_dir_source": summary["maintained_report_dir_source"],
            "live_guard_split_root": summary["split_root"],
            "live_guard_split_root_source": summary["split_root_source"],
            "live_guard_qmd_dist_root": summary["qmd_dist_root"],
            "live_guard_qmd_dist_root_source": summary["qmd_dist_root_source"],
            "live_guard_refresh_archived_anchor_bundle": summary.get(
                "refresh_archived_anchor_bundle"
            ),
            "live_guard_rerun_archived_helper": summary.get("rerun_archived_helper"),
            "live_guard_smart_query_bin": summary.get("smart_query_bin"),
            "bundle_discovery_method": summary["bundle_discovery_method"],
            "bundle_discovery_candidate_count": summary["bundle_discovery_candidate_count"],
            "bundle_discovery_candidates": summary["bundle_discovery_candidates"],
            "preexisting_split_bundle_count": summary["preexisting_split_bundle_count"],
            "rebuild_command": summary["rebuild_command"],
            "rebuild_status": summary["rebuild_status"],
            "rebuild_exit_code": summary["rebuild_exit_code"],
            "live_guard_stdout_path": summary["stdout_path"],
            "live_guard_stderr_path": summary["stderr_path"],
            "live_guard_summary_path": str(summary_path),
            "live_guard_evidence_claims": summary.get("evidence_claims"),
            "selected_bundle_label": summary.get("selected_bundle_label"),
            "selected_bundle_dir": summary.get("selected_bundle_dir"),
            "pair_report_json": summary.get("pair_report_json"),
            "family_report_json": summary.get("family_report_json"),
            "current_code_reread_report_json": summary.get("current_code_reread_report_json"),
            "frozen_pair_report_json": summary.get("frozen_pair_report_json"),
            "frozen_pair_report_json_source": summary.get("frozen_pair_report_json_source"),
            "active_vs_frozen_replay_sensitivity_json": summary.get(
                "active_vs_frozen_replay_sensitivity_json"
            ),
            "active_vs_frozen_replay_sensitivity": summary.get(
                "active_vs_frozen_replay_sensitivity"
            ),
            "active_vs_frozen_replay_sensitivity_status": summary.get(
                "active_vs_frozen_replay_sensitivity_status"
            ),
            "active_vs_frozen_replay_sensitivity_summary": summary.get(
                "active_vs_frozen_replay_sensitivity_summary"
            ),
            "active_vs_frozen_replay_sensitivity_qmd_replay_relation": summary.get(
                "active_vs_frozen_replay_sensitivity_qmd_replay_relation"
            ),
            "active_vs_frozen_replay_sensitivity_smart_query_replay_relation": summary.get(
                "active_vs_frozen_replay_sensitivity_smart_query_replay_relation"
            ),
            "active_vs_frozen_replay_sensitivity_smart_query_replay_lex_only_relation": summary.get(
                "active_vs_frozen_replay_sensitivity_smart_query_replay_lex_only_relation"
            ),
            "active_vs_frozen_replay_sensitivity_smart_query_replay_vec_only_relation": summary.get(
                "active_vs_frozen_replay_sensitivity_smart_query_replay_vec_only_relation"
            ),
            "active_vs_frozen_replay_sensitivity_active_bundle_label": summary.get(
                "active_vs_frozen_replay_sensitivity_active_bundle_label"
            ),
            "active_vs_frozen_replay_sensitivity_frozen_bundle_label": summary.get(
                "active_vs_frozen_replay_sensitivity_frozen_bundle_label"
            ),
            "direct_variability_inputs": summary.get("direct_variability_inputs"),
            "direct_variability_inputs_source": summary.get("direct_variability_inputs_source"),
            "direct_variability_command": summary.get("direct_variability_command"),
            "direct_variability_summary_json": summary.get("direct_variability_summary_json"),
            "direct_variability_label_set": summary.get("direct_variability_label_set"),
            "direct_variability_input_report_count": summary.get(
                "direct_variability_input_report_count"
            ),
            "direct_variability_duplicate_report_count": summary.get(
                "direct_variability_duplicate_report_count"
            ),
            "direct_variability_report_source_kinds": summary.get(
                "direct_variability_report_source_kinds"
            ),
            "direct_variability_report_source_kind_counts": summary.get(
                "direct_variability_report_source_kind_counts"
            ),
            "direct_variability_saved_summary_inputs": summary.get(
                "direct_variability_saved_summary_inputs"
            ),
            "direct_variability_saved_summary_input_count": summary.get(
                "direct_variability_saved_summary_input_count"
            ),
            "direct_variability_unique_bundle_label_count": summary.get(
                "direct_variability_unique_bundle_label_count"
            ),
            "direct_variability_bundle_label_counts": summary.get(
                "direct_variability_bundle_label_counts"
            ),
            "direct_variability_repeated_bundle_labels": summary.get(
                "direct_variability_repeated_bundle_labels"
            ),
            "direct_variability_latest_run_report_source_kind": summary.get(
                "direct_variability_latest_run_report_source_kind"
            ),
            "direct_variability_latest_run_source_summary_input": summary.get(
                "direct_variability_latest_run_source_summary_input"
            ),
            "direct_variability_latest_run_source_summary_inputs": summary.get(
                "direct_variability_latest_run_source_summary_inputs"
            ),
            "direct_variability_status": summary.get("direct_variability_status"),
            "direct_variability_run_count": summary.get("direct_variability_run_count"),
            "direct_variability_qmd_default_order_relation": summary.get(
                "direct_variability_qmd_default_order_relation"
            ),
            "direct_variability_smart_query_default_order_relation": summary.get(
                "direct_variability_smart_query_default_order_relation"
            ),
            "direct_variability_exact_match_count": summary.get(
                "direct_variability_exact_match_count"
            ),
            "direct_variability_mismatch_count": summary.get(
                "direct_variability_mismatch_count"
            ),
            "direct_variability_qmd_default_order_variants": summary.get(
                "direct_variability_qmd_default_order_variants"
            ),
            "direct_variability_smart_query_default_order_variants": summary.get(
                "direct_variability_smart_query_default_order_variants"
            ),
            "direct_variability_qmd_default_order_variant_frequencies": summary.get(
                "direct_variability_qmd_default_order_variant_frequencies"
            ),
            "direct_variability_smart_query_default_order_variant_frequencies": summary.get(
                "direct_variability_smart_query_default_order_variant_frequencies"
            ),
            "direct_variability_qmd_replay_order_variants": summary.get(
                "direct_variability_qmd_replay_order_variants"
            ),
            "direct_variability_smart_query_replay_order_variants": summary.get(
                "direct_variability_smart_query_replay_order_variants"
            ),
            "direct_variability_smart_query_replay_lex_only_order_variants": summary.get(
                "direct_variability_smart_query_replay_lex_only_order_variants"
            ),
            "direct_variability_smart_query_replay_vec_only_order_variants": summary.get(
                "direct_variability_smart_query_replay_vec_only_order_variants"
            ),
            "direct_variability_qmd_after_llm_cache_reset_order_variants": summary.get(
                "direct_variability_qmd_after_llm_cache_reset_order_variants"
            ),
            "direct_variability_smart_query_after_llm_cache_reset_order_variants": summary.get(
                "direct_variability_smart_query_after_llm_cache_reset_order_variants"
            ),
            "direct_variability_qmd_expansion_prelude_variants": summary.get(
                "direct_variability_qmd_expansion_prelude_variants"
            ),
            "direct_variability_smart_query_expansion_prelude_variants": summary.get(
                "direct_variability_smart_query_expansion_prelude_variants"
            ),
            "direct_variability_qmd_default_document_pool": summary.get(
                "direct_variability_qmd_default_document_pool"
            ),
            "direct_variability_smart_query_default_document_pool": summary.get(
                "direct_variability_smart_query_default_document_pool"
            ),
            "direct_variability_shared_default_document_pool": summary.get(
                "direct_variability_shared_default_document_pool"
            ),
            "direct_variability_qmd_replay_matches_qmd_default_count": summary.get(
                "direct_variability_qmd_replay_matches_qmd_default_count"
            ),
            "direct_variability_qmd_after_llm_cache_reset_matches_qmd_default_count": summary.get(
                "direct_variability_qmd_after_llm_cache_reset_matches_qmd_default_count"
            ),
            "direct_variability_smart_query_after_llm_cache_reset_matches_qmd_default_count": summary.get(
                "direct_variability_smart_query_after_llm_cache_reset_matches_qmd_default_count"
            ),
            "direct_variability_smart_query_replay_matches_qmd_default_count": summary.get(
                "direct_variability_smart_query_replay_matches_qmd_default_count"
            ),
            "direct_variability_smart_query_replay_lex_only_matches_qmd_default_count": summary.get(
                "direct_variability_smart_query_replay_lex_only_matches_qmd_default_count"
            ),
            "direct_variability_smart_query_replay_vec_only_matches_qmd_default_count": summary.get(
                "direct_variability_smart_query_replay_vec_only_matches_qmd_default_count"
            ),
            "direct_variability_runtime_retarget_posture": summary.get(
                "direct_variability_runtime_retarget_posture"
            ),
            "direct_variability_runtime_retarget_justified": summary.get(
                "direct_variability_runtime_retarget_justified"
            ),
            "direct_variability_safe_to_call_slice_stable": summary.get(
                "direct_variability_safe_to_call_slice_stable"
            ),
            "direct_variability_stable_pool_relation": summary.get(
                "direct_variability_stable_pool_relation"
            ),
            "direct_variability_stable_pool_diagnosis": summary.get(
                "direct_variability_stable_pool_diagnosis"
            ),
            "direct_variability_report_ordering_strategy": summary.get(
                "direct_variability_report_ordering_strategy"
            ),
            "direct_variability_latest_run_effect": summary.get(
                "direct_variability_latest_run_effect"
            ),
            "direct_variability_latest_run_bundle_label": summary.get(
                "direct_variability_latest_run_bundle_label"
            ),
            "direct_variability_latest_run_default_exact_match": summary.get(
                "direct_variability_latest_run_default_exact_match"
            ),
            "direct_variability_latest_run_qmd_order": summary.get(
                "direct_variability_latest_run_qmd_order"
            ),
            "direct_variability_latest_run_smart_query_order": summary.get(
                "direct_variability_latest_run_smart_query_order"
            ),
            "direct_variability_latest_run_qmd_replay_order": summary.get(
                "direct_variability_latest_run_qmd_replay_order"
            ),
            "direct_variability_latest_run_smart_query_replay_order": summary.get(
                "direct_variability_latest_run_smart_query_replay_order"
            ),
            "direct_variability_latest_run_smart_query_replay_lex_only_order": summary.get(
                "direct_variability_latest_run_smart_query_replay_lex_only_order"
            ),
            "direct_variability_latest_run_smart_query_replay_vec_only_order": summary.get(
                "direct_variability_latest_run_smart_query_replay_vec_only_order"
            ),
            "direct_variability_latest_run_qmd_after_llm_cache_reset_order": summary.get(
                "direct_variability_latest_run_qmd_after_llm_cache_reset_order"
            ),
            "direct_variability_latest_run_smart_query_after_llm_cache_reset_order": summary.get(
                "direct_variability_latest_run_smart_query_after_llm_cache_reset_order"
            ),
            "direct_variability_latest_run_qmd_expansion_prelude": summary.get(
                "direct_variability_latest_run_qmd_expansion_prelude"
            ),
            "direct_variability_latest_run_smart_query_expansion_prelude": summary.get(
                "direct_variability_latest_run_smart_query_expansion_prelude"
            ),
            "direct_variability_latest_run_qmd_default_variant_seen_before_latest_run": summary.get(
                "direct_variability_latest_run_qmd_default_variant_seen_before_latest_run"
            ),
            "direct_variability_latest_run_smart_query_default_variant_seen_before_latest_run": summary.get(
                "direct_variability_latest_run_smart_query_default_variant_seen_before_latest_run"
            ),
            "direct_variability_latest_run_default_pair_seen_before_latest_run": summary.get(
                "direct_variability_latest_run_default_pair_seen_before_latest_run"
            ),
            "direct_variability_latest_run_qmd_replay_variant_seen_before_latest_run": summary.get(
                "direct_variability_latest_run_qmd_replay_variant_seen_before_latest_run"
            ),
            "direct_variability_latest_run_qmd_after_llm_cache_reset_variant_seen_before_latest_run": summary.get(
                "direct_variability_latest_run_qmd_after_llm_cache_reset_variant_seen_before_latest_run"
            ),
            "direct_variability_latest_run_smart_query_after_llm_cache_reset_variant_seen_before_latest_run": summary.get(
                "direct_variability_latest_run_smart_query_after_llm_cache_reset_variant_seen_before_latest_run"
            ),
            "direct_variability_latest_run_smart_query_replay_variant_seen_before_latest_run": summary.get(
                "direct_variability_latest_run_smart_query_replay_variant_seen_before_latest_run"
            ),
            "direct_variability_latest_run_smart_query_replay_lex_only_variant_seen_before_latest_run": summary.get(
                "direct_variability_latest_run_smart_query_replay_lex_only_variant_seen_before_latest_run"
            ),
            "direct_variability_latest_run_smart_query_replay_vec_only_variant_seen_before_latest_run": summary.get(
                "direct_variability_latest_run_smart_query_replay_vec_only_variant_seen_before_latest_run"
            ),
            "direct_variability_latest_run_qmd_replay_matches_qmd_default": summary.get(
                "direct_variability_latest_run_qmd_replay_matches_qmd_default"
            ),
            "direct_variability_latest_run_qmd_after_llm_cache_reset_matches_qmd_default": summary.get(
                "direct_variability_latest_run_qmd_after_llm_cache_reset_matches_qmd_default"
            ),
            "direct_variability_latest_run_smart_query_after_llm_cache_reset_matches_qmd_default": summary.get(
                "direct_variability_latest_run_smart_query_after_llm_cache_reset_matches_qmd_default"
            ),
            "direct_variability_latest_run_smart_query_replay_matches_qmd_default": summary.get(
                "direct_variability_latest_run_smart_query_replay_matches_qmd_default"
            ),
            "direct_variability_latest_run_smart_query_replay_lex_only_matches_qmd_default": summary.get(
                "direct_variability_latest_run_smart_query_replay_lex_only_matches_qmd_default"
            ),
            "direct_variability_latest_run_smart_query_replay_vec_only_matches_qmd_default": summary.get(
                "direct_variability_latest_run_smart_query_replay_vec_only_matches_qmd_default"
            ),
            "direct_variability_latest_run_qmd_replay_match_increases_qmd_default_count": summary.get(
                "direct_variability_latest_run_qmd_replay_match_increases_qmd_default_count"
            ),
            "direct_variability_latest_run_qmd_after_llm_cache_reset_match_increases_qmd_default_count": summary.get(
                "direct_variability_latest_run_qmd_after_llm_cache_reset_match_increases_qmd_default_count"
            ),
            "direct_variability_latest_run_smart_query_after_llm_cache_reset_match_increases_qmd_default_count": summary.get(
                "direct_variability_latest_run_smart_query_after_llm_cache_reset_match_increases_qmd_default_count"
            ),
            "direct_variability_latest_run_smart_query_replay_match_increases_qmd_default_count": summary.get(
                "direct_variability_latest_run_smart_query_replay_match_increases_qmd_default_count"
            ),
            "direct_variability_latest_run_smart_query_replay_lex_only_match_increases_qmd_default_count": summary.get(
                "direct_variability_latest_run_smart_query_replay_lex_only_match_increases_qmd_default_count"
            ),
            "direct_variability_latest_run_smart_query_replay_vec_only_match_increases_qmd_default_count": summary.get(
                "direct_variability_latest_run_smart_query_replay_vec_only_match_increases_qmd_default_count"
            ),
            "direct_variability_latest_run_classification": summary.get(
                "direct_variability_latest_run_classification"
            ),
            "direct_variability_latest_run_discussion_value": summary.get(
                "direct_variability_latest_run_discussion_value"
            ),
            "direct_variability_recommended_next_step": summary.get(
                "direct_variability_recommended_next_step"
            ),
            "direct_variability_summary_text": summary.get("direct_variability_summary_text"),
            "newest_local_pair_status": summary.get("newest_local_pair_status"),
            "newest_local_pair_summary": summary.get("newest_local_pair_summary"),
            "newest_local_pair_open_bucket_keys": summary.get("newest_local_pair_open_bucket_keys"),
            "newest_local_pair_closed_bucket_keys": summary.get("newest_local_pair_closed_bucket_keys"),
            "newest_local_pair_local_open_review_lines": summary.get(
                "newest_local_pair_local_open_review_lines"
            ),
            "newest_local_pair_local_default_exact_match": summary.get(
                "newest_local_pair_local_default_exact_match"
            ),
            "newest_local_pair_local_default_alignment_status": summary.get(
                "newest_local_pair_local_default_alignment_status"
            ),
            "newest_local_pair_local_default_alignment_summary": summary.get(
                "newest_local_pair_local_default_alignment_summary"
            ),
            "newest_local_pair_local_replay_exact_match": summary.get(
                "newest_local_pair_local_replay_exact_match"
            ),
            "newest_local_pair_local_replay_alignment_status": summary.get(
                "newest_local_pair_local_replay_alignment_status"
            ),
            "newest_local_pair_local_replay_alignment_summary": summary.get(
                "newest_local_pair_local_replay_alignment_summary"
            ),
            "newest_local_pair_local_replay_lex_only_exact_match": summary.get(
                "newest_local_pair_local_replay_lex_only_exact_match"
            ),
            "newest_local_pair_local_replay_lex_only_divergence": summary.get(
                "newest_local_pair_local_replay_lex_only_divergence"
            ),
            "newest_local_pair_local_replay_vec_only_exact_match": summary.get(
                "newest_local_pair_local_replay_vec_only_exact_match"
            ),
            "newest_local_pair_local_replay_vec_only_divergence": summary.get(
                "newest_local_pair_local_replay_vec_only_divergence"
            ),
            "newest_local_pair_local_qmd_internal_bucket_keys": summary.get(
                "newest_local_pair_local_qmd_internal_bucket_keys"
            ),
            "newest_local_pair_local_qmd_internal_bucket_labels": summary.get(
                "newest_local_pair_local_qmd_internal_bucket_labels"
            ),
            "newest_local_pair_local_qmd_internal_review_lines": summary.get(
                "newest_local_pair_local_qmd_internal_review_lines"
            ),
            "newest_local_pair_local_qmd_internal_shape_summary": summary.get(
                "newest_local_pair_local_qmd_internal_shape_summary"
            ),
            "newest_local_pair_local_qmd_default_order": summary.get(
                "newest_local_pair_local_qmd_default_order"
            ),
            "newest_local_pair_local_qmd_replay_order": summary.get(
                "newest_local_pair_local_qmd_replay_order"
            ),
            "newest_local_pair_local_qmd_after_reset_order": summary.get(
                "newest_local_pair_local_qmd_after_reset_order"
            ),
            "newest_local_pair_local_smart_query_default_order": summary.get(
                "newest_local_pair_local_smart_query_default_order"
            ),
            "newest_local_pair_local_smart_query_replay_order": summary.get(
                "newest_local_pair_local_smart_query_replay_order"
            ),
            "newest_local_pair_local_smart_query_replay_lex_only_order": summary.get(
                "newest_local_pair_local_smart_query_replay_lex_only_order"
            ),
            "newest_local_pair_local_smart_query_replay_vec_only_order": summary.get(
                "newest_local_pair_local_smart_query_replay_vec_only_order"
            ),
            "newest_local_pair_local_qmd_order_summary": summary.get(
                "newest_local_pair_local_qmd_order_summary"
            ),
            "newest_local_pair_local_smart_query_order_summary": summary.get(
                "newest_local_pair_local_smart_query_order_summary"
            ),
            "newest_local_pair_qmd_default_replay_relation_status": summary.get(
                "newest_local_pair_qmd_default_replay_relation_status"
            ),
            "newest_local_pair_qmd_default_replay_relation_summary": summary.get(
                "newest_local_pair_qmd_default_replay_relation_summary"
            ),
            "newest_local_pair_query_document_source": summary.get(
                "newest_local_pair_query_document_source"
            ),
            "newest_local_pair_query_document_signature": summary.get(
                "newest_local_pair_query_document_signature"
            ),
            "newest_local_pair_expansion_signature": summary.get(
                "newest_local_pair_expansion_signature"
            ),
            "newest_local_pair_query_shape_summary": summary.get(
                "newest_local_pair_query_shape_summary"
            ),
            "default_order_first_divergence": summary.get("default_order_first_divergence"),
            "replay_order_first_divergence": summary.get("replay_order_first_divergence"),
            "order_vs_replay_first_divergence": summary.get("order_vs_replay_first_divergence"),
            "after_reset_order_first_divergence": summary.get("after_reset_order_first_divergence"),
            "after_reset_row_relation": summary.get("after_reset_row_relation"),
            "after_reset_row_relation_summary": summary.get("after_reset_row_relation_summary"),
            "qmd_source_dist_root": summary.get("qmd_source_dist_root"),
            "after_reset_matching_smart_query_rows": summary.get("after_reset_matching_smart_query_rows"),
            "after_reset_vs_smart_query_default_first_divergence": summary.get(
                "after_reset_vs_smart_query_default_first_divergence"
            ),
            "after_reset_vs_smart_query_replay_first_divergence": summary.get(
                "after_reset_vs_smart_query_replay_first_divergence"
            ),
            "after_reset_qmd_row_relation": summary.get("after_reset_qmd_row_relation"),
            "after_reset_qmd_row_relation_summary": summary.get("after_reset_qmd_row_relation_summary"),
            "after_reset_matching_qmd_rows": summary.get("after_reset_matching_qmd_rows"),
            "after_reset_vs_qmd_default_first_divergence": summary.get(
                "after_reset_vs_qmd_default_first_divergence"
            ),
            "after_reset_vs_qmd_replay_first_divergence": summary.get(
                "after_reset_vs_qmd_replay_first_divergence"
            ),
            "authoritative_family_continuity_status": summary.get(
                "authoritative_family_continuity_status"
            ),
            "authoritative_family_freeze_gate_status": summary.get(
                "authoritative_family_freeze_gate_status"
            ),
            "authoritative_family_runtime_retarget_gate_status": summary.get(
                "authoritative_family_runtime_retarget_gate_status"
            ),
            "authoritative_family_prior_family_report_reference_status": summary.get(
                "authoritative_family_prior_family_report_reference_status"
            ),
            "authoritative_family_prior_family_report_reference_summary": summary.get(
                "authoritative_family_prior_family_report_reference_summary"
            ),
            "authoritative_family_selected_bundle_count": summary.get(
                "authoritative_family_selected_bundle_count"
            ),
            "authoritative_family_selected_bundle_source": summary.get(
                "authoritative_family_selected_bundle_source"
            ),
            "authoritative_family_newest_emitted_split_bundle_status": summary.get(
                "authoritative_family_newest_emitted_split_bundle_status"
            ),
            "authoritative_family_newest_emitted_split_bundle_summary": summary.get(
                "authoritative_family_newest_emitted_split_bundle_summary"
            ),
            "authoritative_family_newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label": summary.get(
                "authoritative_family_newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label"
            ),
            "authoritative_family_active_latest_local_red_anchor_bundle_label": summary.get(
                "authoritative_family_active_latest_local_red_anchor_bundle_label"
            ),
            "authoritative_family_active_latest_local_red_anchor_relation_status": summary.get(
                "authoritative_family_active_latest_local_red_anchor_relation_status"
            ),
            "authoritative_family_active_latest_local_red_anchor_relation_summary": summary.get(
                "authoritative_family_active_latest_local_red_anchor_relation_summary"
            ),
            "authoritative_family_active_latest_local_red_anchor_summary": summary.get(
                "authoritative_family_active_latest_local_red_anchor_summary"
            ),
            "authoritative_family_newest_emitted_vs_active_red_anchor_status": summary.get(
                "authoritative_family_newest_emitted_vs_active_red_anchor_status"
            ),
            "authoritative_family_newest_emitted_vs_active_red_anchor_summary": summary.get(
                "authoritative_family_newest_emitted_vs_active_red_anchor_summary"
            ),
            "authoritative_family_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys": summary.get(
                "authoritative_family_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys"
            ),
            "authoritative_family_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_labels": summary.get(
                "authoritative_family_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_labels"
            ),
            "authoritative_family_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_review_lines": summary.get(
                "authoritative_family_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_review_lines"
            ),
            "authoritative_family_active_latest_local_red_anchor_reopened_local_bucket_keys": summary.get(
                "authoritative_family_active_latest_local_red_anchor_reopened_local_bucket_keys"
            ),
            "authoritative_family_active_latest_local_red_anchor_reopened_local_bucket_labels": summary.get(
                "authoritative_family_active_latest_local_red_anchor_reopened_local_bucket_labels"
            ),
            "authoritative_family_active_latest_local_red_anchor_reopened_local_review_lines": summary.get(
                "authoritative_family_active_latest_local_red_anchor_reopened_local_review_lines"
            ),
            "authoritative_family_newest_emitted_split_bundle_reopened_local_bucket_keys": summary.get(
                "authoritative_family_newest_emitted_split_bundle_reopened_local_bucket_keys"
            ),
            "authoritative_family_newest_emitted_split_bundle_reopened_local_bucket_labels": summary.get(
                "authoritative_family_newest_emitted_split_bundle_reopened_local_bucket_labels"
            ),
            "authoritative_family_newest_emitted_split_bundle_reopened_local_review_lines": summary.get(
                "authoritative_family_newest_emitted_split_bundle_reopened_local_review_lines"
            ),
            "authoritative_family_newest_emitted_split_bundle_local_qmd_internal_bucket_keys": summary.get(
                "authoritative_family_newest_emitted_split_bundle_local_qmd_internal_bucket_keys"
            ),
            "authoritative_family_newest_emitted_split_bundle_local_qmd_internal_bucket_labels": summary.get(
                "authoritative_family_newest_emitted_split_bundle_local_qmd_internal_bucket_labels"
            ),
            "authoritative_family_newest_emitted_split_bundle_local_qmd_internal_review_lines": summary.get(
                "authoritative_family_newest_emitted_split_bundle_local_qmd_internal_review_lines"
            ),
            "authoritative_family_newest_emitted_split_bundle_local_qmd_default_order": summary.get(
                "authoritative_family_newest_emitted_split_bundle_local_qmd_default_order"
            ),
            "authoritative_family_newest_emitted_split_bundle_local_qmd_replay_order": summary.get(
                "authoritative_family_newest_emitted_split_bundle_local_qmd_replay_order"
            ),
            "authoritative_family_newest_emitted_split_bundle_local_qmd_after_reset_order": summary.get(
                "authoritative_family_newest_emitted_split_bundle_local_qmd_after_reset_order"
            ),
            "authoritative_family_newest_emitted_split_bundle_local_smart_query_default_order": summary.get(
                "authoritative_family_newest_emitted_split_bundle_local_smart_query_default_order"
            ),
            "authoritative_family_newest_emitted_split_bundle_local_smart_query_replay_order": summary.get(
                "authoritative_family_newest_emitted_split_bundle_local_smart_query_replay_order"
            ),
            "authoritative_family_newest_emitted_split_bundle_local_smart_query_replay_lex_only_order": summary.get(
                "authoritative_family_newest_emitted_split_bundle_local_smart_query_replay_lex_only_order"
            ),
            "authoritative_family_newest_emitted_split_bundle_local_smart_query_replay_vec_only_order": summary.get(
                "authoritative_family_newest_emitted_split_bundle_local_smart_query_replay_vec_only_order"
            ),
            "authoritative_family_newest_emitted_split_bundle_local_qmd_order_summary": summary.get(
                "authoritative_family_newest_emitted_split_bundle_local_qmd_order_summary"
            ),
            "authoritative_family_newest_emitted_split_bundle_local_smart_query_order_summary": summary.get(
                "authoritative_family_newest_emitted_split_bundle_local_smart_query_order_summary"
            ),
            "authoritative_family_newest_emitted_split_bundle_default_order_first_divergence": summary.get(
                "authoritative_family_newest_emitted_split_bundle_default_order_first_divergence"
            ),
            "authoritative_family_newest_emitted_split_bundle_replay_order_first_divergence": summary.get(
                "authoritative_family_newest_emitted_split_bundle_replay_order_first_divergence"
            ),
            "authoritative_family_newest_emitted_split_bundle_order_vs_replay_first_divergence": summary.get(
                "authoritative_family_newest_emitted_split_bundle_order_vs_replay_first_divergence"
            ),
            "authoritative_family_newest_emitted_split_bundle_after_reset_order_first_divergence": summary.get(
                "authoritative_family_newest_emitted_split_bundle_after_reset_order_first_divergence"
            ),
            "authoritative_family_newest_emitted_split_bundle_local_default_exact_match": summary.get(
                "authoritative_family_newest_emitted_split_bundle_local_default_exact_match"
            ),
            "authoritative_family_newest_emitted_split_bundle_local_default_alignment_status": summary.get(
                "authoritative_family_newest_emitted_split_bundle_local_default_alignment_status"
            ),
            "authoritative_family_newest_emitted_split_bundle_local_default_alignment_summary": summary.get(
                "authoritative_family_newest_emitted_split_bundle_local_default_alignment_summary"
            ),
            "authoritative_family_newest_emitted_split_bundle_local_replay_exact_match": summary.get(
                "authoritative_family_newest_emitted_split_bundle_local_replay_exact_match"
            ),
            "authoritative_family_newest_emitted_split_bundle_local_replay_alignment_status": summary.get(
                "authoritative_family_newest_emitted_split_bundle_local_replay_alignment_status"
            ),
            "authoritative_family_newest_emitted_split_bundle_local_replay_alignment_summary": summary.get(
                "authoritative_family_newest_emitted_split_bundle_local_replay_alignment_summary"
            ),
            "authoritative_family_newest_emitted_split_bundle_local_replay_lex_only_exact_match": summary.get(
                "authoritative_family_newest_emitted_split_bundle_local_replay_lex_only_exact_match"
            ),
            "authoritative_family_newest_emitted_split_bundle_local_replay_vec_only_exact_match": summary.get(
                "authoritative_family_newest_emitted_split_bundle_local_replay_vec_only_exact_match"
            ),
            "authoritative_family_newest_emitted_split_bundle_local_replay_lex_only_divergence": summary.get(
                "authoritative_family_newest_emitted_split_bundle_local_replay_lex_only_divergence"
            ),
            "authoritative_family_newest_emitted_split_bundle_local_replay_vec_only_divergence": summary.get(
                "authoritative_family_newest_emitted_split_bundle_local_replay_vec_only_divergence"
            ),
            "authoritative_family_newest_emitted_split_bundle_local_shape_summary": summary.get(
                "authoritative_family_newest_emitted_split_bundle_local_shape_summary"
            ),
            "authoritative_family_newest_emitted_split_bundle_local_qmd_internal_shape_summary": summary.get(
                "authoritative_family_newest_emitted_split_bundle_local_qmd_internal_shape_summary"
            ),
            "authoritative_family_newest_emitted_split_bundle_qmd_default_replay_relation_status": summary.get(
                "authoritative_family_newest_emitted_split_bundle_qmd_default_replay_relation_status"
            ),
            "authoritative_family_newest_emitted_split_bundle_qmd_default_replay_relation_summary": summary.get(
                "authoritative_family_newest_emitted_split_bundle_qmd_default_replay_relation_summary"
            ),
            "authoritative_family_newest_emitted_split_bundle_after_reset_row_relation": summary.get(
                "authoritative_family_newest_emitted_split_bundle_after_reset_row_relation"
            ),
            "authoritative_family_newest_emitted_split_bundle_after_reset_row_relation_summary": summary.get(
                "authoritative_family_newest_emitted_split_bundle_after_reset_row_relation_summary"
            ),
            "authoritative_family_newest_emitted_split_bundle_after_reset_matching_smart_query_rows": summary.get(
                "authoritative_family_newest_emitted_split_bundle_after_reset_matching_smart_query_rows"
            ),
            "authoritative_family_newest_emitted_split_bundle_after_reset_vs_smart_query_default_first_divergence": summary.get(
                "authoritative_family_newest_emitted_split_bundle_after_reset_vs_smart_query_default_first_divergence"
            ),
            "authoritative_family_newest_emitted_split_bundle_after_reset_vs_smart_query_replay_first_divergence": summary.get(
                "authoritative_family_newest_emitted_split_bundle_after_reset_vs_smart_query_replay_first_divergence"
            ),
            "authoritative_family_newest_emitted_split_bundle_after_reset_qmd_row_relation": summary.get(
                "authoritative_family_newest_emitted_split_bundle_after_reset_qmd_row_relation"
            ),
            "authoritative_family_newest_emitted_split_bundle_after_reset_qmd_row_relation_summary": summary.get(
                "authoritative_family_newest_emitted_split_bundle_after_reset_qmd_row_relation_summary"
            ),
            "authoritative_family_newest_emitted_split_bundle_after_reset_matching_qmd_rows": summary.get(
                "authoritative_family_newest_emitted_split_bundle_after_reset_matching_qmd_rows"
            ),
            "authoritative_family_newest_emitted_split_bundle_after_reset_vs_qmd_default_first_divergence": summary.get(
                "authoritative_family_newest_emitted_split_bundle_after_reset_vs_qmd_default_first_divergence"
            ),
            "authoritative_family_newest_emitted_split_bundle_after_reset_vs_qmd_replay_first_divergence": summary.get(
                "authoritative_family_newest_emitted_split_bundle_after_reset_vs_qmd_replay_first_divergence"
            ),
            "authoritative_family_newest_emitted_split_bundle_query_document_source": summary.get(
                "authoritative_family_newest_emitted_split_bundle_query_document_source"
            ),
            "authoritative_family_newest_emitted_split_bundle_query_document_signature": summary.get(
                "authoritative_family_newest_emitted_split_bundle_query_document_signature"
            ),
            "authoritative_family_newest_emitted_split_bundle_expansion_signature": summary.get(
                "authoritative_family_newest_emitted_split_bundle_expansion_signature"
            ),
            "authoritative_family_newest_emitted_split_bundle_query_shape_summary": summary.get(
                "authoritative_family_newest_emitted_split_bundle_query_shape_summary"
            ),
            "authoritative_family_newest_emitted_split_bundle_authority_note": summary.get(
                "authoritative_family_newest_emitted_split_bundle_authority_note"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_status": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_status"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_summary": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_summary"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_previous_bundle_label": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_previous_bundle_label"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_current_bundle_label": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_current_bundle_label"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_previous_relation_status": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_previous_relation_status"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_current_relation_status": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_current_relation_status"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_previous_relation_summary": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_previous_relation_summary"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_current_relation_summary": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_current_relation_summary"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_bundle_label": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_bundle_label"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_bundle_label": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_bundle_label"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_status": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_status"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_summary": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_summary"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_previous_reopened_local_bucket_keys": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_previous_reopened_local_bucket_keys"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_previous_reopened_local_bucket_labels": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_previous_reopened_local_bucket_labels"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_previous_reopened_local_review_lines": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_previous_reopened_local_review_lines"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_keys": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_keys"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_labels": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_labels"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_previous_local_qmd_internal_review_lines": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_previous_local_qmd_internal_review_lines"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_current_reopened_local_bucket_keys": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_current_reopened_local_bucket_keys"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_current_reopened_local_bucket_labels": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_current_reopened_local_bucket_labels"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_current_reopened_local_review_lines": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_current_reopened_local_review_lines"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_keys": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_keys"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_labels": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_labels"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_current_local_qmd_internal_review_lines": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_current_local_qmd_internal_review_lines"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_bucket_keys": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_bucket_keys"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_bucket_labels": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_bucket_labels"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_review_lines": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_review_lines"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_bucket_keys": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_bucket_keys"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_bucket_labels": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_bucket_labels"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_review_lines": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_review_lines"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_latest_local_anchor_bucket_role_transition_summary": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_latest_local_anchor_bucket_role_transition_summary"
            ),
            "authoritative_family_newest_emitted_split_bundle_transition_local_qmd_internal_bucket_role_transition_summary": summary.get(
                "authoritative_family_newest_emitted_split_bundle_transition_local_qmd_internal_bucket_role_transition_summary"
            ),
            "authoritative_family_status": summary.get("authoritative_family_status"),
            "authoritative_family_summary": summary.get("authoritative_family_summary"),
            "authoritative_family_metadata_only_changed_bucket_keys": summary.get(
                "authoritative_family_metadata_only_changed_bucket_keys"
            ),
            "authoritative_family_runtime_blocking_bucket_keys": summary.get(
                "authoritative_family_runtime_blocking_bucket_keys"
            ),
            "authoritative_family_runtime_only_blocking_bucket_keys": summary.get(
                "authoritative_family_runtime_only_blocking_bucket_keys"
            ),
            "authoritative_family_runtime_blocking_changed_bucket_keys": summary.get(
                "authoritative_family_runtime_blocking_changed_bucket_keys"
            ),
            "authoritative_family_carried_drift_bucket_keys": summary.get(
                "authoritative_family_carried_drift_bucket_keys"
            ),
            "authoritative_family_bundle_count_contract_review_status": summary.get(
                "authoritative_family_bundle_count_contract_review_status"
            ),
            "authoritative_family_bundle_count_contract_review_summary": summary.get(
                "authoritative_family_bundle_count_contract_review_summary"
            ),
            "authoritative_family_bundle_count_drift_lines": summary.get(
                "authoritative_family_bundle_count_drift_lines"
            ),
            "authoritative_family_pending_explicit_review_bucket_keys": summary.get(
                "authoritative_family_pending_explicit_review_bucket_keys"
            ),
            "authoritative_family_pending_explicit_review_bundle_count_drift_lines": summary.get(
                "authoritative_family_pending_explicit_review_bundle_count_drift_lines"
            ),
            "authoritative_family_next_action": summary.get("authoritative_family_next_action"),
            "matching_current_code_reread_continuity_status": summary.get(
                "matching_current_code_reread_continuity_status"
            ),
            "matching_current_code_reread_freeze_gate_status": summary.get(
                "matching_current_code_reread_freeze_gate_status"
            ),
            "matching_current_code_reread_runtime_retarget_gate_status": summary.get(
                "matching_current_code_reread_runtime_retarget_gate_status"
            ),
            "matching_current_code_reread_prior_family_report_reference_status": summary.get(
                "matching_current_code_reread_prior_family_report_reference_status"
            ),
            "matching_current_code_reread_prior_family_report_reference_summary": summary.get(
                "matching_current_code_reread_prior_family_report_reference_summary"
            ),
            "matching_current_code_reread_selected_bundle_count": summary.get(
                "matching_current_code_reread_selected_bundle_count"
            ),
            "matching_current_code_reread_selected_bundle_source": summary.get(
                "matching_current_code_reread_selected_bundle_source"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_status": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_status"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_summary": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_summary"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label"
            ),
            "matching_current_code_reread_active_latest_local_red_anchor_bundle_label": summary.get(
                "matching_current_code_reread_active_latest_local_red_anchor_bundle_label"
            ),
            "matching_current_code_reread_active_latest_local_red_anchor_relation_status": summary.get(
                "matching_current_code_reread_active_latest_local_red_anchor_relation_status"
            ),
            "matching_current_code_reread_active_latest_local_red_anchor_relation_summary": summary.get(
                "matching_current_code_reread_active_latest_local_red_anchor_relation_summary"
            ),
            "matching_current_code_reread_active_latest_local_red_anchor_summary": summary.get(
                "matching_current_code_reread_active_latest_local_red_anchor_summary"
            ),
            "matching_current_code_reread_newest_emitted_vs_active_red_anchor_status": summary.get(
                "matching_current_code_reread_newest_emitted_vs_active_red_anchor_status"
            ),
            "matching_current_code_reread_newest_emitted_vs_active_red_anchor_summary": summary.get(
                "matching_current_code_reread_newest_emitted_vs_active_red_anchor_summary"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_labels": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_labels"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_review_lines": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_review_lines"
            ),
            "matching_current_code_reread_active_latest_local_red_anchor_reopened_local_bucket_keys": summary.get(
                "matching_current_code_reread_active_latest_local_red_anchor_reopened_local_bucket_keys"
            ),
            "matching_current_code_reread_active_latest_local_red_anchor_reopened_local_bucket_labels": summary.get(
                "matching_current_code_reread_active_latest_local_red_anchor_reopened_local_bucket_labels"
            ),
            "matching_current_code_reread_active_latest_local_red_anchor_reopened_local_review_lines": summary.get(
                "matching_current_code_reread_active_latest_local_red_anchor_reopened_local_review_lines"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_reopened_local_bucket_keys": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_reopened_local_bucket_keys"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_reopened_local_bucket_labels": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_reopened_local_bucket_labels"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_reopened_local_review_lines": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_reopened_local_review_lines"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_local_qmd_internal_bucket_keys": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_local_qmd_internal_bucket_keys"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_local_qmd_internal_bucket_labels": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_local_qmd_internal_bucket_labels"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_local_qmd_internal_review_lines": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_local_qmd_internal_review_lines"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_local_qmd_default_order": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_local_qmd_default_order"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_local_qmd_replay_order": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_local_qmd_replay_order"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_local_qmd_after_reset_order": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_local_qmd_after_reset_order"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_local_smart_query_default_order": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_local_smart_query_default_order"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_local_smart_query_replay_order": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_local_smart_query_replay_order"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_local_smart_query_replay_lex_only_order": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_local_smart_query_replay_lex_only_order"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_local_smart_query_replay_vec_only_order": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_local_smart_query_replay_vec_only_order"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_local_qmd_order_summary": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_local_qmd_order_summary"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_local_smart_query_order_summary": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_local_smart_query_order_summary"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_default_order_first_divergence": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_default_order_first_divergence"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_replay_order_first_divergence": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_replay_order_first_divergence"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_order_vs_replay_first_divergence": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_order_vs_replay_first_divergence"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_after_reset_order_first_divergence": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_after_reset_order_first_divergence"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_local_default_exact_match": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_local_default_exact_match"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_local_default_alignment_status": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_local_default_alignment_status"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_local_default_alignment_summary": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_local_default_alignment_summary"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_local_replay_exact_match": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_local_replay_exact_match"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_local_replay_alignment_status": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_local_replay_alignment_status"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_local_replay_alignment_summary": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_local_replay_alignment_summary"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_local_replay_lex_only_exact_match": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_local_replay_lex_only_exact_match"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_local_replay_vec_only_exact_match": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_local_replay_vec_only_exact_match"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_local_replay_lex_only_divergence": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_local_replay_lex_only_divergence"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_local_replay_vec_only_divergence": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_local_replay_vec_only_divergence"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_local_shape_summary": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_local_shape_summary"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_local_qmd_internal_shape_summary": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_local_qmd_internal_shape_summary"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_qmd_default_replay_relation_status": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_qmd_default_replay_relation_status"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_qmd_default_replay_relation_summary": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_qmd_default_replay_relation_summary"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_after_reset_row_relation": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_after_reset_row_relation"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_after_reset_row_relation_summary": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_after_reset_row_relation_summary"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_after_reset_matching_smart_query_rows": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_after_reset_matching_smart_query_rows"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_after_reset_vs_smart_query_default_first_divergence": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_after_reset_vs_smart_query_default_first_divergence"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_after_reset_vs_smart_query_replay_first_divergence": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_after_reset_vs_smart_query_replay_first_divergence"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_after_reset_qmd_row_relation": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_after_reset_qmd_row_relation"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_after_reset_qmd_row_relation_summary": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_after_reset_qmd_row_relation_summary"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_after_reset_matching_qmd_rows": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_after_reset_matching_qmd_rows"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_after_reset_vs_qmd_default_first_divergence": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_after_reset_vs_qmd_default_first_divergence"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_after_reset_vs_qmd_replay_first_divergence": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_after_reset_vs_qmd_replay_first_divergence"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_query_document_source": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_query_document_source"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_query_document_signature": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_query_document_signature"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_expansion_signature": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_expansion_signature"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_query_shape_summary": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_query_shape_summary"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_authority_note": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_authority_note"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_status": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_status"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_summary": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_summary"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_bundle_label": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_bundle_label"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_current_bundle_label": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_current_bundle_label"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_relation_status": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_relation_status"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_current_relation_status": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_current_relation_status"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_relation_summary": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_relation_summary"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_current_relation_summary": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_current_relation_summary"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_bundle_label": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_bundle_label"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_bundle_label": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_bundle_label"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_status": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_status"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_summary": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_summary"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_reopened_local_bucket_keys": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_reopened_local_bucket_keys"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_reopened_local_bucket_labels": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_reopened_local_bucket_labels"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_reopened_local_review_lines": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_reopened_local_review_lines"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_keys": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_keys"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_labels": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_labels"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_local_qmd_internal_review_lines": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_local_qmd_internal_review_lines"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_current_reopened_local_bucket_keys": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_current_reopened_local_bucket_keys"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_current_reopened_local_bucket_labels": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_current_reopened_local_bucket_labels"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_current_reopened_local_review_lines": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_current_reopened_local_review_lines"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_keys": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_keys"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_labels": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_labels"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_current_local_qmd_internal_review_lines": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_current_local_qmd_internal_review_lines"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_bucket_keys": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_bucket_keys"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_bucket_labels": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_bucket_labels"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_review_lines": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_review_lines"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_bucket_keys": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_bucket_keys"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_bucket_labels": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_bucket_labels"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_review_lines": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_review_lines"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_latest_local_anchor_bucket_role_transition_summary": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_latest_local_anchor_bucket_role_transition_summary"
            ),
            "matching_current_code_reread_newest_emitted_split_bundle_transition_local_qmd_internal_bucket_role_transition_summary": summary.get(
                "matching_current_code_reread_newest_emitted_split_bundle_transition_local_qmd_internal_bucket_role_transition_summary"
            ),
            "matching_current_code_reread_status": summary.get("matching_current_code_reread_status"),
            "matching_current_code_reread_summary": summary.get(
                "matching_current_code_reread_summary"
            ),
            "matching_current_code_reread_metadata_only_changed_bucket_keys": summary.get(
                "matching_current_code_reread_metadata_only_changed_bucket_keys"
            ),
            "matching_current_code_reread_runtime_blocking_bucket_keys": summary.get(
                "matching_current_code_reread_runtime_blocking_bucket_keys"
            ),
            "matching_current_code_reread_runtime_only_blocking_bucket_keys": summary.get(
                "matching_current_code_reread_runtime_only_blocking_bucket_keys"
            ),
            "matching_current_code_reread_runtime_blocking_changed_bucket_keys": summary.get(
                "matching_current_code_reread_runtime_blocking_changed_bucket_keys"
            ),
            "matching_current_code_reread_carried_drift_bucket_keys": summary.get(
                "matching_current_code_reread_carried_drift_bucket_keys"
            ),
            "matching_current_code_reread_bundle_count_contract_review_status": summary.get(
                "matching_current_code_reread_bundle_count_contract_review_status"
            ),
            "matching_current_code_reread_bundle_count_contract_review_summary": summary.get(
                "matching_current_code_reread_bundle_count_contract_review_summary"
            ),
            "matching_current_code_reread_bundle_count_drift_lines": summary.get(
                "matching_current_code_reread_bundle_count_drift_lines"
            ),
            "matching_current_code_reread_pending_explicit_review_bucket_keys": summary.get(
                "matching_current_code_reread_pending_explicit_review_bucket_keys"
            ),
            "matching_current_code_reread_pending_explicit_review_bundle_count_drift_lines": summary.get(
                "matching_current_code_reread_pending_explicit_review_bundle_count_drift_lines"
            ),
            "matching_current_code_reread_next_action": summary.get(
                "matching_current_code_reread_next_action"
            ),
            "current_code_honesty_delta_status": summary.get("current_code_honesty_delta_status"),
            "current_code_honesty_delta_summary": summary.get("current_code_honesty_delta_summary"),
            "matching_current_code_reread_current_code_honesty_delta_status": summary.get(
                "matching_current_code_reread_current_code_honesty_delta_status"
            ),
            "matching_current_code_reread_current_code_honesty_delta_summary": summary.get(
                "matching_current_code_reread_current_code_honesty_delta_summary"
            ),
            "authoritative_runtime_only_blocking_bucket_keys": summary.get(
                "authoritative_runtime_only_blocking_bucket_keys"
            ),
            "current_code_runtime_only_blocking_bucket_keys": summary.get(
                "current_code_runtime_only_blocking_bucket_keys"
            ),
            "shared_runtime_only_blocking_bucket_keys": summary.get(
                "shared_runtime_only_blocking_bucket_keys"
            ),
            "current_code_only_runtime_only_blocking_bucket_keys": summary.get(
                "current_code_only_runtime_only_blocking_bucket_keys"
            ),
            "authoritative_only_runtime_only_blocking_bucket_keys": summary.get(
                "authoritative_only_runtime_only_blocking_bucket_keys"
            ),
            "authoritative_carried_but_current_code_runtime_only_bucket_keys": summary.get(
                "authoritative_carried_but_current_code_runtime_only_bucket_keys"
            ),
            "matching_current_code_reread_authoritative_runtime_only_blocking_bucket_keys": summary.get(
                "matching_current_code_reread_authoritative_runtime_only_blocking_bucket_keys"
            ),
            "matching_current_code_reread_current_code_runtime_only_blocking_bucket_keys": summary.get(
                "matching_current_code_reread_current_code_runtime_only_blocking_bucket_keys"
            ),
            "matching_current_code_reread_shared_runtime_only_blocking_bucket_keys": summary.get(
                "matching_current_code_reread_shared_runtime_only_blocking_bucket_keys"
            ),
            "matching_current_code_reread_current_code_only_runtime_only_blocking_bucket_keys": summary.get(
                "matching_current_code_reread_current_code_only_runtime_only_blocking_bucket_keys"
            ),
            "matching_current_code_reread_authoritative_only_runtime_only_blocking_bucket_keys": summary.get(
                "matching_current_code_reread_authoritative_only_runtime_only_blocking_bucket_keys"
            ),
            "matching_current_code_reread_authoritative_carried_but_current_code_runtime_only_bucket_keys": summary.get(
                "matching_current_code_reread_authoritative_carried_but_current_code_runtime_only_bucket_keys"
            ),
            "latest_local_anchor_freeze_vs_runtime_relation_summary": summary.get(
                "latest_local_anchor_freeze_vs_runtime_relation_summary"
            ),
        }
    )
    if is_pair_report:
        report.update(
            {
                "local_open_bucket_keys": summary.get("newest_local_pair_open_bucket_keys"),
                "local_closed_bucket_keys": summary.get("newest_local_pair_closed_bucket_keys"),
                "local_open_review_lines": summary.get("newest_local_pair_local_open_review_lines"),
                "local_default_exact_match": summary.get("newest_local_pair_local_default_exact_match"),
                "local_default_alignment_status": summary.get(
                    "newest_local_pair_local_default_alignment_status"
                ),
                "local_default_alignment_summary": summary.get(
                    "newest_local_pair_local_default_alignment_summary"
                ),
                "local_replay_exact_match": summary.get("newest_local_pair_local_replay_exact_match"),
                "local_replay_alignment_status": summary.get(
                    "newest_local_pair_local_replay_alignment_status"
                ),
                "local_replay_alignment_summary": summary.get(
                    "newest_local_pair_local_replay_alignment_summary"
                ),
                "local_replay_lex_only_exact_match": summary.get(
                    "newest_local_pair_local_replay_lex_only_exact_match"
                ),
                "local_replay_lex_only_divergence": summary.get(
                    "newest_local_pair_local_replay_lex_only_divergence"
                ),
                "local_replay_vec_only_exact_match": summary.get(
                    "newest_local_pair_local_replay_vec_only_exact_match"
                ),
                "local_replay_vec_only_divergence": summary.get(
                    "newest_local_pair_local_replay_vec_only_divergence"
                ),
                "local_qmd_internal_bucket_keys": summary.get(
                    "newest_local_pair_local_qmd_internal_bucket_keys"
                ),
                "local_qmd_internal_bucket_labels": summary.get(
                    "newest_local_pair_local_qmd_internal_bucket_labels"
                ),
                "local_qmd_internal_review_lines": summary.get(
                    "newest_local_pair_local_qmd_internal_review_lines"
                ),
                "local_qmd_internal_shape_summary": summary.get(
                    "newest_local_pair_local_qmd_internal_shape_summary"
                ),
                "local_qmd_order_summary": summary.get("newest_local_pair_local_qmd_order_summary"),
                "local_smart_query_order_summary": summary.get(
                    "newest_local_pair_local_smart_query_order_summary"
                ),
                "local_default_first_divergence": summary.get("default_order_first_divergence"),
                "local_replay_first_divergence": summary.get("replay_order_first_divergence"),
                "qmd_default_replay_first_divergence": summary.get(
                    "order_vs_replay_first_divergence"
                ),
                "local_after_reset_first_divergence": summary.get(
                    "after_reset_order_first_divergence"
                ),
                "local_qmd_default_order": summary.get("newest_local_pair_local_qmd_default_order"),
                "local_qmd_replay_order": summary.get("newest_local_pair_local_qmd_replay_order"),
                "local_qmd_after_reset_order": summary.get(
                    "newest_local_pair_local_qmd_after_reset_order"
                ),
                "local_smart_query_default_order": summary.get(
                    "newest_local_pair_local_smart_query_default_order"
                ),
                "local_smart_query_replay_order": summary.get(
                    "newest_local_pair_local_smart_query_replay_order"
                ),
                "local_smart_query_replay_lex_only_order": summary.get(
                    "newest_local_pair_local_smart_query_replay_lex_only_order"
                ),
                "local_smart_query_replay_vec_only_order": summary.get(
                    "newest_local_pair_local_smart_query_replay_vec_only_order"
                ),
                "qmd_default_replay_relation_status": summary.get(
                    "newest_local_pair_qmd_default_replay_relation_status"
                ),
                "qmd_default_replay_relation_summary": summary.get(
                    "newest_local_pair_qmd_default_replay_relation_summary"
                ),
                "query_document_source": summary.get("newest_local_pair_query_document_source"),
                "query_document_signature": summary.get(
                    "newest_local_pair_query_document_signature"
                ),
                "expansion_signature": summary.get("newest_local_pair_expansion_signature"),
                "query_shape_summary": summary.get("newest_local_pair_query_shape_summary"),
            }
        )
    elif report_local_summary_prefix is not None:
        report.update(
            {
                "newest_emitted_split_bundle_status": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_status"
                ),
                "newest_emitted_split_bundle_summary": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_summary"
                ),
                "newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label"
                ),
                "active_latest_local_red_anchor_bundle_label": summary.get(
                    f"{report_local_summary_prefix}_active_latest_local_red_anchor_bundle_label"
                ),
                "active_latest_local_red_anchor_relation_status": summary.get(
                    f"{report_local_summary_prefix}_active_latest_local_red_anchor_relation_status"
                ),
                "active_latest_local_red_anchor_relation_summary": summary.get(
                    f"{report_local_summary_prefix}_active_latest_local_red_anchor_relation_summary"
                ),
                "active_latest_local_red_anchor_summary": summary.get(
                    f"{report_local_summary_prefix}_active_latest_local_red_anchor_summary"
                ),
                "newest_emitted_vs_active_red_anchor_status": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_vs_active_red_anchor_status"
                ),
                "newest_emitted_vs_active_red_anchor_summary": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_vs_active_red_anchor_summary"
                ),
                "newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys"
                ),
                "newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_labels": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_labels"
                ),
                "newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_review_lines": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_review_lines"
                ),
                "active_latest_local_red_anchor_reopened_local_bucket_keys": summary.get(
                    f"{report_local_summary_prefix}_active_latest_local_red_anchor_reopened_local_bucket_keys"
                ),
                "active_latest_local_red_anchor_reopened_local_bucket_labels": summary.get(
                    f"{report_local_summary_prefix}_active_latest_local_red_anchor_reopened_local_bucket_labels"
                ),
                "active_latest_local_red_anchor_reopened_local_review_lines": summary.get(
                    f"{report_local_summary_prefix}_active_latest_local_red_anchor_reopened_local_review_lines"
                ),
                "previous_active_latest_local_red_anchor_bundle_label": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_bundle_label"
                ),
                "current_active_latest_local_red_anchor_bundle_label": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_bundle_label"
                ),
                "previous_active_latest_local_red_anchor_reopened_local_bucket_keys": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_bucket_keys"
                ),
                "previous_active_latest_local_red_anchor_reopened_local_bucket_labels": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_bucket_labels"
                ),
                "previous_active_latest_local_red_anchor_reopened_local_review_lines": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_review_lines"
                ),
                "current_active_latest_local_red_anchor_reopened_local_bucket_keys": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_bucket_keys"
                ),
                "current_active_latest_local_red_anchor_reopened_local_bucket_labels": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_bucket_labels"
                ),
                "current_active_latest_local_red_anchor_reopened_local_review_lines": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_review_lines"
                ),
                "active_latest_local_red_anchor_transition_status": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_status"
                ),
                "active_latest_local_red_anchor_transition_summary": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_summary"
                ),
                "newest_emitted_split_bundle_transition_latest_local_anchor_bucket_role_transition_summary": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_transition_latest_local_anchor_bucket_role_transition_summary"
                ),
                "newest_emitted_split_bundle_transition_local_qmd_internal_bucket_role_transition_summary": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_transition_local_qmd_internal_bucket_role_transition_summary"
                ),
                "latest_local_anchor_bucket_role_transition_previous_bucket_keys": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_transition_previous_reopened_local_bucket_keys"
                ),
                "latest_local_anchor_bucket_role_transition_previous_bucket_labels": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_transition_previous_reopened_local_bucket_labels"
                ),
                "latest_local_anchor_bucket_role_transition_previous_review_lines": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_transition_previous_reopened_local_review_lines"
                ),
                "latest_local_anchor_bucket_role_transition_current_bucket_keys": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_transition_current_reopened_local_bucket_keys"
                ),
                "latest_local_anchor_bucket_role_transition_current_bucket_labels": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_transition_current_reopened_local_bucket_labels"
                ),
                "latest_local_anchor_bucket_role_transition_current_review_lines": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_transition_current_reopened_local_review_lines"
                ),
                "latest_local_anchor_bucket_role_transition_summary": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_transition_latest_local_anchor_bucket_role_transition_summary"
                ),
                "local_qmd_internal_bucket_role_transition_previous_bucket_keys": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_keys"
                ),
                "local_qmd_internal_bucket_role_transition_previous_bucket_labels": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_labels"
                ),
                "local_qmd_internal_bucket_role_transition_previous_review_lines": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_transition_previous_local_qmd_internal_review_lines"
                ),
                "local_qmd_internal_bucket_role_transition_current_bucket_keys": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_keys"
                ),
                "local_qmd_internal_bucket_role_transition_current_bucket_labels": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_labels"
                ),
                "local_qmd_internal_bucket_role_transition_current_review_lines": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_transition_current_local_qmd_internal_review_lines"
                ),
                "local_qmd_internal_bucket_role_transition_summary": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_transition_local_qmd_internal_bucket_role_transition_summary"
                ),
                "newest_emitted_split_bundle_reopened_local_bucket_keys": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_reopened_local_bucket_keys"
                ),
                "newest_emitted_split_bundle_reopened_local_bucket_labels": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_reopened_local_bucket_labels"
                ),
                "newest_emitted_split_bundle_reopened_local_review_lines": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_reopened_local_review_lines"
                ),
                "newest_emitted_split_bundle_local_qmd_internal_bucket_keys": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_qmd_internal_bucket_keys"
                ),
                "newest_emitted_split_bundle_local_qmd_internal_bucket_labels": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_qmd_internal_bucket_labels"
                ),
                "newest_emitted_split_bundle_local_qmd_internal_review_lines": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_qmd_internal_review_lines"
                ),
                "newest_emitted_split_bundle_local_qmd_internal_shape_summary": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_qmd_internal_shape_summary"
                ),
                "newest_emitted_split_bundle_local_qmd_order_summary": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_qmd_order_summary"
                ),
                "newest_emitted_split_bundle_local_smart_query_order_summary": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_smart_query_order_summary"
                ),
                "newest_emitted_split_bundle_local_replay_lex_only_exact_match": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_replay_lex_only_exact_match"
                ),
                "newest_emitted_split_bundle_local_replay_vec_only_exact_match": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_replay_vec_only_exact_match"
                ),
                "newest_emitted_split_bundle_local_replay_lex_only_divergence": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_replay_lex_only_divergence"
                ),
                "newest_emitted_split_bundle_local_replay_vec_only_divergence": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_replay_vec_only_divergence"
                ),
                "newest_emitted_split_bundle_local_default_exact_match": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_default_exact_match"
                ),
                "newest_emitted_split_bundle_local_default_alignment_status": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_default_alignment_status"
                ),
                "newest_emitted_split_bundle_local_default_alignment_summary": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_default_alignment_summary"
                ),
                "newest_emitted_split_bundle_local_replay_exact_match": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_replay_exact_match"
                ),
                "newest_emitted_split_bundle_local_replay_alignment_status": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_replay_alignment_status"
                ),
                "newest_emitted_split_bundle_local_replay_alignment_summary": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_replay_alignment_summary"
                ),
                "local_default_exact_match": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_default_exact_match"
                ),
                "local_default_alignment_status": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_default_alignment_status"
                ),
                "local_default_alignment_summary": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_default_alignment_summary"
                ),
                "local_replay_exact_match": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_replay_exact_match"
                ),
                "local_replay_alignment_status": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_replay_alignment_status"
                ),
                "local_replay_alignment_summary": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_replay_alignment_summary"
                ),
                "local_qmd_internal_bucket_keys": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_qmd_internal_bucket_keys"
                ),
                "local_qmd_internal_bucket_labels": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_qmd_internal_bucket_labels"
                ),
                "local_qmd_internal_review_lines": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_qmd_internal_review_lines"
                ),
                "local_qmd_internal_shape_summary": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_qmd_internal_shape_summary"
                ),
                "local_qmd_order_summary": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_qmd_order_summary"
                ),
                "local_smart_query_order_summary": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_smart_query_order_summary"
                ),
                "newest_emitted_split_bundle_default_order_first_divergence": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_default_order_first_divergence"
                ),
                "newest_emitted_split_bundle_replay_order_first_divergence": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_replay_order_first_divergence"
                ),
                "newest_emitted_split_bundle_order_vs_replay_first_divergence": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_order_vs_replay_first_divergence"
                ),
                "newest_emitted_split_bundle_after_reset_order_first_divergence": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_after_reset_order_first_divergence"
                ),
                "local_default_first_divergence": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_default_order_first_divergence"
                ),
                "local_replay_first_divergence": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_replay_order_first_divergence"
                ),
                "qmd_default_replay_first_divergence": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_order_vs_replay_first_divergence"
                ),
                "local_after_reset_first_divergence": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_after_reset_order_first_divergence"
                ),
                "local_qmd_default_order": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_qmd_default_order"
                ),
                "local_qmd_replay_order": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_qmd_replay_order"
                ),
                "local_qmd_after_reset_order": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_qmd_after_reset_order"
                ),
                "local_smart_query_default_order": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_smart_query_default_order"
                ),
                "local_smart_query_replay_order": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_smart_query_replay_order"
                ),
                "local_smart_query_replay_lex_only_order": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_smart_query_replay_lex_only_order"
                ),
                "local_smart_query_replay_vec_only_order": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_local_smart_query_replay_vec_only_order"
                ),
                "newest_emitted_split_bundle_qmd_default_replay_relation_status": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_qmd_default_replay_relation_status"
                ),
                "newest_emitted_split_bundle_qmd_default_replay_relation_summary": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_qmd_default_replay_relation_summary"
                ),
                "qmd_default_replay_relation_status": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_qmd_default_replay_relation_status"
                ),
                "qmd_default_replay_relation_summary": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_qmd_default_replay_relation_summary"
                ),
                "newest_emitted_split_bundle_after_reset_row_relation": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_after_reset_row_relation"
                ),
                "newest_emitted_split_bundle_after_reset_row_relation_summary": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_after_reset_row_relation_summary"
                ),
                "newest_emitted_split_bundle_after_reset_matching_smart_query_rows": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_after_reset_matching_smart_query_rows"
                ),
                "newest_emitted_split_bundle_after_reset_vs_smart_query_default_first_divergence": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_after_reset_vs_smart_query_default_first_divergence"
                ),
                "newest_emitted_split_bundle_after_reset_vs_smart_query_replay_first_divergence": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_after_reset_vs_smart_query_replay_first_divergence"
                ),
                "newest_emitted_split_bundle_after_reset_qmd_row_relation": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_after_reset_qmd_row_relation"
                ),
                "newest_emitted_split_bundle_after_reset_qmd_row_relation_summary": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_after_reset_qmd_row_relation_summary"
                ),
                "newest_emitted_split_bundle_after_reset_matching_qmd_rows": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_after_reset_matching_qmd_rows"
                ),
                "newest_emitted_split_bundle_after_reset_vs_qmd_default_first_divergence": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_after_reset_vs_qmd_default_first_divergence"
                ),
                "newest_emitted_split_bundle_after_reset_vs_qmd_replay_first_divergence": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_after_reset_vs_qmd_replay_first_divergence"
                ),
                "after_reset_row_relation": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_after_reset_row_relation"
                ),
                "after_reset_row_relation_summary": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_after_reset_row_relation_summary"
                ),
                "after_reset_matching_smart_query_rows": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_after_reset_matching_smart_query_rows"
                ),
                "after_reset_vs_smart_query_default_first_divergence": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_after_reset_vs_smart_query_default_first_divergence"
                ),
                "after_reset_vs_smart_query_replay_first_divergence": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_after_reset_vs_smart_query_replay_first_divergence"
                ),
                "after_reset_qmd_row_relation": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_after_reset_qmd_row_relation"
                ),
                "after_reset_qmd_row_relation_summary": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_after_reset_qmd_row_relation_summary"
                ),
                "after_reset_matching_qmd_rows": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_after_reset_matching_qmd_rows"
                ),
                "after_reset_vs_qmd_default_first_divergence": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_after_reset_vs_qmd_default_first_divergence"
                ),
                "after_reset_vs_qmd_replay_first_divergence": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_after_reset_vs_qmd_replay_first_divergence"
                ),
                "newest_emitted_split_bundle_query_document_source": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_query_document_source"
                ),
                "newest_emitted_split_bundle_query_document_signature": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_query_document_signature"
                ),
                "newest_emitted_split_bundle_expansion_signature": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_expansion_signature"
                ),
                "newest_emitted_split_bundle_query_shape_summary": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_query_shape_summary"
                ),
                "query_document_source": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_query_document_source"
                ),
                "query_document_signature": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_query_document_signature"
                ),
                "expansion_signature": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_expansion_signature"
                ),
                "query_shape_summary": summary.get(
                    f"{report_local_summary_prefix}_newest_emitted_split_bundle_query_shape_summary"
                ),
            }
        )
    copy_missing_direct_variability_fields(report, summary)
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _normalize_order(value: object) -> list[str] | None:
    if not isinstance(value, list):
        return None
    return [str(item) for item in value]


def _compute_first_divergence(left: object, right: object) -> str | None:
    left_order = _normalize_order(left)
    right_order = _normalize_order(right)
    if left_order is None or right_order is None:
        return None

    shared_length = min(len(left_order), len(right_order))
    for index in range(shared_length):
        left_item = left_order[index]
        right_item = right_order[index]
        if left_item != right_item:
            return f"#{index + 1}: {left_item} != {right_item}"

    if len(left_order) == len(right_order):
        return "none"
    if len(left_order) > len(right_order):
        return f"#{shared_length + 1}: {left_order[shared_length]} != <missing>"
    return f"#{shared_length + 1}: <missing> != {right_order[shared_length]}"


def _normalize_string_list(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value if item is not None and str(item)]


def _normalize_optional_string(value: object) -> str | None:
    normalized = str(value or "").strip()
    return normalized or None


def _resolve_newest_emitted_split_bundle_label(report: dict[str, object]) -> str | None:
    newest_emitted_split_bundle = report.get("newest_emitted_split_bundle")
    newest_emitted_split_bundle_dict = (
        newest_emitted_split_bundle if isinstance(newest_emitted_split_bundle, dict) else {}
    )
    newest_emitted_split_bundle_transition = report.get(
        "newest_emitted_split_bundle_transition"
    )
    newest_emitted_split_bundle_transition_dict = (
        newest_emitted_split_bundle_transition
        if isinstance(newest_emitted_split_bundle_transition, dict)
        else {}
    )

    transition_bundle_label = _normalize_optional_string(
        newest_emitted_split_bundle_transition_dict.get("current_bundle_label")
    )
    if transition_bundle_label is not None:
        return transition_bundle_label

    bundle_label = _normalize_optional_string(
        newest_emitted_split_bundle_dict.get("bundle_label")
    )
    if bundle_label is not None:
        return bundle_label

    relation_status = _normalize_optional_string(
        newest_emitted_split_bundle_transition_dict.get("current_relation_status")
    ) or _normalize_optional_string(newest_emitted_split_bundle_dict.get("status"))
    if relation_status == "locally_red_newest_bundle_is_active_red_anchor":
        return _normalize_optional_string(
            newest_emitted_split_bundle_dict.get("active_latest_local_red_anchor_bundle_label")
        )

    return None


def summarize_newest_local_query_shape(
    query_document_source: object,
    query_document_signature: object,
    expansion_signature: object,
) -> str:
    source = _normalize_optional_string(query_document_source) or "unknown"
    query_signature = _normalize_string_list(query_document_signature)
    expansion = _normalize_string_list(expansion_signature)
    query_signature_summary = " | ".join(query_signature) if query_signature else "unknown"
    expansion_signature_summary = " | ".join(expansion) if expansion else "unknown"
    return (
        f"source={source}; "
        f"query_signature={query_signature_summary}; "
        f"expansion_signature={expansion_signature_summary}"
    )


def summarize_named_order_rows(*named_rows: tuple[str, object]) -> str:
    summary_parts: list[str] = []
    for label, row in named_rows:
        normalized_row = _normalize_string_list(row)
        if normalized_row:
            summary_parts.append(f"{label}={', '.join(normalized_row)}")
    return "; ".join(summary_parts)


def summarize_bucket_role_transition(
    previous_bucket_labels: object,
    current_bucket_labels: object,
    *,
    unchanged_prefix: str,
    empty_summary: str,
    shared_prefix: str,
    removed_prefix: str,
    added_prefix: str,
) -> str:
    previous = _normalize_string_list(previous_bucket_labels)
    current = _normalize_string_list(current_bucket_labels)

    if previous == current:
        if not current:
            return empty_summary
        return f"{unchanged_prefix}: {', '.join(current)}"

    previous_set = set(previous)
    current_set = set(current)
    shared = [label for label in current if label in previous_set]
    removed = [label for label in previous if label not in current_set]
    added = [label for label in current if label not in previous_set]

    parts: list[str] = []
    if shared:
        parts.append(f"{shared_prefix}: {', '.join(shared)}")
    if removed:
        parts.append(f"{removed_prefix}: {', '.join(removed)}")
    if added:
        parts.append(f"{added_prefix}: {', '.join(added)}")
    return "; ".join(parts) or empty_summary


def derive_two_row_relation(
    probe_order: object,
    default_order: object,
    replay_order: object,
    *,
    default_row_key: str,
    replay_row_key: str,
    status_prefix: str,
    divergence_prefix: str,
) -> dict[str, object]:
    probe_vs_default_first_divergence = _compute_first_divergence(probe_order, default_order)
    probe_vs_replay_first_divergence = _compute_first_divergence(probe_order, replay_order)

    matching_rows: list[str] = []
    if probe_vs_default_first_divergence == "none":
        matching_rows.append(default_row_key)
    if probe_vs_replay_first_divergence == "none":
        matching_rows.append(replay_row_key)

    if probe_vs_default_first_divergence is None and probe_vs_replay_first_divergence is None:
        status = "not_captured"
    elif len(matching_rows) == 2:
        status = f"matches_{status_prefix}_default_and_replay"
    elif matching_rows == [default_row_key]:
        status = f"matches_{status_prefix}_default_only"
    elif matching_rows == [replay_row_key]:
        status = f"matches_{status_prefix}_replay_only"
    else:
        status = f"matches_neither_{status_prefix}_row"

    return {
        "status": status,
        f"matching_{status_prefix}_rows": matching_rows,
        f"{divergence_prefix}_default_first_divergence": probe_vs_default_first_divergence,
        f"{divergence_prefix}_replay_first_divergence": probe_vs_replay_first_divergence,
    }


def summarize_two_row_relation(
    relation: dict[str, object],
    *,
    subject_label: str,
    status_prefix: str,
    default_match_label: str,
    replay_match_label: str,
    neither_row_label: str,
) -> str:
    status = str(relation.get("status") or "")
    if status == f"matches_{status_prefix}_default_and_replay":
        return f"{subject_label} matches {default_match_label} and {replay_match_label}"
    if status == f"matches_{status_prefix}_default_only":
        return f"{subject_label} matches {default_match_label} only"
    if status == f"matches_{status_prefix}_replay_only":
        return f"{subject_label} matches {replay_match_label} only"
    if status == f"matches_neither_{status_prefix}_row":
        return f"{subject_label} matches neither {neither_row_label}"
    return f"{subject_label} relation not captured"


def summarize_after_reset_smart_query_row_relation(relation: dict[str, object]) -> str:
    return summarize_two_row_relation(
        relation,
        subject_label="after-reset",
        status_prefix="smart_query",
        default_match_label="smart-query default",
        replay_match_label="smart-query replay",
        neither_row_label="smart-query row",
    )


def summarize_after_reset_qmd_row_relation(relation: dict[str, object]) -> str:
    return summarize_two_row_relation(
        relation,
        subject_label="qmd after-reset",
        status_prefix="qmd",
        default_match_label="qmd default",
        replay_match_label="qmd replay",
        neither_row_label="qmd row",
    )


def derive_after_reset_row_relation(
    reset_order: object,
    smart_query_order: object,
    smart_query_replay_order: object,
) -> dict[str, object]:
    return derive_two_row_relation(
        reset_order,
        smart_query_order,
        smart_query_replay_order,
        default_row_key="smart_query_default",
        replay_row_key="smart_query_replay",
        status_prefix="smart_query",
        divergence_prefix="after_reset_vs_smart_query",
    )


def bucket_label(bucket_key: str) -> str:
    return BUCKET_LABELS.get(bucket_key, bucket_key)


def _format_bucket_review_line(bucket_key: str, relation_label: str, detail: object) -> str | None:
    if detail in (None, "", "none"):
        return None
    return f"{bucket_key}={relation_label} ({detail})"


def derive_newest_local_reopened_review_lines(
    default_order_first_divergence: object,
    replay_order_first_divergence: object,
    after_reset_order_first_divergence: object,
) -> list[str]:
    review_lines: list[str] = []
    for bucket_key, detail in (
        ("default_order", default_order_first_divergence),
        ("replay_order", replay_order_first_divergence),
        ("after_reset_order", after_reset_order_first_divergence),
    ):
        review_line = _format_bucket_review_line(bucket_key, bucket_label(bucket_key), detail)
        if review_line is not None:
            review_lines.append(review_line)
    return review_lines


def derive_newest_local_qmd_internal_review_lines(
    order_vs_replay_first_divergence: object,
    after_reset_qmd_row_relation: dict[str, object],
) -> list[str]:
    review_lines: list[str] = []
    replay_review_line = _format_bucket_review_line(
        "replay_order",
        "qmd replay vs default",
        order_vs_replay_first_divergence,
    )
    if replay_review_line is not None:
        review_lines.append(replay_review_line)

    if str(after_reset_qmd_row_relation.get("status") or "") in (
        "matches_qmd_replay_only",
        "matches_neither_qmd_row",
    ):
        after_reset_review_line = _format_bucket_review_line(
            "after_reset_order",
            "qmd after-reset vs default",
            after_reset_qmd_row_relation.get(
                "after_reset_vs_qmd_default_first_divergence"
            )
            or after_reset_qmd_row_relation.get("status"),
        )
        if after_reset_review_line is not None:
            review_lines.append(after_reset_review_line)

    return review_lines


def summarize_newest_local_qmd_internal_shape(
    order_vs_replay_first_divergence: object,
    after_reset_qmd_row_relation: dict[str, object],
) -> str:
    if order_vs_replay_first_divergence == "none":
        replay_summary = "qmd replay matches qmd default"
    elif order_vs_replay_first_divergence is None:
        replay_summary = "qmd replay relation not captured"
    else:
        replay_summary = f"qmd replay diverges from qmd default ({order_vs_replay_first_divergence})"

    after_reset_summary = summarize_after_reset_qmd_row_relation(
        after_reset_qmd_row_relation
    )

    return f"{replay_summary}; {after_reset_summary}"


def derive_qmd_default_replay_relation(order_vs_replay_first_divergence: object) -> dict[str, str]:
    if order_vs_replay_first_divergence == "none":
        return {
            "status": "collapsed",
            "summary": "qmd replay matches qmd default",
        }
    if order_vs_replay_first_divergence is None:
        return {
            "status": "not_captured",
            "summary": "qmd replay relation not captured",
        }
    return {
        "status": "diverged",
        "summary": f"qmd replay diverges from qmd default ({order_vs_replay_first_divergence})",
    }


def derive_local_exact_match_alignment(
    first_divergence: object,
    *,
    mode_label: str,
    scope_label: str,
) -> dict[str, object]:
    exact_match = first_divergence == "none"
    if exact_match:
        status = "exact_match"
        summary = (
            f"smart-query {mode_label} already exact-matches qmd {mode_label} on this {scope_label}"
        )
    elif first_divergence is None:
        status = "not_captured"
        summary = f"smart-query {mode_label} relation not captured on this {scope_label}"
    else:
        status = "diverged"
        summary = (
            f"smart-query {mode_label} still diverges from qmd {mode_label} ({first_divergence})"
        )
    return {
        "exact_match": exact_match,
        "status": status,
        "summary": summary,
    }


def derive_local_row_alignment_claim(
    qmd_default_order: object,
    qmd_replay_order: object,
    qmd_after_reset_order: object,
    smart_query_default_order: object,
    smart_query_replay_order: object,
    *,
    scope_label: str = "anchor",
) -> dict[str, object]:
    default_order_first_divergence = _compute_first_divergence(
        qmd_default_order,
        smart_query_default_order,
    )
    replay_order_first_divergence = _compute_first_divergence(
        qmd_replay_order,
        smart_query_replay_order,
    )
    local_default_alignment = derive_local_exact_match_alignment(
        default_order_first_divergence,
        mode_label="default",
        scope_label=scope_label,
    )
    local_replay_alignment = derive_local_exact_match_alignment(
        replay_order_first_divergence,
        mode_label="replay",
        scope_label=scope_label,
    )
    order_vs_replay_first_divergence = _compute_first_divergence(
        qmd_default_order,
        qmd_replay_order,
    )
    qmd_default_replay_relation = derive_qmd_default_replay_relation(
        order_vs_replay_first_divergence
    )
    after_reset_row_relation = derive_two_row_relation(
        qmd_after_reset_order,
        smart_query_default_order,
        smart_query_replay_order,
        default_row_key="smart_query_default",
        replay_row_key="smart_query_replay",
        status_prefix="smart_query",
        divergence_prefix="after_reset_vs_smart_query",
    )
    after_reset_qmd_row_relation = derive_two_row_relation(
        qmd_after_reset_order,
        qmd_default_order,
        qmd_replay_order,
        default_row_key="qmd_default",
        replay_row_key="qmd_replay",
        status_prefix="qmd",
        divergence_prefix="after_reset_vs_qmd",
    )
    after_reset_row_relation_summary = summarize_after_reset_smart_query_row_relation(
        after_reset_row_relation
    )
    after_reset_qmd_row_relation_summary = summarize_after_reset_qmd_row_relation(
        after_reset_qmd_row_relation
    )
    return {
        "default_order_first_divergence": default_order_first_divergence,
        "replay_order_first_divergence": replay_order_first_divergence,
        "local_default_exact_match": local_default_alignment["exact_match"],
        "local_default_alignment_status": local_default_alignment["status"],
        "local_default_alignment_summary": local_default_alignment["summary"],
        "local_replay_exact_match": local_replay_alignment["exact_match"],
        "local_replay_alignment_status": local_replay_alignment["status"],
        "local_replay_alignment_summary": local_replay_alignment["summary"],
        "order_vs_replay_first_divergence": order_vs_replay_first_divergence,
        "qmd_default_replay_relation_status": qmd_default_replay_relation["status"],
        "qmd_default_replay_relation_summary": qmd_default_replay_relation["summary"],
        "after_reset_order_first_divergence": after_reset_row_relation[
            "after_reset_vs_smart_query_default_first_divergence"
        ],
        "after_reset_row_relation": after_reset_row_relation["status"],
        "after_reset_row_relation_summary": after_reset_row_relation_summary,
        "after_reset_matching_smart_query_rows": after_reset_row_relation[
            "matching_smart_query_rows"
        ],
        "after_reset_vs_smart_query_default_first_divergence": after_reset_row_relation[
            "after_reset_vs_smart_query_default_first_divergence"
        ],
        "after_reset_vs_smart_query_replay_first_divergence": after_reset_row_relation[
            "after_reset_vs_smart_query_replay_first_divergence"
        ],
        "after_reset_qmd_row_relation": after_reset_qmd_row_relation["status"],
        "after_reset_qmd_row_relation_summary": after_reset_qmd_row_relation_summary,
        "after_reset_matching_qmd_rows": after_reset_qmd_row_relation[
            "matching_qmd_rows"
        ],
        "after_reset_vs_qmd_default_first_divergence": after_reset_qmd_row_relation[
            "after_reset_vs_qmd_default_first_divergence"
        ],
        "after_reset_vs_qmd_replay_first_divergence": after_reset_qmd_row_relation[
            "after_reset_vs_qmd_replay_first_divergence"
        ],
    }


def derive_newest_local_pair_claim(pair_report: dict[str, object]) -> dict[str, object]:
    split = pair_report.get("split")
    split_dict = split if isinstance(split, dict) else {}
    cache_reset = pair_report.get("cache_reset")
    cache_reset_dict = cache_reset if isinstance(cache_reset, dict) else {}
    cache_reset_split = cache_reset_dict.get("split")
    cache_reset_split_dict = cache_reset_split if isinstance(cache_reset_split, dict) else {}

    default_order_first_divergence = str(split_dict.get("order_vs_smart_query_first_divergence") or "unknown")
    replay_order_first_divergence = str(
        split_dict.get("replay_vs_smart_query_replay_first_divergence") or "unknown"
    )
    order_vs_replay_first_divergence = split_dict.get("order_vs_replay_first_divergence")
    if order_vs_replay_first_divergence is None:
        order_vs_replay_first_divergence = _compute_first_divergence(
            split_dict.get("order"),
            split_dict.get("replay_order"),
        )
    after_reset_smart_query_row_relation = derive_two_row_relation(
        cache_reset_split_dict.get("reset_order"),
        split_dict.get("smart_query_order"),
        split_dict.get("smart_query_replay_order"),
        default_row_key="smart_query_default",
        replay_row_key="smart_query_replay",
        status_prefix="smart_query",
        divergence_prefix="after_reset_vs_smart_query",
    )
    after_reset_qmd_row_relation = derive_two_row_relation(
        cache_reset_split_dict.get("reset_order"),
        split_dict.get("order"),
        split_dict.get("replay_order"),
        default_row_key="qmd_default",
        replay_row_key="qmd_replay",
        status_prefix="qmd",
        divergence_prefix="after_reset_vs_qmd",
    )
    after_reset_order_first_divergence = after_reset_smart_query_row_relation[
        "after_reset_vs_smart_query_default_first_divergence"
    ]
    local_default_alignment = derive_local_exact_match_alignment(
        default_order_first_divergence,
        mode_label="default",
        scope_label="sibling",
    )
    qmd_default_replay_relation = derive_qmd_default_replay_relation(
        order_vs_replay_first_divergence
    )
    local_replay_alignment = derive_local_exact_match_alignment(
        replay_order_first_divergence,
        mode_label="replay",
        scope_label="sibling",
    )
    after_reset_row_relation_summary = summarize_after_reset_smart_query_row_relation(
        after_reset_smart_query_row_relation
    )
    after_reset_qmd_row_relation_summary = summarize_after_reset_qmd_row_relation(
        after_reset_qmd_row_relation
    )

    local_open_bucket_keys: list[str] = []
    if default_order_first_divergence not in (None, "none"):
        local_open_bucket_keys.append("default_order")
    if replay_order_first_divergence not in (None, "none"):
        local_open_bucket_keys.append("replay_order")
    if after_reset_order_first_divergence not in (None, "none"):
        local_open_bucket_keys.append("after_reset_order")

    if default_order_first_divergence == "none" and replay_order_first_divergence == "none":
        if after_reset_order_first_divergence == "none":
            status = "green_on_default_and_replay_after_reset_closed"
        elif after_reset_order_first_divergence is None:
            status = "green_on_default_and_replay_after_reset_not_captured"
        else:
            status = "green_on_default_and_replay_after_reset_open"
    else:
        bucket_status_labels = {
            "default_order": "default",
            "replay_order": "replay",
            "after_reset_order": "after_reset",
        }
        open_status_labels = [bucket_status_labels.get(bucket_key, bucket_key) for bucket_key in local_open_bucket_keys]
        status = f"not_green_on_{'_and_'.join(open_status_labels)}"

    local_closed_bucket_keys: list[str] = []
    if default_order_first_divergence == "none":
        local_closed_bucket_keys.append("default_order")
    if replay_order_first_divergence == "none":
        local_closed_bucket_keys.append("replay_order")
    if after_reset_order_first_divergence == "none":
        local_closed_bucket_keys.append("after_reset_order")

    local_qmd_internal_bucket_keys: list[str] = []
    if order_vs_replay_first_divergence not in (None, "none"):
        local_qmd_internal_bucket_keys.append("replay_order")
    if after_reset_qmd_row_relation["status"] in (
        "matches_qmd_replay_only",
        "matches_neither_qmd_row",
    ):
        local_qmd_internal_bucket_keys.append("after_reset_order")
    local_qmd_internal_bucket_labels = [
        bucket_label(bucket_key) for bucket_key in local_qmd_internal_bucket_keys
    ]
    local_open_review_lines = derive_newest_local_reopened_review_lines(
        default_order_first_divergence,
        replay_order_first_divergence,
        after_reset_order_first_divergence,
    )
    local_qmd_internal_review_lines = derive_newest_local_qmd_internal_review_lines(
        order_vs_replay_first_divergence,
        after_reset_qmd_row_relation,
    )
    local_qmd_internal_shape_summary = summarize_newest_local_qmd_internal_shape(
        order_vs_replay_first_divergence,
        after_reset_qmd_row_relation,
    )
    replay_vs_smart_query_replay_lex_only_first_divergence = split_dict.get(
        "replay_vs_smart_query_replay_lex_only_first_divergence"
    )
    if replay_vs_smart_query_replay_lex_only_first_divergence is None:
        replay_vs_smart_query_replay_lex_only_first_divergence = _compute_first_divergence(
            split_dict.get("replay_order"),
            split_dict.get("smart_query_replay_lex_only_order"),
        )
    local_replay_lex_only_alignment = derive_local_exact_match_alignment(
        replay_vs_smart_query_replay_lex_only_first_divergence,
        mode_label="replay lex-only",
        scope_label="sibling",
    )
    replay_vs_smart_query_replay_vec_only_first_divergence = split_dict.get(
        "replay_vs_smart_query_replay_vec_only_first_divergence"
    )
    if replay_vs_smart_query_replay_vec_only_first_divergence is None:
        replay_vs_smart_query_replay_vec_only_first_divergence = _compute_first_divergence(
            split_dict.get("replay_order"),
            split_dict.get("smart_query_replay_vec_only_order"),
        )
    local_replay_vec_only_alignment = derive_local_exact_match_alignment(
        replay_vs_smart_query_replay_vec_only_first_divergence,
        mode_label="replay vec-only",
        scope_label="sibling",
    )
    query_document_source = _normalize_optional_string(split_dict.get("query_document_source"))
    query_document_signature = _normalize_string_list(split_dict.get("query_document_signature"))
    expansion_signature = _normalize_string_list(split_dict.get("expansion_signature"))
    query_shape_summary = summarize_newest_local_query_shape(
        query_document_source,
        query_document_signature,
        expansion_signature,
    )
    local_qmd_default_order = _normalize_string_list(split_dict.get("order"))
    local_qmd_replay_order = _normalize_string_list(split_dict.get("replay_order"))
    local_qmd_after_reset_order = _normalize_string_list(cache_reset_split_dict.get("reset_order"))
    local_smart_query_default_order = _normalize_string_list(split_dict.get("smart_query_order"))
    local_smart_query_replay_order = _normalize_string_list(split_dict.get("smart_query_replay_order"))
    local_smart_query_replay_lex_only_order = _normalize_string_list(
        split_dict.get("smart_query_replay_lex_only_order")
    )
    local_smart_query_replay_vec_only_order = _normalize_string_list(
        split_dict.get("smart_query_replay_vec_only_order")
    )
    local_qmd_order_summary = summarize_named_order_rows(
        ("default", local_qmd_default_order),
        ("replay", local_qmd_replay_order),
        ("after-reset", local_qmd_after_reset_order),
    )
    local_smart_query_order_summary = summarize_named_order_rows(
        ("default", local_smart_query_default_order),
        ("replay", local_smart_query_replay_order),
    )

    split_bundle_dir = str(pair_report.get("split_bundle_dir") or "").strip()
    bundle_label = str(pair_report.get("live_guard_bundle_label") or "").strip()
    if not bundle_label and split_bundle_dir:
        bundle_label = pathlib.Path(split_bundle_dir).name

    return {
        "status": status,
        "bundle_label": bundle_label or None,
        "split_bundle_dir": split_bundle_dir or None,
        "default_order_first_divergence": default_order_first_divergence,
        "replay_order_first_divergence": replay_order_first_divergence,
        "after_reset_order_first_divergence": after_reset_order_first_divergence,
        "after_reset_row_relation": after_reset_smart_query_row_relation["status"],
        "after_reset_row_relation_summary": after_reset_row_relation_summary,
        "after_reset_matching_smart_query_rows": after_reset_smart_query_row_relation[
            "matching_smart_query_rows"
        ],
        "after_reset_vs_smart_query_default_first_divergence": after_reset_smart_query_row_relation[
            "after_reset_vs_smart_query_default_first_divergence"
        ],
        "after_reset_vs_smart_query_replay_first_divergence": after_reset_smart_query_row_relation[
            "after_reset_vs_smart_query_replay_first_divergence"
        ],
        "after_reset_qmd_row_relation": after_reset_qmd_row_relation["status"],
        "after_reset_qmd_row_relation_summary": after_reset_qmd_row_relation_summary,
        "after_reset_matching_qmd_rows": after_reset_qmd_row_relation["matching_qmd_rows"],
        "after_reset_vs_qmd_default_first_divergence": after_reset_qmd_row_relation[
            "after_reset_vs_qmd_default_first_divergence"
        ],
        "after_reset_vs_qmd_replay_first_divergence": after_reset_qmd_row_relation[
            "after_reset_vs_qmd_replay_first_divergence"
        ],
        "local_open_bucket_keys": local_open_bucket_keys,
        "local_open_review_lines": local_open_review_lines,
        "local_closed_bucket_keys": local_closed_bucket_keys,
        "local_default_exact_match": local_default_alignment["exact_match"],
        "local_default_alignment_status": local_default_alignment["status"],
        "local_default_alignment_summary": local_default_alignment["summary"],
        "local_replay_exact_match": local_replay_alignment["exact_match"],
        "local_replay_alignment_status": local_replay_alignment["status"],
        "local_replay_alignment_summary": local_replay_alignment["summary"],
        "local_qmd_internal_bucket_keys": local_qmd_internal_bucket_keys,
        "local_qmd_internal_bucket_labels": local_qmd_internal_bucket_labels,
        "local_qmd_internal_review_lines": local_qmd_internal_review_lines,
        "local_qmd_internal_shape_summary": local_qmd_internal_shape_summary,
        "local_qmd_default_order": local_qmd_default_order,
        "local_qmd_replay_order": local_qmd_replay_order,
        "local_qmd_after_reset_order": local_qmd_after_reset_order,
        "local_smart_query_default_order": local_smart_query_default_order,
        "local_smart_query_replay_order": local_smart_query_replay_order,
        "local_smart_query_replay_lex_only_order": local_smart_query_replay_lex_only_order,
        "local_smart_query_replay_vec_only_order": local_smart_query_replay_vec_only_order,
        "local_qmd_order_summary": local_qmd_order_summary,
        "local_smart_query_order_summary": local_smart_query_order_summary,
        "local_replay_lex_only_exact_match": local_replay_lex_only_alignment["exact_match"],
        "local_replay_lex_only_divergence": replay_vs_smart_query_replay_lex_only_first_divergence,
        "local_replay_vec_only_exact_match": local_replay_vec_only_alignment["exact_match"],
        "local_replay_vec_only_divergence": replay_vs_smart_query_replay_vec_only_first_divergence,
        "qmd_default_replay_relation_status": qmd_default_replay_relation["status"],
        "qmd_default_replay_relation_summary": qmd_default_replay_relation["summary"],
        "query_document_source": query_document_source,
        "query_document_signature": query_document_signature,
        "expansion_signature": expansion_signature,
        "query_shape_summary": query_shape_summary,
        "order_vs_replay_first_divergence": order_vs_replay_first_divergence,
        "qmd_source_dist_root": (
            pair_report.get("qmd_source_inspection", {}).get("dist_root")
            if isinstance(pair_report.get("qmd_source_inspection"), dict)
            else None
        ),
    }


def derive_family_claim(
    report: dict[str, object],
    *,
    newest_local_pair_claim: dict[str, object] | None = None,
    newest_local_pair_report: dict[str, object] | None = None,
) -> dict[str, object]:
    continuity = report.get("compatibility_target_contract_continuity")
    continuity_dict = continuity if isinstance(continuity, dict) else {}
    freeze_gate = report.get("compatibility_target_freeze_gate")
    freeze_gate_dict = freeze_gate if isinstance(freeze_gate, dict) else {}
    freeze_vs_runtime = report.get("freeze_vs_runtime_decision")
    freeze_vs_runtime_dict = freeze_vs_runtime if isinstance(freeze_vs_runtime, dict) else {}
    runtime_retarget_gate = report.get("runtime_retarget_gate")
    runtime_retarget_gate_dict = runtime_retarget_gate if isinstance(runtime_retarget_gate, dict) else {}
    newest_emitted_split_bundle = report.get("newest_emitted_split_bundle")
    newest_emitted_split_bundle_dict = (
        newest_emitted_split_bundle if isinstance(newest_emitted_split_bundle, dict) else {}
    )
    newest_emitted_split_bundle_transition = report.get(
        "newest_emitted_split_bundle_transition"
    )
    newest_emitted_split_bundle_transition_dict = (
        newest_emitted_split_bundle_transition
        if isinstance(newest_emitted_split_bundle_transition, dict)
        else {}
    )
    newest_local_pair_claim_dict = (
        newest_local_pair_claim if isinstance(newest_local_pair_claim, dict) else {}
    )
    newest_local_pair_report_dict = (
        newest_local_pair_report if isinstance(newest_local_pair_report, dict) else {}
    )
    newest_local_pair_split = newest_local_pair_report_dict.get("split")
    newest_local_pair_split_dict = (
        newest_local_pair_split if isinstance(newest_local_pair_split, dict) else {}
    )
    newest_local_pair_cache_reset = newest_local_pair_report_dict.get("cache_reset")
    newest_local_pair_cache_reset_dict = (
        newest_local_pair_cache_reset
        if isinstance(newest_local_pair_cache_reset, dict)
        else {}
    )
    newest_local_pair_cache_reset_split = newest_local_pair_cache_reset_dict.get("split")
    newest_local_pair_cache_reset_split_dict = (
        newest_local_pair_cache_reset_split
        if isinstance(newest_local_pair_cache_reset_split, dict)
        else {}
    )
    prior_family_report_reference = report.get("prior_family_report_reference")
    prior_family_report_reference_dict = (
        prior_family_report_reference if isinstance(prior_family_report_reference, dict) else {}
    )
    explicit_bundle_count_contract_decision = (
        continuity_dict.get("explicit_bundle_count_contract_decision")
        or freeze_gate_dict.get("explicit_bundle_count_contract_decision")
        or freeze_vs_runtime_dict.get("explicit_bundle_count_contract_decision")
    )
    explicit_bundle_count_contract_decision_dict = (
        explicit_bundle_count_contract_decision
        if isinstance(explicit_bundle_count_contract_decision, dict)
        else {}
    )
    compatibility_target_narrowing = report.get("compatibility_target_narrowing")
    compatibility_target_narrowing_dict = (
        compatibility_target_narrowing if isinstance(compatibility_target_narrowing, dict) else {}
    )
    bundle_count_contract_review = derive_bundle_count_contract_review(
        explicit_bundle_count_contract_decision_dict
    )
    newest_local_pair_bundle_label = _normalize_optional_string(
        newest_local_pair_claim_dict.get("bundle_label")
    )
    newest_emitted_split_bundle_label = _resolve_newest_emitted_split_bundle_label(report)
    newest_emitted_matches_newest_local_pair = (
        newest_emitted_split_bundle_label is not None
        and newest_emitted_split_bundle_label == newest_local_pair_bundle_label
    )
    newest_emitted_split_bundle_query_document_source = _normalize_optional_string(
        newest_emitted_split_bundle_dict.get("query_document_source")
    )
    if (
        newest_emitted_split_bundle_query_document_source is None
        and newest_emitted_matches_newest_local_pair
    ):
        newest_emitted_split_bundle_query_document_source = _normalize_optional_string(
            newest_local_pair_claim_dict.get("query_document_source")
        )
    newest_emitted_split_bundle_query_document_signature = _normalize_string_list(
        newest_emitted_split_bundle_dict.get("query_document_signature")
    )
    if (
        not newest_emitted_split_bundle_query_document_signature
        and newest_emitted_matches_newest_local_pair
    ):
        newest_emitted_split_bundle_query_document_signature = _normalize_string_list(
            newest_local_pair_claim_dict.get("query_document_signature")
        )
    newest_emitted_split_bundle_expansion_signature = _normalize_string_list(
        newest_emitted_split_bundle_dict.get("expansion_signature")
    )
    if (
        not newest_emitted_split_bundle_expansion_signature
        and newest_emitted_matches_newest_local_pair
    ):
        newest_emitted_split_bundle_expansion_signature = _normalize_string_list(
            newest_local_pair_claim_dict.get("expansion_signature")
        )
    newest_emitted_split_bundle_query_shape_summary = summarize_newest_local_query_shape(
        newest_emitted_split_bundle_query_document_source,
        newest_emitted_split_bundle_query_document_signature,
        newest_emitted_split_bundle_expansion_signature,
    )
    newest_emitted_split_bundle_local_qmd_default_order = _normalize_string_list(
        newest_emitted_split_bundle_dict.get("local_qmd_default_order")
    )
    if (
        not newest_emitted_split_bundle_local_qmd_default_order
        and newest_emitted_matches_newest_local_pair
    ):
        newest_emitted_split_bundle_local_qmd_default_order = _normalize_string_list(
            newest_local_pair_split_dict.get("order")
        )
    newest_emitted_split_bundle_local_qmd_replay_order = _normalize_string_list(
        newest_emitted_split_bundle_dict.get("local_qmd_replay_order")
    )
    if (
        not newest_emitted_split_bundle_local_qmd_replay_order
        and newest_emitted_matches_newest_local_pair
    ):
        newest_emitted_split_bundle_local_qmd_replay_order = _normalize_string_list(
            newest_local_pair_split_dict.get("replay_order")
        )
    newest_emitted_split_bundle_local_qmd_after_reset_order = _normalize_string_list(
        newest_emitted_split_bundle_dict.get("local_qmd_after_reset_order")
    )
    if (
        not newest_emitted_split_bundle_local_qmd_after_reset_order
        and newest_emitted_matches_newest_local_pair
    ):
        newest_emitted_split_bundle_local_qmd_after_reset_order = _normalize_string_list(
            newest_local_pair_cache_reset_split_dict.get("reset_order")
        )
    newest_emitted_split_bundle_local_smart_query_default_order = _normalize_string_list(
        newest_emitted_split_bundle_dict.get("local_smart_query_default_order")
    )
    if (
        not newest_emitted_split_bundle_local_smart_query_default_order
        and newest_emitted_matches_newest_local_pair
    ):
        newest_emitted_split_bundle_local_smart_query_default_order = _normalize_string_list(
            newest_local_pair_split_dict.get("smart_query_order")
        )
    newest_emitted_split_bundle_local_smart_query_replay_order = _normalize_string_list(
        newest_emitted_split_bundle_dict.get("local_smart_query_replay_order")
    )
    if (
        not newest_emitted_split_bundle_local_smart_query_replay_order
        and newest_emitted_matches_newest_local_pair
    ):
        newest_emitted_split_bundle_local_smart_query_replay_order = _normalize_string_list(
            newest_local_pair_split_dict.get("smart_query_replay_order")
        )
    newest_emitted_split_bundle_local_smart_query_replay_lex_only_order = _normalize_string_list(
        newest_emitted_split_bundle_dict.get("local_smart_query_replay_lex_only_order")
    )
    if (
        not newest_emitted_split_bundle_local_smart_query_replay_lex_only_order
        and newest_emitted_matches_newest_local_pair
    ):
        newest_emitted_split_bundle_local_smart_query_replay_lex_only_order = _normalize_string_list(
            newest_local_pair_split_dict.get("smart_query_replay_lex_only_order")
        )
    newest_emitted_split_bundle_local_smart_query_replay_vec_only_order = _normalize_string_list(
        newest_emitted_split_bundle_dict.get("local_smart_query_replay_vec_only_order")
    )
    if (
        not newest_emitted_split_bundle_local_smart_query_replay_vec_only_order
        and newest_emitted_matches_newest_local_pair
    ):
        newest_emitted_split_bundle_local_smart_query_replay_vec_only_order = _normalize_string_list(
            newest_local_pair_split_dict.get("smart_query_replay_vec_only_order")
        )
    newest_emitted_split_bundle_local_relation_claim = derive_local_row_alignment_claim(
        newest_emitted_split_bundle_local_qmd_default_order,
        newest_emitted_split_bundle_local_qmd_replay_order,
        newest_emitted_split_bundle_local_qmd_after_reset_order,
        newest_emitted_split_bundle_local_smart_query_default_order,
        newest_emitted_split_bundle_local_smart_query_replay_order,
    )
    newest_emitted_split_bundle_reopened_local_bucket_keys = _normalize_string_list(
        newest_emitted_split_bundle_dict.get("reopened_local_bucket_keys")
    )
    if (
        not newest_emitted_split_bundle_reopened_local_bucket_keys
        and newest_emitted_matches_newest_local_pair
    ):
        newest_emitted_split_bundle_reopened_local_bucket_keys = _normalize_string_list(
            newest_local_pair_claim_dict.get("local_open_bucket_keys")
        )
    newest_emitted_split_bundle_reopened_local_bucket_labels = _normalize_string_list(
        newest_emitted_split_bundle_dict.get("reopened_local_bucket_labels")
    )
    if not newest_emitted_split_bundle_reopened_local_bucket_labels:
        newest_emitted_split_bundle_reopened_local_bucket_labels = [
            bucket_label(bucket_key)
            for bucket_key in newest_emitted_split_bundle_reopened_local_bucket_keys
        ]
    newest_emitted_split_bundle_reopened_local_review_lines = _normalize_string_list(
        newest_emitted_split_bundle_dict.get("reopened_local_review_lines")
    )
    if (
        not newest_emitted_split_bundle_reopened_local_review_lines
        and newest_emitted_matches_newest_local_pair
    ):
        newest_emitted_split_bundle_reopened_local_review_lines = _normalize_string_list(
            newest_local_pair_claim_dict.get("local_open_review_lines")
        )
    newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys = _normalize_string_list(
        newest_emitted_split_bundle_dict.get(
            "active_latest_local_red_anchor_reopened_local_bucket_keys"
        )
    )
    if (
        not newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys
        and newest_emitted_matches_newest_local_pair
        and newest_emitted_split_bundle_label
        and newest_emitted_split_bundle_label
        == _normalize_optional_string(
            newest_emitted_split_bundle_dict.get(
                "active_latest_local_red_anchor_bundle_label"
            )
        )
    ):
        newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys = _normalize_string_list(
            newest_local_pair_claim_dict.get("local_open_bucket_keys")
        )
    newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_labels = _normalize_string_list(
        newest_emitted_split_bundle_dict.get(
            "active_latest_local_red_anchor_reopened_local_bucket_labels"
        )
    )
    if not newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_labels:
        newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_labels = [
            bucket_label(bucket_key)
            for bucket_key in newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys
        ]
    newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_review_lines = _normalize_string_list(
        newest_emitted_split_bundle_dict.get(
            "active_latest_local_red_anchor_reopened_local_review_lines"
        )
    )
    if (
        not newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_review_lines
        and newest_emitted_matches_newest_local_pair
        and newest_emitted_split_bundle_label
        and newest_emitted_split_bundle_label
        == _normalize_optional_string(
            newest_emitted_split_bundle_dict.get(
                "active_latest_local_red_anchor_bundle_label"
            )
        )
    ):
        newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_review_lines = _normalize_string_list(
            newest_local_pair_claim_dict.get("local_open_review_lines")
        )
    newest_emitted_split_bundle_local_qmd_internal_bucket_keys = _normalize_string_list(
        newest_emitted_split_bundle_dict.get("local_qmd_internal_bucket_keys")
    )
    if (
        not newest_emitted_split_bundle_local_qmd_internal_bucket_keys
        and newest_emitted_matches_newest_local_pair
    ):
        newest_emitted_split_bundle_local_qmd_internal_bucket_keys = _normalize_string_list(
            newest_local_pair_claim_dict.get("local_qmd_internal_bucket_keys")
        )
    newest_emitted_split_bundle_local_qmd_internal_bucket_labels = _normalize_string_list(
        newest_emitted_split_bundle_dict.get("local_qmd_internal_bucket_labels")
    )
    if (
        not newest_emitted_split_bundle_local_qmd_internal_bucket_labels
        and newest_emitted_matches_newest_local_pair
    ):
        newest_emitted_split_bundle_local_qmd_internal_bucket_labels = _normalize_string_list(
            newest_local_pair_claim_dict.get("local_qmd_internal_bucket_labels")
        )
    newest_emitted_split_bundle_local_qmd_internal_shape_summary = str(
        newest_emitted_split_bundle_dict.get("local_qmd_internal_shape_summary") or ""
    )
    if (
        not newest_emitted_split_bundle_local_qmd_internal_shape_summary
        and newest_emitted_matches_newest_local_pair
    ):
        newest_emitted_split_bundle_local_qmd_internal_shape_summary = str(
            newest_local_pair_claim_dict.get("local_qmd_internal_shape_summary") or ""
        )
    newest_emitted_split_bundle_local_qmd_internal_review_lines = _normalize_string_list(
        newest_emitted_split_bundle_dict.get("local_qmd_internal_review_lines")
    )
    if (
        not newest_emitted_split_bundle_local_qmd_internal_review_lines
        and newest_emitted_matches_newest_local_pair
    ):
        newest_emitted_split_bundle_local_qmd_internal_review_lines = _normalize_string_list(
            newest_local_pair_claim_dict.get("local_qmd_internal_review_lines")
        )
    newest_emitted_split_bundle_missing_qmd_replay_order = (
        not newest_emitted_split_bundle_local_qmd_replay_order
        and newest_emitted_matches_newest_local_pair
    )
    newest_emitted_split_bundle_local_replay_exact_match = bool(
        newest_local_pair_claim_dict.get("local_replay_exact_match")
        if newest_emitted_split_bundle_missing_qmd_replay_order
        else (
            newest_emitted_split_bundle_dict.get("local_replay_exact_match")
            if newest_emitted_split_bundle_dict.get("local_replay_exact_match") is not None
            else newest_emitted_split_bundle_local_relation_claim.get(
                "local_replay_exact_match"
            )
        )
    )
    newest_emitted_split_bundle_local_replay_alignment_status = str(
        (
            newest_local_pair_claim_dict.get("local_replay_alignment_status")
            if newest_emitted_split_bundle_missing_qmd_replay_order
            else newest_emitted_split_bundle_dict.get("local_replay_alignment_status")
            or newest_emitted_split_bundle_local_relation_claim.get(
                "local_replay_alignment_status"
            )
        )
        or "unknown"
    )
    newest_emitted_split_bundle_local_replay_alignment_summary = str(
        (
            newest_local_pair_claim_dict.get("local_replay_alignment_summary")
            if newest_emitted_split_bundle_missing_qmd_replay_order
            else newest_emitted_split_bundle_dict.get("local_replay_alignment_summary")
            or newest_emitted_split_bundle_local_relation_claim.get(
                "local_replay_alignment_summary"
            )
        )
        or ""
    )
    newest_emitted_split_bundle_qmd_default_replay_relation_status = str(
        (
            newest_local_pair_claim_dict.get("qmd_default_replay_relation_status")
            if newest_emitted_split_bundle_missing_qmd_replay_order
            else newest_emitted_split_bundle_local_relation_claim.get(
                "qmd_default_replay_relation_status"
            )
        )
        or "unknown"
    )
    newest_emitted_split_bundle_qmd_default_replay_relation_summary = str(
        (
            newest_local_pair_claim_dict.get("qmd_default_replay_relation_summary")
            if newest_emitted_split_bundle_missing_qmd_replay_order
            else newest_emitted_split_bundle_local_relation_claim.get(
                "qmd_default_replay_relation_summary"
            )
        )
        or ""
    )
    newest_emitted_split_bundle_after_reset_qmd_row_relation = str(
        (
            newest_local_pair_claim_dict.get("after_reset_qmd_row_relation")
            if newest_emitted_split_bundle_missing_qmd_replay_order
            else newest_emitted_split_bundle_local_relation_claim.get(
                "after_reset_qmd_row_relation"
            )
        )
        or "unknown"
    )
    newest_emitted_split_bundle_after_reset_row_relation_summary = str(
        newest_emitted_split_bundle_local_relation_claim.get("after_reset_row_relation_summary")
        or ""
    )
    newest_emitted_split_bundle_after_reset_qmd_row_relation_summary = str(
        (
            newest_local_pair_claim_dict.get("after_reset_qmd_row_relation_summary")
            if newest_emitted_split_bundle_missing_qmd_replay_order
            else newest_emitted_split_bundle_local_relation_claim.get(
                "after_reset_qmd_row_relation_summary"
            )
        )
        or ""
    )
    newest_emitted_split_bundle_after_reset_matching_qmd_rows = _normalize_string_list(
        newest_local_pair_claim_dict.get("after_reset_matching_qmd_rows")
        if newest_emitted_split_bundle_missing_qmd_replay_order
        else newest_emitted_split_bundle_local_relation_claim.get(
            "after_reset_matching_qmd_rows"
        )
    )
    newest_emitted_split_bundle_after_reset_vs_qmd_default_first_divergence = (
        newest_local_pair_claim_dict.get("after_reset_vs_qmd_default_first_divergence")
        if newest_emitted_split_bundle_missing_qmd_replay_order
        else newest_emitted_split_bundle_local_relation_claim.get(
            "after_reset_vs_qmd_default_first_divergence"
        )
    )
    newest_emitted_split_bundle_after_reset_vs_qmd_replay_first_divergence = (
        newest_local_pair_claim_dict.get("after_reset_vs_qmd_replay_first_divergence")
        if newest_emitted_split_bundle_missing_qmd_replay_order
        else newest_emitted_split_bundle_local_relation_claim.get(
            "after_reset_vs_qmd_replay_first_divergence"
        )
    )
    newest_emitted_split_bundle_transition_previous_reopened_local_bucket_labels = (
        _normalize_string_list(
            newest_emitted_split_bundle_transition_dict.get(
                "previous_reopened_local_bucket_labels"
            )
        )
    )
    newest_emitted_split_bundle_transition_current_reopened_local_bucket_labels = (
        _normalize_string_list(
            newest_emitted_split_bundle_transition_dict.get(
                "current_reopened_local_bucket_labels"
            )
        )
    )
    newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_labels = (
        _normalize_string_list(
            newest_emitted_split_bundle_transition_dict.get(
                "previous_local_qmd_internal_bucket_labels"
            )
        )
    )
    newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_labels = (
        _normalize_string_list(
            newest_emitted_split_bundle_transition_dict.get(
                "current_local_qmd_internal_bucket_labels"
            )
        )
    )
    newest_emitted_split_bundle_transition_latest_local_anchor_bucket_role_transition_summary = (
        _normalize_optional_string(
            newest_emitted_split_bundle_transition_dict.get(
                "latest_local_anchor_bucket_role_transition_summary"
            )
        )
        or summarize_bucket_role_transition(
            newest_emitted_split_bundle_transition_previous_reopened_local_bucket_labels,
            newest_emitted_split_bundle_transition_current_reopened_local_bucket_labels,
            unchanged_prefix="local reopened seams unchanged",
            empty_summary="no local reopened seams before or after",
            shared_prefix="local reopened seams still shared",
            removed_prefix="local reopened seams no longer present",
            added_prefix="newly reopened local seams",
        )
    )
    newest_emitted_split_bundle_transition_local_qmd_internal_bucket_role_transition_summary = (
        _normalize_optional_string(
            newest_emitted_split_bundle_transition_dict.get(
                "local_qmd_internal_bucket_role_transition_summary"
            )
        )
        or summarize_bucket_role_transition(
            newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_labels,
            newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_labels,
            unchanged_prefix="qmd-internal-only seams unchanged",
            empty_summary="no qmd-internal-only seams before or after",
            shared_prefix="still qmd-internal-only",
            removed_prefix="no longer qmd-internal-only",
            added_prefix="newly qmd-internal-only seams",
        )
    )

    blocking_bucket_keys = _normalize_string_list(runtime_retarget_gate_dict.get("blocking_bucket_keys"))
    runtime_only_blocking_bucket_keys = _normalize_string_list(
        freeze_vs_runtime_dict.get("runtime_only_blocking_bucket_keys")
        or freeze_gate_dict.get("runtime_only_blocking_bucket_keys")
        or compatibility_target_narrowing_dict.get("runtime_only_blocking_bucket_keys")
    )
    carried_drift_bucket_keys = _normalize_string_list(
        continuity_dict.get("changed_bucket_keys")
        or freeze_gate_dict.get("changed_bucket_keys")
    )
    metadata_only_changed_bucket_keys = _normalize_string_list(
        continuity_dict.get("metadata_only_changed_bucket_keys")
        or freeze_gate_dict.get("metadata_only_changed_bucket_keys")
    )
    runtime_blocking_changed_bucket_keys = _normalize_string_list(
        freeze_vs_runtime_dict.get("runtime_blocking_changed_bucket_keys")
    )
    return {
        "status": str(freeze_vs_runtime_dict.get("status") or "unknown"),
        "continuity_status": str(continuity_dict.get("status") or "unknown"),
        "freeze_gate_status": str(freeze_gate_dict.get("status") or "unknown"),
        "runtime_retarget_gate_status": str(runtime_retarget_gate_dict.get("status") or "unknown"),
        "prior_family_report_reference_status": str(
            prior_family_report_reference_dict.get("status") or "missing"
        ),
        "prior_family_report_reference_summary": str(
            prior_family_report_reference_dict.get("summary") or ""
        ),
        "selected_bundle_count": report.get("selected_bundle_count"),
        "selected_bundle_source": report.get("selected_bundle_source"),
        "carried_drift_bucket_keys": carried_drift_bucket_keys,
        "metadata_only_changed_bucket_keys": metadata_only_changed_bucket_keys,
        "bundle_count_contract_active": bundle_count_contract_review["active"],
        "bundle_count_contract_accepted_by_policy": bundle_count_contract_review[
            "accepted_by_policy"
        ],
        "bundle_count_contract_review_status": bundle_count_contract_review["status"],
        "bundle_count_contract_review_summary": bundle_count_contract_review["summary"],
        "bundle_count_drift_lines": bundle_count_contract_review["bundle_count_drift_lines"],
        "pending_explicit_review_bucket_keys": bundle_count_contract_review[
            "pending_explicit_review_bucket_keys"
        ],
        "pending_explicit_review_bucket_labels": bundle_count_contract_review[
            "pending_explicit_review_bucket_labels"
        ],
        "pending_explicit_review_bundle_count_drift_lines": bundle_count_contract_review[
            "pending_explicit_review_bundle_count_drift_lines"
        ],
        "runtime_blocking_bucket_keys": blocking_bucket_keys,
        "runtime_only_blocking_bucket_keys": runtime_only_blocking_bucket_keys,
        "runtime_blocking_changed_bucket_keys": runtime_blocking_changed_bucket_keys,
        "newest_emitted_split_bundle_status": str(
            newest_emitted_split_bundle_dict.get("status") or "unknown"
        ),
        "newest_emitted_split_bundle_summary": str(
            newest_emitted_split_bundle_dict.get("summary") or ""
        ),
        "newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label": str(
            newest_emitted_split_bundle_dict.get(
                "active_latest_local_red_anchor_bundle_label"
            )
            or ""
        ),
        "newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys": _normalize_string_list(
            newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys
        ),
        "newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_labels": _normalize_string_list(
            newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_labels
        ),
        "newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_review_lines": _normalize_string_list(
            newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_review_lines
        ),
        "newest_emitted_split_bundle_reopened_local_bucket_keys": _normalize_string_list(
            newest_emitted_split_bundle_reopened_local_bucket_keys
        ),
        "newest_emitted_split_bundle_reopened_local_bucket_labels": _normalize_string_list(
            newest_emitted_split_bundle_reopened_local_bucket_labels
        ),
        "newest_emitted_split_bundle_reopened_local_review_lines": _normalize_string_list(
            newest_emitted_split_bundle_reopened_local_review_lines
        ),
        "newest_emitted_split_bundle_local_qmd_internal_bucket_keys": _normalize_string_list(
            newest_emitted_split_bundle_local_qmd_internal_bucket_keys
        ),
        "newest_emitted_split_bundle_local_qmd_internal_bucket_labels": _normalize_string_list(
            newest_emitted_split_bundle_local_qmd_internal_bucket_labels
        ),
        "newest_emitted_split_bundle_local_qmd_internal_review_lines": _normalize_string_list(
            newest_emitted_split_bundle_local_qmd_internal_review_lines
        ),
        "newest_emitted_split_bundle_local_qmd_default_order": newest_emitted_split_bundle_local_qmd_default_order,
        "newest_emitted_split_bundle_local_qmd_replay_order": newest_emitted_split_bundle_local_qmd_replay_order,
        "newest_emitted_split_bundle_local_qmd_after_reset_order": newest_emitted_split_bundle_local_qmd_after_reset_order,
        "newest_emitted_split_bundle_local_smart_query_default_order": newest_emitted_split_bundle_local_smart_query_default_order,
        "newest_emitted_split_bundle_local_smart_query_replay_order": newest_emitted_split_bundle_local_smart_query_replay_order,
        "newest_emitted_split_bundle_local_smart_query_replay_lex_only_order": newest_emitted_split_bundle_local_smart_query_replay_lex_only_order,
        "newest_emitted_split_bundle_local_smart_query_replay_vec_only_order": newest_emitted_split_bundle_local_smart_query_replay_vec_only_order,
        "newest_emitted_split_bundle_local_qmd_order_summary": str(
            newest_emitted_split_bundle_dict.get("local_qmd_order_summary")
            or summarize_named_order_rows(
                ("default", newest_emitted_split_bundle_local_qmd_default_order),
                ("replay", newest_emitted_split_bundle_local_qmd_replay_order),
                ("after-reset", newest_emitted_split_bundle_local_qmd_after_reset_order),
            )
        ),
        "newest_emitted_split_bundle_local_smart_query_order_summary": str(
            newest_emitted_split_bundle_dict.get("local_smart_query_order_summary")
            or summarize_named_order_rows(
                ("default", newest_emitted_split_bundle_local_smart_query_default_order),
                ("replay", newest_emitted_split_bundle_local_smart_query_replay_order),
            )
        ),
        "newest_emitted_split_bundle_default_order_first_divergence": newest_emitted_split_bundle_local_relation_claim.get(
            "default_order_first_divergence"
        ),
        "newest_emitted_split_bundle_replay_order_first_divergence": newest_emitted_split_bundle_local_relation_claim.get(
            "replay_order_first_divergence"
        ),
        "newest_emitted_split_bundle_order_vs_replay_first_divergence": newest_emitted_split_bundle_local_relation_claim.get(
            "order_vs_replay_first_divergence"
        ),
        "newest_emitted_split_bundle_after_reset_order_first_divergence": newest_emitted_split_bundle_local_relation_claim.get(
            "after_reset_order_first_divergence"
        ),
        "newest_emitted_split_bundle_local_default_exact_match": bool(
            newest_emitted_split_bundle_local_relation_claim.get("local_default_exact_match")
        ),
        "newest_emitted_split_bundle_local_default_alignment_status": str(
            newest_emitted_split_bundle_local_relation_claim.get("local_default_alignment_status")
            or "unknown"
        ),
        "newest_emitted_split_bundle_local_default_alignment_summary": str(
            newest_emitted_split_bundle_local_relation_claim.get("local_default_alignment_summary")
            or ""
        ),
        "newest_emitted_split_bundle_local_replay_exact_match": newest_emitted_split_bundle_local_replay_exact_match,
        "newest_emitted_split_bundle_local_replay_alignment_status": newest_emitted_split_bundle_local_replay_alignment_status,
        "newest_emitted_split_bundle_local_replay_alignment_summary": newest_emitted_split_bundle_local_replay_alignment_summary,
        "newest_emitted_split_bundle_local_replay_lex_only_exact_match": bool(
            newest_local_pair_claim_dict.get("local_replay_lex_only_exact_match")
            if not newest_emitted_split_bundle_dict.get("local_replay_lex_only_divergence")
            and newest_emitted_matches_newest_local_pair
            else newest_emitted_split_bundle_dict.get("local_replay_lex_only_exact_match")
        ),
        "newest_emitted_split_bundle_local_replay_vec_only_exact_match": bool(
            newest_local_pair_claim_dict.get("local_replay_vec_only_exact_match")
            if not newest_emitted_split_bundle_dict.get("local_replay_vec_only_divergence")
            and newest_emitted_matches_newest_local_pair
            else newest_emitted_split_bundle_dict.get("local_replay_vec_only_exact_match")
        ),
        "newest_emitted_split_bundle_local_replay_lex_only_divergence": str(
            (
                newest_local_pair_claim_dict.get("local_replay_lex_only_divergence")
                if not newest_emitted_split_bundle_dict.get("local_replay_lex_only_divergence")
                and newest_emitted_matches_newest_local_pair
                else newest_emitted_split_bundle_dict.get("local_replay_lex_only_divergence")
            )
            or ""
        ),
        "newest_emitted_split_bundle_local_replay_vec_only_divergence": str(
            (
                newest_local_pair_claim_dict.get("local_replay_vec_only_divergence")
                if not newest_emitted_split_bundle_dict.get("local_replay_vec_only_divergence")
                and newest_emitted_matches_newest_local_pair
                else newest_emitted_split_bundle_dict.get("local_replay_vec_only_divergence")
            )
            or ""
        ),
        "newest_emitted_split_bundle_local_shape_summary": str(
            newest_emitted_split_bundle_dict.get("local_shape_summary") or ""
        ),
        "newest_emitted_split_bundle_local_qmd_internal_shape_summary": newest_emitted_split_bundle_local_qmd_internal_shape_summary,
        "newest_emitted_split_bundle_qmd_default_replay_relation_status": newest_emitted_split_bundle_qmd_default_replay_relation_status,
        "newest_emitted_split_bundle_qmd_default_replay_relation_summary": newest_emitted_split_bundle_qmd_default_replay_relation_summary,
        "newest_emitted_split_bundle_after_reset_row_relation": str(
            newest_emitted_split_bundle_local_relation_claim.get("after_reset_row_relation")
            or "unknown"
        ),
        "newest_emitted_split_bundle_after_reset_row_relation_summary": newest_emitted_split_bundle_after_reset_row_relation_summary,
        "newest_emitted_split_bundle_after_reset_matching_smart_query_rows": _normalize_string_list(
            newest_emitted_split_bundle_local_relation_claim.get(
                "after_reset_matching_smart_query_rows"
            )
        ),
        "newest_emitted_split_bundle_after_reset_vs_smart_query_default_first_divergence": newest_emitted_split_bundle_local_relation_claim.get(
            "after_reset_vs_smart_query_default_first_divergence"
        ),
        "newest_emitted_split_bundle_after_reset_vs_smart_query_replay_first_divergence": newest_emitted_split_bundle_local_relation_claim.get(
            "after_reset_vs_smart_query_replay_first_divergence"
        ),
        "newest_emitted_split_bundle_after_reset_qmd_row_relation": newest_emitted_split_bundle_after_reset_qmd_row_relation,
        "newest_emitted_split_bundle_after_reset_qmd_row_relation_summary": newest_emitted_split_bundle_after_reset_qmd_row_relation_summary,
        "newest_emitted_split_bundle_after_reset_matching_qmd_rows": newest_emitted_split_bundle_after_reset_matching_qmd_rows,
        "newest_emitted_split_bundle_after_reset_vs_qmd_default_first_divergence": newest_emitted_split_bundle_after_reset_vs_qmd_default_first_divergence,
        "newest_emitted_split_bundle_after_reset_vs_qmd_replay_first_divergence": newest_emitted_split_bundle_after_reset_vs_qmd_replay_first_divergence,
        "newest_emitted_split_bundle_query_document_source": newest_emitted_split_bundle_query_document_source,
        "newest_emitted_split_bundle_query_document_signature": newest_emitted_split_bundle_query_document_signature,
        "newest_emitted_split_bundle_expansion_signature": newest_emitted_split_bundle_expansion_signature,
        "newest_emitted_split_bundle_query_shape_summary": newest_emitted_split_bundle_query_shape_summary,
        "newest_emitted_split_bundle_authority_note": str(
            newest_emitted_split_bundle_dict.get("authority_note") or ""
        ),
        "newest_emitted_split_bundle_transition_status": str(
            newest_emitted_split_bundle_transition_dict.get("status") or "unknown"
        ),
        "newest_emitted_split_bundle_transition_summary": str(
            newest_emitted_split_bundle_transition_dict.get("summary") or ""
        ),
        "newest_emitted_split_bundle_transition_previous_bundle_label": str(
            newest_emitted_split_bundle_transition_dict.get("previous_bundle_label") or ""
        ),
        "newest_emitted_split_bundle_transition_current_bundle_label": str(
            newest_emitted_split_bundle_transition_dict.get("current_bundle_label") or ""
        ),
        "newest_emitted_split_bundle_transition_previous_relation_status": str(
            newest_emitted_split_bundle_transition_dict.get("previous_relation_status")
            or "unknown"
        ),
        "newest_emitted_split_bundle_transition_current_relation_status": str(
            newest_emitted_split_bundle_transition_dict.get("current_relation_status")
            or "unknown"
        ),
        "newest_emitted_split_bundle_transition_previous_relation_summary": str(
            newest_emitted_split_bundle_transition_dict.get("previous_relation_summary")
            or ""
        ),
        "newest_emitted_split_bundle_transition_current_relation_summary": str(
            newest_emitted_split_bundle_transition_dict.get("current_relation_summary")
            or ""
        ),
        "newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_bundle_label": str(
            newest_emitted_split_bundle_transition_dict.get(
                "previous_active_latest_local_red_anchor_bundle_label"
            )
            or ""
        ),
        "newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_bundle_label": str(
            newest_emitted_split_bundle_transition_dict.get(
                "current_active_latest_local_red_anchor_bundle_label"
            )
            or ""
        ),
        "newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_status": str(
            newest_emitted_split_bundle_transition_dict.get(
                "active_latest_local_red_anchor_transition_status"
            )
            or "unknown"
        ),
        "newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_summary": str(
            newest_emitted_split_bundle_transition_dict.get(
                "active_latest_local_red_anchor_transition_summary"
            )
            or ""
        ),
        "newest_emitted_split_bundle_transition_previous_reopened_local_bucket_keys": _normalize_string_list(
            newest_emitted_split_bundle_transition_dict.get(
                "previous_reopened_local_bucket_keys"
            )
        ),
        "newest_emitted_split_bundle_transition_previous_reopened_local_bucket_labels": _normalize_string_list(
            newest_emitted_split_bundle_transition_previous_reopened_local_bucket_labels
        ),
        "newest_emitted_split_bundle_transition_previous_reopened_local_review_lines": _normalize_string_list(
            newest_emitted_split_bundle_transition_dict.get(
                "previous_reopened_local_review_lines"
            )
        ),
        "newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_keys": _normalize_string_list(
            newest_emitted_split_bundle_transition_dict.get(
                "previous_local_qmd_internal_bucket_keys"
            )
        ),
        "newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_labels": _normalize_string_list(
            newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_labels
        ),
        "newest_emitted_split_bundle_transition_previous_local_qmd_internal_review_lines": _normalize_string_list(
            newest_emitted_split_bundle_transition_dict.get(
                "previous_local_qmd_internal_review_lines"
            )
        ),
        "newest_emitted_split_bundle_transition_current_reopened_local_bucket_keys": _normalize_string_list(
            newest_emitted_split_bundle_transition_dict.get(
                "current_reopened_local_bucket_keys"
            )
        ),
        "newest_emitted_split_bundle_transition_current_reopened_local_bucket_labels": _normalize_string_list(
            newest_emitted_split_bundle_transition_current_reopened_local_bucket_labels
        ),
        "newest_emitted_split_bundle_transition_current_reopened_local_review_lines": _normalize_string_list(
            newest_emitted_split_bundle_transition_dict.get(
                "current_reopened_local_review_lines"
            )
        ),
        "newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_keys": _normalize_string_list(
            newest_emitted_split_bundle_transition_dict.get(
                "current_local_qmd_internal_bucket_keys"
            )
        ),
        "newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_labels": _normalize_string_list(
            newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_labels
        ),
        "newest_emitted_split_bundle_transition_current_local_qmd_internal_review_lines": _normalize_string_list(
            newest_emitted_split_bundle_transition_dict.get(
                "current_local_qmd_internal_review_lines"
            )
        ),
        "newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_bucket_keys": _normalize_string_list(
            newest_emitted_split_bundle_transition_dict.get(
                "previous_active_latest_local_red_anchor_reopened_local_bucket_keys"
            )
        ),
        "newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_bucket_labels": _normalize_string_list(
            newest_emitted_split_bundle_transition_dict.get(
                "previous_active_latest_local_red_anchor_reopened_local_bucket_labels"
            )
        ),
        "newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_review_lines": _normalize_string_list(
            newest_emitted_split_bundle_transition_dict.get(
                "previous_active_latest_local_red_anchor_reopened_local_review_lines"
            )
        ),
        "newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_bucket_keys": _normalize_string_list(
            newest_emitted_split_bundle_transition_dict.get(
                "current_active_latest_local_red_anchor_reopened_local_bucket_keys"
            )
        ),
        "newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_bucket_labels": _normalize_string_list(
            newest_emitted_split_bundle_transition_dict.get(
                "current_active_latest_local_red_anchor_reopened_local_bucket_labels"
            )
        ),
        "newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_review_lines": _normalize_string_list(
            newest_emitted_split_bundle_transition_dict.get(
                "current_active_latest_local_red_anchor_reopened_local_review_lines"
            )
        ),
        "newest_emitted_split_bundle_transition_latest_local_anchor_bucket_role_transition_summary": str(
            newest_emitted_split_bundle_transition_latest_local_anchor_bucket_role_transition_summary
        ),
        "newest_emitted_split_bundle_transition_local_qmd_internal_bucket_role_transition_summary": str(
            newest_emitted_split_bundle_transition_local_qmd_internal_bucket_role_transition_summary
        ),
        "summary": str(
            freeze_vs_runtime_dict.get("summary")
            or freeze_gate_dict.get("summary")
            or continuity_dict.get("summary")
            or ""
        ),
        "next_action": str(
            freeze_vs_runtime_dict.get("next_action")
            or freeze_gate_dict.get("next_action")
            or continuity_dict.get("next_action")
            or ""
        ),
    }


def derive_current_code_honesty_delta(
    authoritative_family_claim: dict[str, object],
    current_code_reread_claim: dict[str, object],
) -> dict[str, object]:
    authoritative_runtime_only = _normalize_string_list(
        authoritative_family_claim.get("runtime_only_blocking_bucket_keys")
    )
    current_code_runtime_only = _normalize_string_list(
        current_code_reread_claim.get("runtime_only_blocking_bucket_keys")
    )
    authoritative_carried_drift = _normalize_string_list(
        authoritative_family_claim.get("carried_drift_bucket_keys")
    )

    authoritative_runtime_only_set = set(authoritative_runtime_only)
    current_code_runtime_only_set = set(current_code_runtime_only)

    shared_runtime_only_blocking_bucket_keys = [
        bucket_key for bucket_key in authoritative_runtime_only if bucket_key in current_code_runtime_only_set
    ]
    current_code_only_runtime_only_blocking_bucket_keys = [
        bucket_key for bucket_key in current_code_runtime_only if bucket_key not in authoritative_runtime_only_set
    ]
    authoritative_only_runtime_only_blocking_bucket_keys = [
        bucket_key for bucket_key in authoritative_runtime_only if bucket_key not in current_code_runtime_only_set
    ]
    authoritative_carried_but_current_code_runtime_only_bucket_keys = [
        bucket_key for bucket_key in authoritative_carried_drift if bucket_key in current_code_runtime_only_set
    ]

    if (
        current_code_only_runtime_only_blocking_bucket_keys
        and not authoritative_only_runtime_only_blocking_bucket_keys
    ):
        status = "current_code_reread_broader_runtime_only_blockers"
    elif (
        authoritative_only_runtime_only_blocking_bucket_keys
        and not current_code_only_runtime_only_blocking_bucket_keys
    ):
        status = "current_code_reread_narrower_runtime_only_blockers"
    elif (
        current_code_only_runtime_only_blocking_bucket_keys
        and authoritative_only_runtime_only_blocking_bucket_keys
    ):
        status = "current_code_reread_different_runtime_only_blockers"
    elif authoritative_carried_but_current_code_runtime_only_bucket_keys:
        status = (
            "current_code_reread_matches_authoritative_runtime_only_blockers_with_"
            "authoritative_carried_overlap"
        )
    else:
        status = "current_code_reread_matches_authoritative_runtime_only_blockers"

    return {
        "status": status,
        "authoritative_runtime_only_blocking_bucket_keys": authoritative_runtime_only,
        "current_code_runtime_only_blocking_bucket_keys": current_code_runtime_only,
        "shared_runtime_only_blocking_bucket_keys": shared_runtime_only_blocking_bucket_keys,
        "current_code_only_runtime_only_blocking_bucket_keys": current_code_only_runtime_only_blocking_bucket_keys,
        "authoritative_only_runtime_only_blocking_bucket_keys": authoritative_only_runtime_only_blocking_bucket_keys,
        "authoritative_carried_but_current_code_runtime_only_bucket_keys": authoritative_carried_but_current_code_runtime_only_bucket_keys,
    }


def build_evidence_claims(
    pair_report: dict[str, object],
    family_report: dict[str, object],
    current_code_reread_report: dict[str, object],
    *,
    frozen_pair_report: dict[str, object] | None = None,
) -> dict[str, object]:
    newest_local_pair_claim = derive_newest_local_pair_claim(pair_report)
    authoritative_family_claim = derive_family_claim(
        family_report,
        newest_local_pair_claim=newest_local_pair_claim,
        newest_local_pair_report=pair_report,
    )
    current_code_reread_claim = derive_family_claim(
        current_code_reread_report,
        newest_local_pair_claim=newest_local_pair_claim,
        newest_local_pair_report=pair_report,
    )
    evidence_claims = {
        "newest_local_pair": newest_local_pair_claim,
        "authoritative_family": authoritative_family_claim,
        "matching_current_code_reread": current_code_reread_claim,
        "current_code_honesty_delta": derive_current_code_honesty_delta(
            authoritative_family_claim,
            current_code_reread_claim,
        ),
    }
    if isinstance(frozen_pair_report, dict):
        evidence_claims["active_vs_frozen_replay_sensitivity"] = (
            derive_active_vs_frozen_replay_sensitivity_claim(
                pair_report,
                frozen_pair_report,
            )
        )
    return evidence_claims


def derive_pair_replay_sensitivity_subject(pair_report: dict[str, object]) -> dict[str, object]:
    split = pair_report.get("split")
    split_dict = split if isinstance(split, dict) else {}
    split_bundle_dir = _normalize_optional_string(pair_report.get("split_bundle_dir"))
    bundle_label = _normalize_optional_string(pair_report.get("live_guard_bundle_label"))
    if bundle_label is None and split_bundle_dir:
        bundle_label = pathlib.Path(split_bundle_dir).name or None

    subject = {
        "bundle_label": bundle_label,
        "split_bundle_dir": split_bundle_dir,
        "query_document_source": _normalize_optional_string(split_dict.get("query_document_source")),
        "query_document_signature": _normalize_string_list(split_dict.get("query_document_signature")),
        "revealed_typed_query_signature": _normalize_string_list(
            split_dict.get("revealed_typed_query_signature")
        ),
        "replay_divergence": _normalize_optional_string(
            pair_report.get("replay_vs_smart_query_replay_first_divergence")
            or split_dict.get("replay_vs_smart_query_replay_first_divergence")
        ),
        "replay_lex_only_divergence": _normalize_optional_string(
            pair_report.get("replay_vs_smart_query_replay_lex_only_first_divergence")
            or split_dict.get("replay_vs_smart_query_replay_lex_only_first_divergence")
        ),
        "replay_vec_only_divergence": _normalize_optional_string(
            pair_report.get("replay_vs_smart_query_replay_vec_only_first_divergence")
            or split_dict.get("replay_vs_smart_query_replay_vec_only_first_divergence")
        ),
        "replay_head_witness_status": _normalize_optional_string(
            pair_report.get("replay_head_witness_status")
        ),
        "replay_head_witness_summary": _normalize_optional_string(
            pair_report.get("replay_head_witness_summary")
        ),
    }
    for prefix, top_level_field_name, split_field_name in REPLAY_SENSITIVITY_ORDER_FIELD_SPECS:
        order = _normalize_string_list(pair_report.get(top_level_field_name))
        if not order:
            order = _normalize_string_list(split_dict.get(split_field_name))
        subject[f"{prefix}_top_three"] = order[:3]
    return subject


def derive_active_vs_frozen_replay_sensitivity_claim(
    active_pair_report: dict[str, object],
    frozen_pair_report: dict[str, object],
) -> dict[str, object]:
    active = derive_pair_replay_sensitivity_subject(active_pair_report)
    frozen = derive_pair_replay_sensitivity_subject(frozen_pair_report)

    relations: dict[str, str] = {}
    for prefix, _top_level_field_name, _split_field_name in REPLAY_SENSITIVITY_ORDER_FIELD_SPECS:
        active_top_three = _normalize_string_list(active.get(f"{prefix}_top_three"))
        frozen_top_three = _normalize_string_list(frozen.get(f"{prefix}_top_three"))
        relations[f"{prefix}_relation"] = "same" if active_top_three == frozen_top_three else "changed"

    status = "mixed_replay_sensitivity_shift"
    if (
        relations["qmd_replay_relation"] == "changed"
        and relations["smart_query_replay_relation"] == "same"
        and relations["smart_query_replay_lex_only_relation"] == "same"
        and relations["smart_query_replay_vec_only_relation"] == "same"
    ):
        status = "qmd_changes_top_three_while_smart_query_branches_stay_fixed"
    elif all(relation == "same" for relation in relations.values()):
        status = "active_and_frozen_top_three_orders_match_across_all_replay_branches"

    return {
        "active": active,
        "frozen": frozen,
        **relations,
        "status": status,
        "summary": (
            f"qmd replay top-three {relations['qmd_replay_relation']} "
            f"active {','.join(_normalize_string_list(active.get('qmd_replay_top_three')))} -> "
            f"frozen {','.join(_normalize_string_list(frozen.get('qmd_replay_top_three')))}; "
            f"smart-query replay/full={relations['smart_query_replay_relation']}, "
            f"lex={relations['smart_query_replay_lex_only_relation']}, "
            f"vec={relations['smart_query_replay_vec_only_relation']}"
        ),
    }


def _format_bucket_keys(bucket_keys: object) -> str:
    values = _normalize_string_list(bucket_keys)
    return ", ".join(values) if values else "none"


def derive_bundle_count_contract_review(decision: dict[str, object]) -> dict[str, object]:
    active = bool(decision.get("active"))
    accepted_by_policy = bool(decision.get("accepted_by_policy"))
    bucket_keys = _normalize_string_list(decision.get("bucket_keys"))
    bundle_count_drift_lines = _normalize_string_list(decision.get("bundle_count_drift_lines"))
    pending_explicit_review_bucket_keys = _normalize_string_list(
        decision.get("pending_explicit_review_bucket_keys")
    )
    pending_explicit_review_bucket_labels = _normalize_string_list(
        decision.get("pending_explicit_review_bucket_labels")
    )
    pending_explicit_review_bundle_count_drift_lines = _normalize_string_list(
        decision.get("pending_explicit_review_bundle_count_drift_lines")
    )

    if not active:
        status = "not_active"
        summary = "not_active"
    elif accepted_by_policy:
        status = "accepted_by_policy"
        summary = f"accepted_by_policy={_format_bucket_keys(bucket_keys)}"
    elif pending_explicit_review_bucket_keys:
        status = "pending_explicit_review"
        summary = (
            "pending_explicit_review="
            f"{_format_bucket_keys(pending_explicit_review_bucket_keys)}"
        )
    else:
        status = "review_required"
        summary = f"review_required={_format_bucket_keys(bucket_keys)}"

    return {
        "active": active,
        "accepted_by_policy": accepted_by_policy,
        "status": status,
        "summary": summary,
        "bundle_count_drift_lines": bundle_count_drift_lines,
        "pending_explicit_review_bucket_keys": pending_explicit_review_bucket_keys,
        "pending_explicit_review_bucket_labels": pending_explicit_review_bucket_labels,
        "pending_explicit_review_bundle_count_drift_lines": pending_explicit_review_bundle_count_drift_lines,
    }


def summarize_newest_local_pair_claim(claim: dict[str, object]) -> str:
    bundle_label = str(claim.get("bundle_label") or "unknown-bundle")
    query_shape_summary = claim.get("query_shape_summary") or summarize_newest_local_query_shape(
        claim.get("query_document_source"),
        claim.get("query_document_signature"),
        claim.get("expansion_signature"),
    )
    return (
        f"bundle {bundle_label}: status={claim.get('status') or 'unknown'}; "
        f"open={_format_bucket_keys(claim.get('local_open_bucket_keys'))}; "
        f"closed={_format_bucket_keys(claim.get('local_closed_bucket_keys'))}; "
        f"default_alignment={claim.get('local_default_alignment_status') or 'unknown'}; "
        f"replay_alignment={claim.get('local_replay_alignment_status') or 'unknown'}; "
        f"qmd_default_replay={claim.get('qmd_default_replay_relation_status') or 'unknown'}; "
        f"qmd_internal={_format_bucket_keys(claim.get('local_qmd_internal_bucket_keys'))}; "
        f"query_source={claim.get('query_document_source') or 'unknown'}; "
        f"query_shape=[{query_shape_summary}]; "
        f"after_reset_smart_query={claim.get('after_reset_row_relation') or 'unknown'}; "
        f"after_reset_qmd={claim.get('after_reset_qmd_row_relation') or 'unknown'}"
    )


def summarize_family_claim(claim: dict[str, object]) -> str:
    summary = (
        f"selected_bundle_count={claim.get('selected_bundle_count')}; "
        f"continuity={claim.get('continuity_status') or 'unknown'}; "
        f"freeze_gate={claim.get('freeze_gate_status') or 'unknown'}; "
        f"freeze_vs_runtime={claim.get('status') or 'unknown'}; "
        f"carried={_format_bucket_keys(claim.get('carried_drift_bucket_keys'))}; "
        f"runtime_only={_format_bucket_keys(claim.get('runtime_only_blocking_bucket_keys'))}"
    )
    bundle_count_contract_review_summary = str(
        claim.get("bundle_count_contract_review_summary") or ""
    ).strip()
    if bundle_count_contract_review_summary and bundle_count_contract_review_summary != "not_active":
        summary += f"; bundle_count_contract={bundle_count_contract_review_summary}"
    return summary


def derive_active_latest_local_red_anchor_relation(
    newest_local_pair_claim: dict[str, object],
    family_claim: dict[str, object],
) -> dict[str, str]:
    active_bundle_label = str(
        family_claim.get("newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label")
        or "unknown-bundle"
    )
    newest_bundle_label = str(newest_local_pair_claim.get("bundle_label") or "unknown-bundle")
    if active_bundle_label == "unknown-bundle":
        return {
            "status": "unknown",
            "summary": "active latest local red anchor bundle not captured",
        }
    if active_bundle_label == newest_bundle_label:
        return {
            "status": "newest_local_bundle",
            "summary": (
                f"active latest local red anchor is still the newest local bundle {active_bundle_label}"
            ),
        }
    return {
        "status": "older_than_newest_local_bundle",
        "summary": (
            f"active latest local red anchor remains on older bundle {active_bundle_label} while newest local bundle is {newest_bundle_label}"
        ),
    }


def summarize_active_latest_local_red_anchor(
    newest_local_pair_claim: dict[str, object],
    family_claim: dict[str, object],
) -> str:
    relation_claim = derive_active_latest_local_red_anchor_relation(
        newest_local_pair_claim,
        family_claim,
    )
    active_bundle_label = str(
        family_claim.get("newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label")
        or "unknown-bundle"
    )
    summary = (
        f"bundle {active_bundle_label}: relation={relation_claim['status']}; reopened_local="
        f"{_format_bucket_keys(family_claim.get('newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys'))}"
    )
    transition_summary = str(
        family_claim.get(
            "newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_summary"
        )
        or ""
    ).strip()
    if transition_summary:
        summary += f"; transition={transition_summary}"
    return summary


def derive_newest_emitted_split_bundle_vs_active_red_anchor_claim(
    family_claim: dict[str, object],
) -> dict[str, str]:
    relation_status = str(
        family_claim.get("newest_emitted_split_bundle_transition_current_relation_status")
        or family_claim.get("newest_emitted_split_bundle_status")
        or "unknown"
    ).strip() or "unknown"
    bundle_label = str(
        family_claim.get("newest_emitted_split_bundle_transition_current_bundle_label")
        or family_claim.get("newest_emitted_split_bundle_bundle_label")
        or family_claim.get("newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label")
        or "unknown-bundle"
    ).strip() or "unknown-bundle"
    active_red_anchor_bundle_label = str(
        family_claim.get("newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label")
        or ""
    ).strip()
    return {
        "status": relation_status,
        "bundle_label": bundle_label,
        "active_latest_local_red_anchor_bundle_label": active_red_anchor_bundle_label,
    }


def summarize_newest_emitted_split_bundle_vs_active_red_anchor(
    family_claim: dict[str, object],
) -> str:
    relation_claim = derive_newest_emitted_split_bundle_vs_active_red_anchor_claim(
        family_claim,
    )
    local_relation_claim = derive_local_row_alignment_claim(
        family_claim.get("newest_emitted_split_bundle_local_qmd_default_order"),
        family_claim.get("newest_emitted_split_bundle_local_qmd_replay_order"),
        family_claim.get("newest_emitted_split_bundle_local_qmd_after_reset_order"),
        family_claim.get("newest_emitted_split_bundle_local_smart_query_default_order"),
        family_claim.get("newest_emitted_split_bundle_local_smart_query_replay_order"),
    )
    relation_status = relation_claim["status"]
    bundle_label = relation_claim["bundle_label"]
    summary = (
        f"bundle {bundle_label}: relation={relation_status}; reopened_local="
        f"{_format_bucket_keys(family_claim.get('newest_emitted_split_bundle_reopened_local_bucket_keys'))}; "
        "qmd_internal="
        f"{_format_bucket_keys(family_claim.get('newest_emitted_split_bundle_local_qmd_internal_bucket_keys'))}"
    )
    summary += (
        "; qmd_default_replay="
        f"{family_claim.get('newest_emitted_split_bundle_qmd_default_replay_relation_status') or local_relation_claim.get('qmd_default_replay_relation_status') or 'unknown'}; "
        "default_alignment="
        f"{family_claim.get('newest_emitted_split_bundle_local_default_alignment_status') or local_relation_claim.get('local_default_alignment_status') or 'unknown'}; "
        "replay_alignment="
        f"{family_claim.get('newest_emitted_split_bundle_local_replay_alignment_status') or local_relation_claim.get('local_replay_alignment_status') or 'unknown'}; "
        "after_reset_smart_query="
        f"{family_claim.get('newest_emitted_split_bundle_after_reset_row_relation') or local_relation_claim.get('after_reset_row_relation') or 'unknown'}; "
        "after_reset_qmd="
        f"{family_claim.get('newest_emitted_split_bundle_after_reset_qmd_row_relation') or local_relation_claim.get('after_reset_qmd_row_relation') or 'unknown'}"
    )
    query_shape_summary = family_claim.get(
        "newest_emitted_split_bundle_query_shape_summary"
    ) or summarize_newest_local_query_shape(
        family_claim.get("newest_emitted_split_bundle_query_document_source"),
        family_claim.get("newest_emitted_split_bundle_query_document_signature"),
        family_claim.get("newest_emitted_split_bundle_expansion_signature"),
    )
    summary += (
        f"; query_source={family_claim.get('newest_emitted_split_bundle_query_document_source') or 'unknown'}; "
        f"query_shape=[{query_shape_summary}]"
    )
    active_red_anchor_bundle_label = relation_claim[
        "active_latest_local_red_anchor_bundle_label"
    ]
    if active_red_anchor_bundle_label and active_red_anchor_bundle_label != bundle_label:
        summary += f"; active_red_anchor={active_red_anchor_bundle_label}"
    return summary


def summarize_latest_local_anchor_freeze_vs_runtime_relation(
    newest_local_pair_claim: dict[str, object],
    authoritative_family_claim: dict[str, object],
) -> str:
    query_shape_summary = newest_local_pair_claim.get("query_shape_summary") or summarize_newest_local_query_shape(
        newest_local_pair_claim.get("query_document_source"),
        newest_local_pair_claim.get("query_document_signature"),
        newest_local_pair_claim.get("expansion_signature"),
    )
    summary = (
        f"latest_local_open={_format_bucket_keys(newest_local_pair_claim.get('local_open_bucket_keys'))}; "
        "latest_local_default_alignment="
        f"{newest_local_pair_claim.get('local_default_alignment_status') or 'unknown'}; "
        "latest_local_replay_alignment="
        f"{newest_local_pair_claim.get('local_replay_alignment_status') or 'unknown'}; "
        "latest_local_qmd_default_replay="
        f"{newest_local_pair_claim.get('qmd_default_replay_relation_status') or 'unknown'}; "
        "latest_local_qmd_internal="
        f"{_format_bucket_keys(newest_local_pair_claim.get('local_qmd_internal_bucket_keys'))}; "
        "latest_local_after_reset_smart_query="
        f"{newest_local_pair_claim.get('after_reset_row_relation') or 'unknown'}; "
        "latest_local_after_reset_qmd="
        f"{newest_local_pair_claim.get('after_reset_qmd_row_relation') or 'unknown'}; "
        f"latest_local_query_shape=[{query_shape_summary}]; "
        f"family_runtime_only={_format_bucket_keys(authoritative_family_claim.get('runtime_only_blocking_bucket_keys'))}; "
        f"family_status={authoritative_family_claim.get('status') or 'unknown'}"
    )
    if authoritative_family_claim.get(
        "newest_emitted_split_bundle_transition_current_relation_status"
    ):
        summary += (
            "; newest_emitted_vs_active_red_anchor="
            + summarize_newest_emitted_split_bundle_vs_active_red_anchor(
                authoritative_family_claim,
            )
        )
    if authoritative_family_claim.get(
        "newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label"
    ):
        summary += (
            "; active_latest_local_red_anchor="
            + summarize_active_latest_local_red_anchor(
                newest_local_pair_claim,
                authoritative_family_claim,
            )
        )
    return summary


def summarize_current_code_honesty_delta(claim: dict[str, object]) -> str:
    return (
        f"status={claim.get('status') or 'unknown'}; "
        f"shared={_format_bucket_keys(claim.get('shared_runtime_only_blocking_bucket_keys'))}; "
        f"current_code_only={_format_bucket_keys(claim.get('current_code_only_runtime_only_blocking_bucket_keys'))}; "
        f"authoritative_only={_format_bucket_keys(claim.get('authoritative_only_runtime_only_blocking_bucket_keys'))}; "
        "authoritative_carried_but_current_code_runtime_only="
        f"{_format_bucket_keys(claim.get('authoritative_carried_but_current_code_runtime_only_bucket_keys'))}"
    )


def build_convenience_summary_fields(summary: dict[str, object]) -> dict[str, object]:
    evidence_claims = summary.get("evidence_claims")
    evidence_claims_dict = evidence_claims if isinstance(evidence_claims, dict) else {}
    newest_local_pair = evidence_claims_dict.get("newest_local_pair")
    newest_local_pair_dict = newest_local_pair if isinstance(newest_local_pair, dict) else {}
    authoritative_family = evidence_claims_dict.get("authoritative_family")
    authoritative_family_dict = authoritative_family if isinstance(authoritative_family, dict) else {}
    matching_current_code_reread = evidence_claims_dict.get("matching_current_code_reread")
    matching_current_code_reread_dict = (
        matching_current_code_reread if isinstance(matching_current_code_reread, dict) else {}
    )
    current_code_honesty_delta = evidence_claims_dict.get("current_code_honesty_delta")
    current_code_honesty_delta_dict = (
        current_code_honesty_delta if isinstance(current_code_honesty_delta, dict) else {}
    )
    active_vs_frozen_replay_sensitivity = evidence_claims_dict.get(
        "active_vs_frozen_replay_sensitivity"
    )
    active_vs_frozen_replay_sensitivity_dict = (
        active_vs_frozen_replay_sensitivity
        if isinstance(active_vs_frozen_replay_sensitivity, dict)
        else {}
    )
    active_replay_sensitivity_subject = active_vs_frozen_replay_sensitivity_dict.get("active")
    active_replay_sensitivity_subject_dict = (
        active_replay_sensitivity_subject
        if isinstance(active_replay_sensitivity_subject, dict)
        else {}
    )
    frozen_replay_sensitivity_subject = active_vs_frozen_replay_sensitivity_dict.get("frozen")
    frozen_replay_sensitivity_subject_dict = (
        frozen_replay_sensitivity_subject
        if isinstance(frozen_replay_sensitivity_subject, dict)
        else {}
    )
    authoritative_active_latest_local_red_anchor_relation = (
        derive_active_latest_local_red_anchor_relation(
            newest_local_pair_dict,
            authoritative_family_dict,
        )
    )
    matching_current_code_active_latest_local_red_anchor_relation = (
        derive_active_latest_local_red_anchor_relation(
            newest_local_pair_dict,
            matching_current_code_reread_dict,
        )
    )
    authoritative_newest_emitted_vs_active_red_anchor_claim = (
        derive_newest_emitted_split_bundle_vs_active_red_anchor_claim(
            authoritative_family_dict,
        )
    )
    matching_current_code_newest_emitted_vs_active_red_anchor_claim = (
        derive_newest_emitted_split_bundle_vs_active_red_anchor_claim(
            matching_current_code_reread_dict,
        )
    )

    return {
        "selected_bundle_label": summary.get("bundle_label"),
        "selected_bundle_dir": summary.get("bundle_path"),
        "pair_report_json": summary.get("pair_json"),
        "family_report_json": summary.get("family_json"),
        "current_code_reread_report_json": summary.get("current_code_reread_json"),
        "frozen_pair_report_json": summary.get("frozen_pair_report_json"),
        "frozen_pair_report_json_source": summary.get("frozen_pair_report_json_source"),
        "active_vs_frozen_replay_sensitivity_json": summary.get(
            "active_vs_frozen_replay_sensitivity_json"
        ),
        "active_vs_frozen_replay_sensitivity_status": active_vs_frozen_replay_sensitivity_dict.get(
            "status"
        ),
        "active_vs_frozen_replay_sensitivity_summary": active_vs_frozen_replay_sensitivity_dict.get(
            "summary"
        ),
        "active_vs_frozen_replay_sensitivity_qmd_replay_relation": active_vs_frozen_replay_sensitivity_dict.get(
            "qmd_replay_relation"
        ),
        "active_vs_frozen_replay_sensitivity_smart_query_replay_relation": active_vs_frozen_replay_sensitivity_dict.get(
            "smart_query_replay_relation"
        ),
        "active_vs_frozen_replay_sensitivity_smart_query_replay_lex_only_relation": active_vs_frozen_replay_sensitivity_dict.get(
            "smart_query_replay_lex_only_relation"
        ),
        "active_vs_frozen_replay_sensitivity_smart_query_replay_vec_only_relation": active_vs_frozen_replay_sensitivity_dict.get(
            "smart_query_replay_vec_only_relation"
        ),
        "active_vs_frozen_replay_sensitivity_active_bundle_label": active_replay_sensitivity_subject_dict.get(
            "bundle_label"
        ),
        "active_vs_frozen_replay_sensitivity_frozen_bundle_label": frozen_replay_sensitivity_subject_dict.get(
            "bundle_label"
        ),
        "active_vs_frozen_replay_sensitivity_active_qmd_replay_top_three": active_replay_sensitivity_subject_dict.get(
            "qmd_replay_top_three"
        ),
        "active_vs_frozen_replay_sensitivity_frozen_qmd_replay_top_three": frozen_replay_sensitivity_subject_dict.get(
            "qmd_replay_top_three"
        ),
        "active_vs_frozen_replay_sensitivity_active_smart_query_replay_top_three": active_replay_sensitivity_subject_dict.get(
            "smart_query_replay_top_three"
        ),
        "active_vs_frozen_replay_sensitivity_frozen_smart_query_replay_top_three": frozen_replay_sensitivity_subject_dict.get(
            "smart_query_replay_top_three"
        ),
        "newest_local_pair_status": newest_local_pair_dict.get("status"),
        "newest_local_pair_summary": summarize_newest_local_pair_claim(newest_local_pair_dict),
        "newest_local_pair_open_bucket_keys": newest_local_pair_dict.get("local_open_bucket_keys"),
        "newest_local_pair_closed_bucket_keys": newest_local_pair_dict.get("local_closed_bucket_keys"),
        "newest_local_pair_local_open_review_lines": newest_local_pair_dict.get(
            "local_open_review_lines"
        ),
        "newest_local_pair_local_default_exact_match": newest_local_pair_dict.get(
            "local_default_exact_match"
        ),
        "newest_local_pair_local_default_alignment_status": newest_local_pair_dict.get(
            "local_default_alignment_status"
        ),
        "newest_local_pair_local_default_alignment_summary": newest_local_pair_dict.get(
            "local_default_alignment_summary"
        ),
        "newest_local_pair_local_replay_exact_match": newest_local_pair_dict.get(
            "local_replay_exact_match"
        ),
        "newest_local_pair_local_replay_alignment_status": newest_local_pair_dict.get(
            "local_replay_alignment_status"
        ),
        "newest_local_pair_local_replay_alignment_summary": newest_local_pair_dict.get(
            "local_replay_alignment_summary"
        ),
        "newest_local_pair_local_replay_lex_only_exact_match": newest_local_pair_dict.get(
            "local_replay_lex_only_exact_match"
        ),
        "newest_local_pair_local_replay_lex_only_divergence": newest_local_pair_dict.get(
            "local_replay_lex_only_divergence"
        ),
        "newest_local_pair_local_replay_vec_only_exact_match": newest_local_pair_dict.get(
            "local_replay_vec_only_exact_match"
        ),
        "newest_local_pair_local_replay_vec_only_divergence": newest_local_pair_dict.get(
            "local_replay_vec_only_divergence"
        ),
        "newest_local_pair_local_qmd_internal_bucket_keys": newest_local_pair_dict.get(
            "local_qmd_internal_bucket_keys"
        ),
        "newest_local_pair_local_qmd_internal_bucket_labels": newest_local_pair_dict.get(
            "local_qmd_internal_bucket_labels"
        ),
        "newest_local_pair_local_qmd_internal_review_lines": newest_local_pair_dict.get(
            "local_qmd_internal_review_lines"
        ),
        "newest_local_pair_local_qmd_internal_shape_summary": newest_local_pair_dict.get(
            "local_qmd_internal_shape_summary"
        ),
        "newest_local_pair_local_qmd_default_order": newest_local_pair_dict.get(
            "local_qmd_default_order"
        ),
        "newest_local_pair_local_qmd_replay_order": newest_local_pair_dict.get(
            "local_qmd_replay_order"
        ),
        "newest_local_pair_local_qmd_after_reset_order": newest_local_pair_dict.get(
            "local_qmd_after_reset_order"
        ),
        "newest_local_pair_local_smart_query_default_order": newest_local_pair_dict.get(
            "local_smart_query_default_order"
        ),
        "newest_local_pair_local_smart_query_replay_order": newest_local_pair_dict.get(
            "local_smart_query_replay_order"
        ),
        "newest_local_pair_local_smart_query_replay_lex_only_order": newest_local_pair_dict.get(
            "local_smart_query_replay_lex_only_order"
        ),
        "newest_local_pair_local_smart_query_replay_vec_only_order": newest_local_pair_dict.get(
            "local_smart_query_replay_vec_only_order"
        ),
        "newest_local_pair_local_qmd_order_summary": newest_local_pair_dict.get(
            "local_qmd_order_summary"
        ),
        "newest_local_pair_local_smart_query_order_summary": newest_local_pair_dict.get(
            "local_smart_query_order_summary"
        ),
        "newest_local_pair_qmd_default_replay_relation_status": newest_local_pair_dict.get(
            "qmd_default_replay_relation_status"
        ),
        "newest_local_pair_qmd_default_replay_relation_summary": newest_local_pair_dict.get(
            "qmd_default_replay_relation_summary"
        ),
        "newest_local_pair_query_document_source": newest_local_pair_dict.get(
            "query_document_source"
        ),
        "newest_local_pair_query_document_signature": newest_local_pair_dict.get(
            "query_document_signature"
        ),
        "newest_local_pair_expansion_signature": newest_local_pair_dict.get(
            "expansion_signature"
        ),
        "newest_local_pair_query_shape_summary": newest_local_pair_dict.get(
            "query_shape_summary"
        ),
        "default_order_first_divergence": newest_local_pair_dict.get("default_order_first_divergence"),
        "replay_order_first_divergence": newest_local_pair_dict.get("replay_order_first_divergence"),
        "order_vs_replay_first_divergence": newest_local_pair_dict.get(
            "order_vs_replay_first_divergence"
        ),
        "after_reset_order_first_divergence": newest_local_pair_dict.get(
            "after_reset_order_first_divergence"
        ),
        "after_reset_row_relation": newest_local_pair_dict.get("after_reset_row_relation"),
        "after_reset_row_relation_summary": newest_local_pair_dict.get(
            "after_reset_row_relation_summary"
        ),
        "qmd_source_dist_root": newest_local_pair_dict.get("qmd_source_dist_root"),
        "after_reset_matching_smart_query_rows": newest_local_pair_dict.get(
            "after_reset_matching_smart_query_rows"
        ),
        "after_reset_vs_smart_query_default_first_divergence": newest_local_pair_dict.get(
            "after_reset_vs_smart_query_default_first_divergence"
        ),
        "after_reset_vs_smart_query_replay_first_divergence": newest_local_pair_dict.get(
            "after_reset_vs_smart_query_replay_first_divergence"
        ),
        "after_reset_qmd_row_relation": newest_local_pair_dict.get("after_reset_qmd_row_relation"),
        "after_reset_qmd_row_relation_summary": newest_local_pair_dict.get(
            "after_reset_qmd_row_relation_summary"
        ),
        "after_reset_matching_qmd_rows": newest_local_pair_dict.get("after_reset_matching_qmd_rows"),
        "after_reset_vs_qmd_default_first_divergence": newest_local_pair_dict.get(
            "after_reset_vs_qmd_default_first_divergence"
        ),
        "after_reset_vs_qmd_replay_first_divergence": newest_local_pair_dict.get(
            "after_reset_vs_qmd_replay_first_divergence"
        ),
        "authoritative_family_continuity_status": authoritative_family_dict.get("continuity_status"),
        "authoritative_family_freeze_gate_status": authoritative_family_dict.get("freeze_gate_status"),
        "authoritative_family_runtime_retarget_gate_status": authoritative_family_dict.get(
            "runtime_retarget_gate_status"
        ),
        "authoritative_family_prior_family_report_reference_status": authoritative_family_dict.get(
            "prior_family_report_reference_status"
        ),
        "authoritative_family_prior_family_report_reference_summary": authoritative_family_dict.get(
            "prior_family_report_reference_summary"
        ),
        "authoritative_family_selected_bundle_count": authoritative_family_dict.get(
            "selected_bundle_count"
        ),
        "authoritative_family_selected_bundle_source": authoritative_family_dict.get(
            "selected_bundle_source"
        ),
        "authoritative_family_newest_emitted_split_bundle_status": authoritative_family_dict.get(
            "newest_emitted_split_bundle_status"
        ),
        "authoritative_family_newest_emitted_split_bundle_summary": authoritative_family_dict.get(
            "newest_emitted_split_bundle_summary"
        ),
        "authoritative_family_newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label": authoritative_family_dict.get(
            "newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label"
        ),
        "authoritative_family_active_latest_local_red_anchor_bundle_label": authoritative_family_dict.get(
            "newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label"
        ),
        "authoritative_family_active_latest_local_red_anchor_relation_status": authoritative_active_latest_local_red_anchor_relation.get(
            "status"
        ),
        "authoritative_family_active_latest_local_red_anchor_relation_summary": authoritative_active_latest_local_red_anchor_relation.get(
            "summary"
        ),
        "authoritative_family_active_latest_local_red_anchor_summary": summarize_active_latest_local_red_anchor(
            newest_local_pair_dict,
            authoritative_family_dict,
        ),
        "authoritative_family_newest_emitted_vs_active_red_anchor_status": authoritative_newest_emitted_vs_active_red_anchor_claim.get(
            "status"
        ),
        "authoritative_family_newest_emitted_vs_active_red_anchor_summary": summarize_newest_emitted_split_bundle_vs_active_red_anchor(
            authoritative_family_dict,
        ),
        "authoritative_family_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys": authoritative_family_dict.get(
            "newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys"
        ),
        "authoritative_family_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_labels": authoritative_family_dict.get(
            "newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_labels"
        ),
        "authoritative_family_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_review_lines": authoritative_family_dict.get(
            "newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_review_lines"
        ),
        "authoritative_family_active_latest_local_red_anchor_reopened_local_bucket_keys": authoritative_family_dict.get(
            "newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys"
        ),
        "authoritative_family_active_latest_local_red_anchor_reopened_local_bucket_labels": authoritative_family_dict.get(
            "newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_labels"
        ),
        "authoritative_family_active_latest_local_red_anchor_reopened_local_review_lines": authoritative_family_dict.get(
            "newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_review_lines"
        ),
        "authoritative_family_newest_emitted_split_bundle_reopened_local_bucket_keys": authoritative_family_dict.get(
            "newest_emitted_split_bundle_reopened_local_bucket_keys"
        ),
        "authoritative_family_newest_emitted_split_bundle_reopened_local_bucket_labels": authoritative_family_dict.get(
            "newest_emitted_split_bundle_reopened_local_bucket_labels"
        ),
        "authoritative_family_newest_emitted_split_bundle_reopened_local_review_lines": authoritative_family_dict.get(
            "newest_emitted_split_bundle_reopened_local_review_lines"
        ),
        "authoritative_family_newest_emitted_split_bundle_local_qmd_internal_bucket_keys": authoritative_family_dict.get(
            "newest_emitted_split_bundle_local_qmd_internal_bucket_keys"
        ),
        "authoritative_family_newest_emitted_split_bundle_local_qmd_internal_bucket_labels": authoritative_family_dict.get(
            "newest_emitted_split_bundle_local_qmd_internal_bucket_labels"
        ),
        "authoritative_family_newest_emitted_split_bundle_local_qmd_internal_review_lines": authoritative_family_dict.get(
            "newest_emitted_split_bundle_local_qmd_internal_review_lines"
        ),
        "authoritative_family_newest_emitted_split_bundle_local_qmd_default_order": authoritative_family_dict.get(
            "newest_emitted_split_bundle_local_qmd_default_order"
        ),
        "authoritative_family_newest_emitted_split_bundle_local_qmd_replay_order": authoritative_family_dict.get(
            "newest_emitted_split_bundle_local_qmd_replay_order"
        ),
        "authoritative_family_newest_emitted_split_bundle_local_qmd_after_reset_order": authoritative_family_dict.get(
            "newest_emitted_split_bundle_local_qmd_after_reset_order"
        ),
        "authoritative_family_newest_emitted_split_bundle_local_smart_query_default_order": authoritative_family_dict.get(
            "newest_emitted_split_bundle_local_smart_query_default_order"
        ),
        "authoritative_family_newest_emitted_split_bundle_local_smart_query_replay_order": authoritative_family_dict.get(
            "newest_emitted_split_bundle_local_smart_query_replay_order"
        ),
        "authoritative_family_newest_emitted_split_bundle_local_smart_query_replay_lex_only_order": authoritative_family_dict.get(
            "newest_emitted_split_bundle_local_smart_query_replay_lex_only_order"
        ),
        "authoritative_family_newest_emitted_split_bundle_local_smart_query_replay_vec_only_order": authoritative_family_dict.get(
            "newest_emitted_split_bundle_local_smart_query_replay_vec_only_order"
        ),
        "authoritative_family_newest_emitted_split_bundle_local_qmd_order_summary": authoritative_family_dict.get(
            "newest_emitted_split_bundle_local_qmd_order_summary"
        ),
        "authoritative_family_newest_emitted_split_bundle_local_smart_query_order_summary": authoritative_family_dict.get(
            "newest_emitted_split_bundle_local_smart_query_order_summary"
        ),
        "authoritative_family_newest_emitted_split_bundle_default_order_first_divergence": authoritative_family_dict.get(
            "newest_emitted_split_bundle_default_order_first_divergence"
        ),
        "authoritative_family_newest_emitted_split_bundle_replay_order_first_divergence": authoritative_family_dict.get(
            "newest_emitted_split_bundle_replay_order_first_divergence"
        ),
        "authoritative_family_newest_emitted_split_bundle_order_vs_replay_first_divergence": authoritative_family_dict.get(
            "newest_emitted_split_bundle_order_vs_replay_first_divergence"
        ),
        "authoritative_family_newest_emitted_split_bundle_after_reset_order_first_divergence": authoritative_family_dict.get(
            "newest_emitted_split_bundle_after_reset_order_first_divergence"
        ),
        "authoritative_family_newest_emitted_split_bundle_local_default_exact_match": authoritative_family_dict.get(
            "newest_emitted_split_bundle_local_default_exact_match"
        ),
        "authoritative_family_newest_emitted_split_bundle_local_default_alignment_status": authoritative_family_dict.get(
            "newest_emitted_split_bundle_local_default_alignment_status"
        ),
        "authoritative_family_newest_emitted_split_bundle_local_default_alignment_summary": authoritative_family_dict.get(
            "newest_emitted_split_bundle_local_default_alignment_summary"
        ),
        "authoritative_family_newest_emitted_split_bundle_local_replay_exact_match": authoritative_family_dict.get(
            "newest_emitted_split_bundle_local_replay_exact_match"
        ),
        "authoritative_family_newest_emitted_split_bundle_local_replay_alignment_status": authoritative_family_dict.get(
            "newest_emitted_split_bundle_local_replay_alignment_status"
        ),
        "authoritative_family_newest_emitted_split_bundle_local_replay_alignment_summary": authoritative_family_dict.get(
            "newest_emitted_split_bundle_local_replay_alignment_summary"
        ),
        "authoritative_family_newest_emitted_split_bundle_local_replay_lex_only_exact_match": authoritative_family_dict.get(
            "newest_emitted_split_bundle_local_replay_lex_only_exact_match"
        ),
        "authoritative_family_newest_emitted_split_bundle_local_replay_vec_only_exact_match": authoritative_family_dict.get(
            "newest_emitted_split_bundle_local_replay_vec_only_exact_match"
        ),
        "authoritative_family_newest_emitted_split_bundle_local_replay_lex_only_divergence": authoritative_family_dict.get(
            "newest_emitted_split_bundle_local_replay_lex_only_divergence"
        ),
        "authoritative_family_newest_emitted_split_bundle_local_replay_vec_only_divergence": authoritative_family_dict.get(
            "newest_emitted_split_bundle_local_replay_vec_only_divergence"
        ),
        "authoritative_family_newest_emitted_split_bundle_local_shape_summary": authoritative_family_dict.get(
            "newest_emitted_split_bundle_local_shape_summary"
        ),
        "authoritative_family_newest_emitted_split_bundle_local_qmd_internal_shape_summary": authoritative_family_dict.get(
            "newest_emitted_split_bundle_local_qmd_internal_shape_summary"
        ),
        "authoritative_family_newest_emitted_split_bundle_qmd_default_replay_relation_status": authoritative_family_dict.get(
            "newest_emitted_split_bundle_qmd_default_replay_relation_status"
        ),
        "authoritative_family_newest_emitted_split_bundle_qmd_default_replay_relation_summary": authoritative_family_dict.get(
            "newest_emitted_split_bundle_qmd_default_replay_relation_summary"
        ),
        "authoritative_family_newest_emitted_split_bundle_after_reset_row_relation": authoritative_family_dict.get(
            "newest_emitted_split_bundle_after_reset_row_relation"
        ),
        "authoritative_family_newest_emitted_split_bundle_after_reset_row_relation_summary": authoritative_family_dict.get(
            "newest_emitted_split_bundle_after_reset_row_relation_summary"
        ),
        "authoritative_family_newest_emitted_split_bundle_after_reset_matching_smart_query_rows": authoritative_family_dict.get(
            "newest_emitted_split_bundle_after_reset_matching_smart_query_rows"
        ),
        "authoritative_family_newest_emitted_split_bundle_after_reset_vs_smart_query_default_first_divergence": authoritative_family_dict.get(
            "newest_emitted_split_bundle_after_reset_vs_smart_query_default_first_divergence"
        ),
        "authoritative_family_newest_emitted_split_bundle_after_reset_vs_smart_query_replay_first_divergence": authoritative_family_dict.get(
            "newest_emitted_split_bundle_after_reset_vs_smart_query_replay_first_divergence"
        ),
        "authoritative_family_newest_emitted_split_bundle_after_reset_qmd_row_relation": authoritative_family_dict.get(
            "newest_emitted_split_bundle_after_reset_qmd_row_relation"
        ),
        "authoritative_family_newest_emitted_split_bundle_after_reset_qmd_row_relation_summary": authoritative_family_dict.get(
            "newest_emitted_split_bundle_after_reset_qmd_row_relation_summary"
        ),
        "authoritative_family_newest_emitted_split_bundle_after_reset_matching_qmd_rows": authoritative_family_dict.get(
            "newest_emitted_split_bundle_after_reset_matching_qmd_rows"
        ),
        "authoritative_family_newest_emitted_split_bundle_after_reset_vs_qmd_default_first_divergence": authoritative_family_dict.get(
            "newest_emitted_split_bundle_after_reset_vs_qmd_default_first_divergence"
        ),
        "authoritative_family_newest_emitted_split_bundle_after_reset_vs_qmd_replay_first_divergence": authoritative_family_dict.get(
            "newest_emitted_split_bundle_after_reset_vs_qmd_replay_first_divergence"
        ),
        "authoritative_family_newest_emitted_split_bundle_query_document_source": authoritative_family_dict.get(
            "newest_emitted_split_bundle_query_document_source"
        ),
        "authoritative_family_newest_emitted_split_bundle_query_document_signature": authoritative_family_dict.get(
            "newest_emitted_split_bundle_query_document_signature"
        ),
        "authoritative_family_newest_emitted_split_bundle_expansion_signature": authoritative_family_dict.get(
            "newest_emitted_split_bundle_expansion_signature"
        ),
        "authoritative_family_newest_emitted_split_bundle_query_shape_summary": authoritative_family_dict.get(
            "newest_emitted_split_bundle_query_shape_summary"
        ),
        "authoritative_family_newest_emitted_split_bundle_authority_note": authoritative_family_dict.get(
            "newest_emitted_split_bundle_authority_note"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_status": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_status"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_summary": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_summary"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_previous_bundle_label": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_previous_bundle_label"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_current_bundle_label": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_current_bundle_label"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_previous_relation_status": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_previous_relation_status"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_current_relation_status": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_current_relation_status"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_previous_relation_summary": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_previous_relation_summary"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_current_relation_summary": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_current_relation_summary"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_bundle_label": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_bundle_label"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_bundle_label": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_bundle_label"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_status": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_status"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_summary": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_summary"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_previous_reopened_local_bucket_keys": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_previous_reopened_local_bucket_keys"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_previous_reopened_local_bucket_labels": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_previous_reopened_local_bucket_labels"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_previous_reopened_local_review_lines": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_previous_reopened_local_review_lines"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_keys": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_keys"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_labels": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_labels"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_previous_local_qmd_internal_review_lines": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_previous_local_qmd_internal_review_lines"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_current_reopened_local_bucket_keys": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_current_reopened_local_bucket_keys"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_current_reopened_local_bucket_labels": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_current_reopened_local_bucket_labels"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_current_reopened_local_review_lines": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_current_reopened_local_review_lines"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_keys": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_keys"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_labels": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_labels"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_current_local_qmd_internal_review_lines": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_current_local_qmd_internal_review_lines"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_bucket_keys": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_bucket_keys"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_bucket_labels": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_bucket_labels"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_review_lines": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_review_lines"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_bucket_keys": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_bucket_keys"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_bucket_labels": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_bucket_labels"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_review_lines": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_review_lines"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_latest_local_anchor_bucket_role_transition_summary": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_latest_local_anchor_bucket_role_transition_summary"
        ),
        "authoritative_family_newest_emitted_split_bundle_transition_local_qmd_internal_bucket_role_transition_summary": authoritative_family_dict.get(
            "newest_emitted_split_bundle_transition_local_qmd_internal_bucket_role_transition_summary"
        ),
        "authoritative_family_status": authoritative_family_dict.get("status"),
        "authoritative_family_summary": summarize_family_claim(authoritative_family_dict),
        "authoritative_family_metadata_only_changed_bucket_keys": authoritative_family_dict.get(
            "metadata_only_changed_bucket_keys"
        ),
        "authoritative_family_runtime_blocking_bucket_keys": authoritative_family_dict.get(
            "runtime_blocking_bucket_keys"
        ),
        "authoritative_family_runtime_only_blocking_bucket_keys": authoritative_family_dict.get(
            "runtime_only_blocking_bucket_keys"
        ),
        "authoritative_family_runtime_blocking_changed_bucket_keys": authoritative_family_dict.get(
            "runtime_blocking_changed_bucket_keys"
        ),
        "authoritative_family_carried_drift_bucket_keys": authoritative_family_dict.get(
            "carried_drift_bucket_keys"
        ),
        "authoritative_family_bundle_count_contract_review_status": authoritative_family_dict.get(
            "bundle_count_contract_review_status"
        ),
        "authoritative_family_bundle_count_contract_review_summary": authoritative_family_dict.get(
            "bundle_count_contract_review_summary"
        ),
        "authoritative_family_bundle_count_drift_lines": authoritative_family_dict.get(
            "bundle_count_drift_lines"
        ),
        "authoritative_family_pending_explicit_review_bucket_keys": authoritative_family_dict.get(
            "pending_explicit_review_bucket_keys"
        ),
        "authoritative_family_pending_explicit_review_bundle_count_drift_lines": authoritative_family_dict.get(
            "pending_explicit_review_bundle_count_drift_lines"
        ),
        "authoritative_family_next_action": authoritative_family_dict.get("next_action"),
        "matching_current_code_reread_continuity_status": matching_current_code_reread_dict.get(
            "continuity_status"
        ),
        "matching_current_code_reread_freeze_gate_status": matching_current_code_reread_dict.get(
            "freeze_gate_status"
        ),
        "matching_current_code_reread_runtime_retarget_gate_status": matching_current_code_reread_dict.get(
            "runtime_retarget_gate_status"
        ),
        "matching_current_code_reread_prior_family_report_reference_status": matching_current_code_reread_dict.get(
            "prior_family_report_reference_status"
        ),
        "matching_current_code_reread_prior_family_report_reference_summary": matching_current_code_reread_dict.get(
            "prior_family_report_reference_summary"
        ),
        "matching_current_code_reread_selected_bundle_count": matching_current_code_reread_dict.get(
            "selected_bundle_count"
        ),
        "matching_current_code_reread_selected_bundle_source": matching_current_code_reread_dict.get(
            "selected_bundle_source"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_status": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_status"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_summary": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_summary"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label"
        ),
        "matching_current_code_reread_active_latest_local_red_anchor_bundle_label": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_active_latest_local_red_anchor_bundle_label"
        ),
        "matching_current_code_reread_active_latest_local_red_anchor_relation_status": matching_current_code_active_latest_local_red_anchor_relation.get(
            "status"
        ),
        "matching_current_code_reread_active_latest_local_red_anchor_relation_summary": matching_current_code_active_latest_local_red_anchor_relation.get(
            "summary"
        ),
        "matching_current_code_reread_active_latest_local_red_anchor_summary": summarize_active_latest_local_red_anchor(
            newest_local_pair_dict,
            matching_current_code_reread_dict,
        ),
        "matching_current_code_reread_newest_emitted_vs_active_red_anchor_status": matching_current_code_newest_emitted_vs_active_red_anchor_claim.get(
            "status"
        ),
        "matching_current_code_reread_newest_emitted_vs_active_red_anchor_summary": summarize_newest_emitted_split_bundle_vs_active_red_anchor(
            matching_current_code_reread_dict,
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_labels": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_labels"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_review_lines": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_review_lines"
        ),
        "matching_current_code_reread_active_latest_local_red_anchor_reopened_local_bucket_keys": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_keys"
        ),
        "matching_current_code_reread_active_latest_local_red_anchor_reopened_local_bucket_labels": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_bucket_labels"
        ),
        "matching_current_code_reread_active_latest_local_red_anchor_reopened_local_review_lines": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_active_latest_local_red_anchor_reopened_local_review_lines"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_reopened_local_bucket_keys": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_reopened_local_bucket_keys"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_reopened_local_bucket_labels": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_reopened_local_bucket_labels"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_reopened_local_review_lines": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_reopened_local_review_lines"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_local_qmd_internal_bucket_keys": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_local_qmd_internal_bucket_keys"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_local_qmd_internal_bucket_labels": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_local_qmd_internal_bucket_labels"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_local_qmd_internal_review_lines": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_local_qmd_internal_review_lines"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_local_qmd_default_order": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_local_qmd_default_order"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_local_qmd_replay_order": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_local_qmd_replay_order"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_local_qmd_after_reset_order": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_local_qmd_after_reset_order"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_local_smart_query_default_order": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_local_smart_query_default_order"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_local_smart_query_replay_order": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_local_smart_query_replay_order"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_local_smart_query_replay_lex_only_order": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_local_smart_query_replay_lex_only_order"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_local_smart_query_replay_vec_only_order": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_local_smart_query_replay_vec_only_order"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_local_qmd_order_summary": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_local_qmd_order_summary"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_local_smart_query_order_summary": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_local_smart_query_order_summary"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_default_order_first_divergence": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_default_order_first_divergence"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_replay_order_first_divergence": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_replay_order_first_divergence"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_order_vs_replay_first_divergence": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_order_vs_replay_first_divergence"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_after_reset_order_first_divergence": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_after_reset_order_first_divergence"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_local_default_exact_match": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_local_default_exact_match"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_local_default_alignment_status": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_local_default_alignment_status"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_local_default_alignment_summary": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_local_default_alignment_summary"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_local_replay_exact_match": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_local_replay_exact_match"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_local_replay_alignment_status": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_local_replay_alignment_status"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_local_replay_alignment_summary": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_local_replay_alignment_summary"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_local_replay_lex_only_exact_match": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_local_replay_lex_only_exact_match"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_local_replay_vec_only_exact_match": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_local_replay_vec_only_exact_match"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_local_replay_lex_only_divergence": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_local_replay_lex_only_divergence"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_local_replay_vec_only_divergence": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_local_replay_vec_only_divergence"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_local_shape_summary": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_local_shape_summary"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_local_qmd_internal_shape_summary": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_local_qmd_internal_shape_summary"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_qmd_default_replay_relation_status": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_qmd_default_replay_relation_status"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_qmd_default_replay_relation_summary": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_qmd_default_replay_relation_summary"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_after_reset_row_relation": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_after_reset_row_relation"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_after_reset_row_relation_summary": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_after_reset_row_relation_summary"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_after_reset_matching_smart_query_rows": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_after_reset_matching_smart_query_rows"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_after_reset_vs_smart_query_default_first_divergence": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_after_reset_vs_smart_query_default_first_divergence"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_after_reset_vs_smart_query_replay_first_divergence": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_after_reset_vs_smart_query_replay_first_divergence"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_after_reset_qmd_row_relation": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_after_reset_qmd_row_relation"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_after_reset_qmd_row_relation_summary": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_after_reset_qmd_row_relation_summary"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_after_reset_matching_qmd_rows": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_after_reset_matching_qmd_rows"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_after_reset_vs_qmd_default_first_divergence": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_after_reset_vs_qmd_default_first_divergence"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_after_reset_vs_qmd_replay_first_divergence": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_after_reset_vs_qmd_replay_first_divergence"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_query_document_source": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_query_document_source"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_query_document_signature": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_query_document_signature"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_expansion_signature": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_expansion_signature"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_query_shape_summary": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_query_shape_summary"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_authority_note": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_authority_note"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_status": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_status"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_summary": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_summary"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_bundle_label": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_previous_bundle_label"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_current_bundle_label": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_current_bundle_label"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_relation_status": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_previous_relation_status"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_current_relation_status": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_current_relation_status"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_relation_summary": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_previous_relation_summary"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_current_relation_summary": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_current_relation_summary"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_bundle_label": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_bundle_label"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_bundle_label": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_bundle_label"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_status": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_status"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_summary": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_active_latest_local_red_anchor_transition_summary"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_reopened_local_bucket_keys": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_previous_reopened_local_bucket_keys"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_reopened_local_bucket_labels": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_previous_reopened_local_bucket_labels"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_reopened_local_review_lines": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_previous_reopened_local_review_lines"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_keys": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_keys"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_labels": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_previous_local_qmd_internal_bucket_labels"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_local_qmd_internal_review_lines": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_previous_local_qmd_internal_review_lines"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_current_reopened_local_bucket_keys": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_current_reopened_local_bucket_keys"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_current_reopened_local_bucket_labels": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_current_reopened_local_bucket_labels"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_current_reopened_local_review_lines": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_current_reopened_local_review_lines"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_keys": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_keys"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_labels": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_current_local_qmd_internal_bucket_labels"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_current_local_qmd_internal_review_lines": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_current_local_qmd_internal_review_lines"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_bucket_keys": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_bucket_keys"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_bucket_labels": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_bucket_labels"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_review_lines": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_previous_active_latest_local_red_anchor_reopened_local_review_lines"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_bucket_keys": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_bucket_keys"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_bucket_labels": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_bucket_labels"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_review_lines": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_current_active_latest_local_red_anchor_reopened_local_review_lines"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_latest_local_anchor_bucket_role_transition_summary": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_latest_local_anchor_bucket_role_transition_summary"
        ),
        "matching_current_code_reread_newest_emitted_split_bundle_transition_local_qmd_internal_bucket_role_transition_summary": matching_current_code_reread_dict.get(
            "newest_emitted_split_bundle_transition_local_qmd_internal_bucket_role_transition_summary"
        ),
        "matching_current_code_reread_status": matching_current_code_reread_dict.get("status"),
        "matching_current_code_reread_summary": summarize_family_claim(
            matching_current_code_reread_dict
        ),
        "matching_current_code_reread_metadata_only_changed_bucket_keys": matching_current_code_reread_dict.get(
            "metadata_only_changed_bucket_keys"
        ),
        "matching_current_code_reread_runtime_blocking_bucket_keys": matching_current_code_reread_dict.get(
            "runtime_blocking_bucket_keys"
        ),
        "matching_current_code_reread_runtime_only_blocking_bucket_keys": matching_current_code_reread_dict.get(
            "runtime_only_blocking_bucket_keys"
        ),
        "matching_current_code_reread_runtime_blocking_changed_bucket_keys": matching_current_code_reread_dict.get(
            "runtime_blocking_changed_bucket_keys"
        ),
        "matching_current_code_reread_carried_drift_bucket_keys": matching_current_code_reread_dict.get(
            "carried_drift_bucket_keys"
        ),
        "matching_current_code_reread_bundle_count_contract_review_status": matching_current_code_reread_dict.get(
            "bundle_count_contract_review_status"
        ),
        "matching_current_code_reread_bundle_count_contract_review_summary": matching_current_code_reread_dict.get(
            "bundle_count_contract_review_summary"
        ),
        "matching_current_code_reread_bundle_count_drift_lines": matching_current_code_reread_dict.get(
            "bundle_count_drift_lines"
        ),
        "matching_current_code_reread_pending_explicit_review_bucket_keys": matching_current_code_reread_dict.get(
            "pending_explicit_review_bucket_keys"
        ),
        "matching_current_code_reread_pending_explicit_review_bundle_count_drift_lines": matching_current_code_reread_dict.get(
            "pending_explicit_review_bundle_count_drift_lines"
        ),
        "matching_current_code_reread_next_action": matching_current_code_reread_dict.get(
            "next_action"
        ),
        "current_code_honesty_delta_status": current_code_honesty_delta_dict.get("status"),
        "current_code_honesty_delta_summary": summarize_current_code_honesty_delta(
            current_code_honesty_delta_dict
        ),
        "matching_current_code_reread_current_code_honesty_delta_status": current_code_honesty_delta_dict.get(
            "status"
        ),
        "matching_current_code_reread_current_code_honesty_delta_summary": summarize_current_code_honesty_delta(
            current_code_honesty_delta_dict
        ),
        "authoritative_runtime_only_blocking_bucket_keys": current_code_honesty_delta_dict.get(
            "authoritative_runtime_only_blocking_bucket_keys"
        ),
        "current_code_runtime_only_blocking_bucket_keys": current_code_honesty_delta_dict.get(
            "current_code_runtime_only_blocking_bucket_keys"
        ),
        "shared_runtime_only_blocking_bucket_keys": current_code_honesty_delta_dict.get(
            "shared_runtime_only_blocking_bucket_keys"
        ),
        "current_code_only_runtime_only_blocking_bucket_keys": current_code_honesty_delta_dict.get(
            "current_code_only_runtime_only_blocking_bucket_keys"
        ),
        "authoritative_only_runtime_only_blocking_bucket_keys": current_code_honesty_delta_dict.get(
            "authoritative_only_runtime_only_blocking_bucket_keys"
        ),
        "authoritative_carried_but_current_code_runtime_only_bucket_keys": current_code_honesty_delta_dict.get(
            "authoritative_carried_but_current_code_runtime_only_bucket_keys"
        ),
        "matching_current_code_reread_authoritative_runtime_only_blocking_bucket_keys": current_code_honesty_delta_dict.get(
            "authoritative_runtime_only_blocking_bucket_keys"
        ),
        "matching_current_code_reread_current_code_runtime_only_blocking_bucket_keys": current_code_honesty_delta_dict.get(
            "current_code_runtime_only_blocking_bucket_keys"
        ),
        "matching_current_code_reread_shared_runtime_only_blocking_bucket_keys": current_code_honesty_delta_dict.get(
            "shared_runtime_only_blocking_bucket_keys"
        ),
        "matching_current_code_reread_current_code_only_runtime_only_blocking_bucket_keys": current_code_honesty_delta_dict.get(
            "current_code_only_runtime_only_blocking_bucket_keys"
        ),
        "matching_current_code_reread_authoritative_only_runtime_only_blocking_bucket_keys": current_code_honesty_delta_dict.get(
            "authoritative_only_runtime_only_blocking_bucket_keys"
        ),
        "matching_current_code_reread_authoritative_carried_but_current_code_runtime_only_bucket_keys": current_code_honesty_delta_dict.get(
            "authoritative_carried_but_current_code_runtime_only_bucket_keys"
        ),
        "latest_local_anchor_freeze_vs_runtime_relation_summary": summarize_latest_local_anchor_freeze_vs_runtime_relation(
            newest_local_pair_dict,
            authoritative_family_dict,
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Run the authoritative ignored-live broader expand guard, extract the emitted split bundle label, "
            "and rebuild the pair/family/current-code-reread reports from that anchor."
        )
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
            "prefix for generated outputs; also writes <prefix>-live-guard.stdout.txt, "
            "<prefix>-live-guard.stderr.txt, and <prefix>-live-guard-summary.json"
        ),
    )
    parser.add_argument(
        "--test-name",
        help=(
            "ignored live test name to run "
            f"(default: reuse prior family report when available, else {DEFAULT_TEST_NAME})"
        ),
    )
    parser.add_argument(
        "--rebuild-script",
        type=pathlib.Path,
        default=pathlib.Path("scripts/rebuild_query_expand_broader_family_reports.py"),
        help="path to the rebuild helper script",
    )
    parser.add_argument(
        "--maintained-report-dir",
        type=pathlib.Path,
        help=(
            "maintained broader probe report directory "
            f"(default: reuse prior family report when available, else {DEFAULT_MAINTAINED_REPORT_DIR})"
        ),
    )
    parser.add_argument(
        "--split-root",
        type=pathlib.Path,
        help=(
            "split bundle root directory "
            f"(default: infer from prior family selected_bundle_dirs when available, else {DEFAULT_SPLIT_ROOT})"
        ),
    )
    parser.add_argument(
        "--selection-mode",
        choices=(
            "required-layout",
            "prefer-command-capture-compatible",
            "require-command-capture-compatible",
        ),
        help=(
            "bundle family selection mode for the family and current-code reread reports "
            f"(default: reuse prior family report when available, else {DEFAULT_SELECTION_MODE})"
        ),
    )
    parser.add_argument(
        "--qmd-dist-root",
        type=pathlib.Path,
        help="optional local qmd dist root to pass through to the rebuild helper",
    )
    parser.add_argument(
        "--refresh-archived-anchor-bundle",
        action="store_true",
        help=(
            "rerun the archived anchor bundle with the current smart-query binary before rebuilding the broader family/current-code reread reports"
        ),
    )
    parser.add_argument(
        "--rerun-archived-helper",
        type=pathlib.Path,
        default=pathlib.Path("scripts/rerun_archived_query_expand_split_bundle.py"),
        help="path to the archived split-bundle rerun helper script",
    )
    parser.add_argument(
        "--smart-query-bin",
        type=pathlib.Path,
        default=pathlib.Path("target/debug/smart-query"),
        help="current smart-query binary to pass to the archived rerun helper",
    )
    parser.add_argument(
        "--frozen-pair-report-json",
        type=pathlib.Path,
        help=(
            "optional frozen-control pair report JSON to compare against the rebuilt active pair and carry "
            "forward as an active-vs-frozen replay-sensitivity claim"
        ),
    )
    parser.add_argument(
        "--write-active-vs-frozen-replay-sensitivity-json",
        type=pathlib.Path,
        help=(
            "optional path for the compact active-vs-frozen replay-sensitivity artifact; "
            "defaults to <output_prefix>-active-vs-frozen-replay-sensitivity.json when "
            "--frozen-pair-report-json is provided"
        ),
    )
    parser.add_argument(
        "--direct-variability-summaries",
        nargs="+",
        help=(
            "optional repeated direct live-qmd side-by-side summary.json paths or bundle dirs to classify "
            "whether direct expand variability is qmd-side, smart-query-side, or shared"
        ),
    )
    parser.add_argument(
        "--propagate-live-guard-failure",
        action="store_true",
        help="exit with the ignored-live guard status after rebuilding reports instead of succeeding on evidence capture",
    )
    parser.add_argument(
        "--restore-missing-prior-family-chain",
        action="store_true",
        help=(
            "when prior_family_report_json is missing, rerun the recorded recovery chain from the earliest missing dependency "
            "before attempting the live guard"
        ),
    )
    parser.add_argument(
        "--restore-missing-prior-family-chain-max-depth",
        type=int,
        default=6,
        help="maximum recorded recovery-chain depth to follow when --restore-missing-prior-family-chain is set (default: 6)",
    )
    args = parser.parse_args()

    output_prefix = args.output_prefix.expanduser()
    stdout_path, stderr_path, summary_path = build_transcript_paths(output_prefix)
    rebuild_script = args.rebuild_script.expanduser()
    prior_family_report_json = args.prior_family_report_json.expanduser().resolve()
    frozen_pair_report_json = None
    frozen_pair_report_json_source = None
    if args.frozen_pair_report_json is not None:
        frozen_pair_report_json = args.frozen_pair_report_json.expanduser().resolve()
        frozen_pair_report_json_source = "argv.--frozen-pair-report-json"
    active_vs_frozen_replay_sensitivity_json = None
    if args.write_active_vs_frozen_replay_sensitivity_json is not None:
        active_vs_frozen_replay_sensitivity_json = (
            args.write_active_vs_frozen_replay_sensitivity_json.expanduser().resolve(strict=False)
        )
    restored_prior_family_recovery_steps: list[dict[str, object]] = []

    if not rebuild_script.exists():
        raise FileNotFoundError(f"missing rebuild helper: {rebuild_script}")
    if frozen_pair_report_json is not None and not frozen_pair_report_json.exists():
        raise FileNotFoundError(f"missing frozen pair report json: {frozen_pair_report_json}")
    if not prior_family_report_json.exists():
        if args.restore_missing_prior_family_chain:
            try:
                restored_prior_family_recovery_steps = restore_missing_prior_family_recovery_chain(
                    prior_family_report_json,
                    max_depth=max(1, args.restore_missing_prior_family_chain_max_depth),
                )
            except Exception as exc:
                write_prior_family_recovery_failure_summary(
                    summary_path=summary_path,
                    prior_family_report_json=prior_family_report_json,
                    restore_missing_prior_family_chain_requested=args.restore_missing_prior_family_chain,
                    restore_missing_prior_family_chain_max_depth=args.restore_missing_prior_family_chain_max_depth,
                    restored_prior_family_recovery_steps=restored_prior_family_recovery_steps,
                    error_message=str(exc),
                )
                raise
        if not prior_family_report_json.exists():
            error_message = build_missing_prior_family_report_message(prior_family_report_json)
            write_prior_family_recovery_failure_summary(
                summary_path=summary_path,
                prior_family_report_json=prior_family_report_json,
                restore_missing_prior_family_chain_requested=args.restore_missing_prior_family_chain,
                restore_missing_prior_family_chain_max_depth=args.restore_missing_prior_family_chain_max_depth,
                restored_prior_family_recovery_steps=restored_prior_family_recovery_steps,
                error_message=error_message,
            )
            raise FileNotFoundError(
                error_message
            )

    prior_family_report = load_json_object(prior_family_report_json)
    if frozen_pair_report_json is None:
        frozen_pair_report_json, frozen_pair_report_json_source = resolve_existing_frozen_pair_report_json(
            prior_family_report,
            source_prefix="prior_family_report",
        )
    if active_vs_frozen_replay_sensitivity_json is None and frozen_pair_report_json is not None:
        active_vs_frozen_replay_sensitivity_json = (
            build_active_vs_frozen_replay_sensitivity_json_path(output_prefix).resolve(strict=False)
        )
    if active_vs_frozen_replay_sensitivity_json is not None and frozen_pair_report_json is None:
        raise ValueError(
            "--write-active-vs-frozen-replay-sensitivity-json requires --frozen-pair-report-json or prior-family metadata with frozen_pair_report_json"
        )
    direct_variability_inputs, direct_variability_inputs_source = resolve_direct_variability_inputs(
        args.direct_variability_summaries,
        prior_family_report=prior_family_report,
    )
    direct_variability_summary_json = None
    if direct_variability_inputs:
        direct_variability_summary_json = build_direct_variability_summary_json_path(
            output_prefix
        ).resolve(strict=False)
    effective_test_name, test_name_source = resolve_test_name(
        args.test_name,
        prior_family_report=prior_family_report,
    )
    effective_selection_mode, selection_mode_source = resolve_selection_mode(
        args.selection_mode,
        prior_family_report=prior_family_report,
    )
    effective_maintained_report_dir, maintained_report_dir_source = resolve_maintained_report_dir(
        args.maintained_report_dir,
        prior_family_report=prior_family_report,
    )
    effective_split_root, split_root_source = resolve_split_root(
        args.split_root,
        prior_family_report=prior_family_report,
    )
    effective_qmd_dist_root, qmd_dist_root_source = resolve_qmd_dist_root(
        args.qmd_dist_root,
        prior_family_report=prior_family_report,
    )

    live_guard_command = build_live_guard_command(effective_test_name)
    preexisting_bundle_dirs = set(list_split_bundle_dirs(effective_split_root))
    completed = run_command(live_guard_command, capture_output=True)
    stdout = completed.stdout or ""
    stderr = completed.stderr or ""
    write_transcript(stdout_path, stdout)
    write_transcript(stderr_path, stderr)

    emitted_bundle_label = extract_bundle_label(stdout, stderr)
    emitted_bundle_path = extract_bundle_path(stdout, stderr)
    emitted_bundle_line_present = emitted_bundle_label is not None or emitted_bundle_path is not None
    emitted_bundle_path_exists_value = emitted_bundle_path_exists(emitted_bundle_path)
    emitted_bundle_was_preexisting_value = emitted_bundle_was_preexisting(
        emitted_bundle_path,
        preexisting_bundle_dirs,
    )
    discovered_bundle_dirs = discover_new_bundle_dirs(effective_split_root, preexisting_bundle_dirs)
    bundle_discovery_candidates = [str(path) for path in discovered_bundle_dirs]

    matching_discovered_bundles = matching_discovered_bundle_dirs(
        emitted_bundle_label,
        emitted_bundle_path,
        discovered_bundle_dirs,
    )
    emitted_bundle_matches_discovered_bundle = len(matching_discovered_bundles) > 0

    bundle_label = emitted_bundle_label
    bundle_path = emitted_bundle_path
    bundle_discovery_method = "bundle_line" if bundle_label is not None else None
    bundle_resolution_error: str | None = None
    if bundle_label is None:
        if len(discovered_bundle_dirs) == 1:
            discovered_bundle_dir = discovered_bundle_dirs[0]
            bundle_label = discovered_bundle_dir.name
            bundle_path = str(discovered_bundle_dir)
            bundle_discovery_method = "split_root_scan"
        elif len(discovered_bundle_dirs) > 1:
            bundle_discovery_method = "ambiguous_split_root_scan"
        else:
            bundle_discovery_method = "split_root_scan_no_candidates"
    elif emitted_bundle_was_preexisting_value is True:
        if len(discovered_bundle_dirs) == 1:
            discovered_bundle_dir = discovered_bundle_dirs[0]
            bundle_label = discovered_bundle_dir.name
            bundle_path = str(discovered_bundle_dir)
            bundle_discovery_method = "preexisting_emitted_bundle_path_split_root_scan"
        elif len(discovered_bundle_dirs) > 1:
            bundle_label = None
            bundle_path = None
            bundle_discovery_method = "preexisting_emitted_bundle_path_ambiguous_split_root_scan"
            bundle_resolution_error = (
                "ignored-live broader expand guard emitted a replay-aware artifact bundle line, but that emitted bundle path already existed before the rerun and multiple new split bundles appeared under split_root; "
                f"settle concurrent emitters or rebuild explicitly from one anchor via {rebuild_script} (emitted: {emitted_bundle_path}; candidates: {', '.join(bundle_discovery_candidates)})"
            )
        else:
            bundle_label = None
            bundle_path = None
            bundle_discovery_method = "preexisting_emitted_bundle_path_no_new_split_bundle"
            bundle_resolution_error = (
                "ignored-live broader expand guard emitted a replay-aware artifact bundle line, but that emitted bundle path already existed before the rerun and no new split bundle appeared under split_root; "
                f"treat the emitted anchor as stale and rebuild explicitly from a confirmed new anchor via {rebuild_script} (emitted: {emitted_bundle_path})"
            )
    elif emitted_bundle_path_exists_value is False:
        if len(matching_discovered_bundles) == 1:
            discovered_bundle_dir = matching_discovered_bundles[0]
            bundle_label = discovered_bundle_dir.name
            bundle_path = str(discovered_bundle_dir)
            bundle_discovery_method = "missing_emitted_bundle_path_label_matched_split_root_scan"
        elif len(matching_discovered_bundles) > 1:
            bundle_label = None
            bundle_path = None
            bundle_discovery_method = "missing_emitted_bundle_path_ambiguous_label_match"
            bundle_resolution_error = (
                "ignored-live broader expand guard emitted a replay-aware artifact bundle line, but that emitted bundle label matched multiple new split bundles under split_root; "
                f"settle concurrent emitters or rebuild explicitly from one anchor via {rebuild_script} (emitted label: {emitted_bundle_label}; candidates: {', '.join(bundle_discovery_candidates)})"
            )
        elif len(discovered_bundle_dirs) == 1:
            discovered_bundle_dir = discovered_bundle_dirs[0]
            bundle_label = discovered_bundle_dir.name
            bundle_path = str(discovered_bundle_dir)
            bundle_discovery_method = "missing_emitted_bundle_path_split_root_scan"
        elif len(discovered_bundle_dirs) > 1:
            bundle_label = None
            bundle_path = None
            bundle_discovery_method = "missing_emitted_bundle_path_ambiguous_split_root_scan"
            bundle_resolution_error = (
                "ignored-live broader expand guard emitted a replay-aware artifact bundle line, but that emitted bundle path no longer exists and multiple new split bundles appeared under split_root; "
                f"settle concurrent emitters or rebuild explicitly from one anchor via {rebuild_script} (emitted: {emitted_bundle_path}; candidates: {', '.join(bundle_discovery_candidates)})"
            )
        else:
            bundle_discovery_method = "bundle_line_missing_path"
    elif len(discovered_bundle_dirs) == 1:
        discovered_bundle_dir = discovered_bundle_dirs[0]
        if discovered_bundle_dir in matching_discovered_bundles:
            bundle_label = discovered_bundle_dir.name
            bundle_path = str(discovered_bundle_dir)
            bundle_discovery_method = "bundle_line_and_split_root_match"
        else:
            bundle_label = None
            bundle_path = None
            bundle_discovery_method = "conflicting_emitted_bundle_line_split_root_scan"
            bundle_resolution_error = (
                "ignored-live broader expand guard emitted a replay-aware artifact bundle line, but split_root recorded a different newly created split bundle; "
                f"settle stale bundle labeling before rebuilding (emitted: {emitted_bundle_path}; discovered: {discovered_bundle_dir})"
            )
    elif len(discovered_bundle_dirs) > 1:
        if len(matching_discovered_bundles) == 1:
            discovered_bundle_dir = matching_discovered_bundles[0]
            bundle_label = discovered_bundle_dir.name
            bundle_path = str(discovered_bundle_dir)
            bundle_discovery_method = "bundle_line_and_ambiguous_split_root_scan"
        else:
            bundle_label = None
            bundle_path = None
            if emitted_bundle_matches_discovered_bundle:
                bundle_discovery_method = "bundle_line_and_ambiguous_split_root_scan"
                bundle_resolution_error = (
                    "ignored-live broader expand guard emitted a replay-aware artifact bundle line, but split_root recorded multiple newly created split bundles in the same window; "
                    f"settle concurrent emitters before rebuilding from the emitted anchor {emitted_bundle_path} (candidates: {', '.join(bundle_discovery_candidates)})"
                )
            else:
                bundle_discovery_method = "conflicting_emitted_bundle_line_ambiguous_split_root_scan"
                bundle_resolution_error = (
                    "ignored-live broader expand guard emitted a replay-aware artifact bundle line, but split_root recorded multiple different newly created split bundles; "
                    f"settle concurrent emitters or rebuild explicitly from one anchor via {rebuild_script} (emitted: {emitted_bundle_path}; candidates: {', '.join(bundle_discovery_candidates)})"
                )

    summary = summarize_completed_process(
        completed,
        bundle_label,
        bundle_path,
        stdout_path,
        stderr_path,
        live_guard_command,
    )
    summary["bundle_discovery_method"] = bundle_discovery_method
    summary["bundle_discovery_candidate_count"] = len(bundle_discovery_candidates)
    summary["bundle_discovery_candidates"] = bundle_discovery_candidates
    summary["preexisting_split_bundle_count"] = len(preexisting_bundle_dirs)
    summary["emitted_bundle_line_present"] = emitted_bundle_line_present
    summary["emitted_bundle_label"] = emitted_bundle_label
    summary["emitted_bundle_path"] = emitted_bundle_path
    summary["emitted_bundle_path_exists"] = emitted_bundle_path_exists_value
    summary["emitted_bundle_was_preexisting"] = emitted_bundle_was_preexisting_value
    summary["emitted_bundle_matches_discovered_bundle"] = emitted_bundle_matches_discovered_bundle
    summary["prior_family_report_json"] = str(prior_family_report_json)
    summary["restore_missing_prior_family_chain_requested"] = args.restore_missing_prior_family_chain
    summary["restore_missing_prior_family_chain_max_depth"] = max(
        1, args.restore_missing_prior_family_chain_max_depth
    )
    summary["restored_prior_family_recovery_steps"] = restored_prior_family_recovery_steps
    summary["restored_prior_family_recovery_step_count"] = len(restored_prior_family_recovery_steps)
    summary["restored_prior_family_recovery_targets"] = [
        str(step.get("target_family_report_json")) for step in restored_prior_family_recovery_steps
    ]
    summary["test_name"] = effective_test_name
    summary["test_name_source"] = test_name_source
    summary["selection_mode"] = effective_selection_mode
    summary["selection_mode_source"] = selection_mode_source
    summary["maintained_report_dir"] = str(effective_maintained_report_dir)
    summary["maintained_report_dir_source"] = maintained_report_dir_source
    summary["split_root"] = str(effective_split_root)
    summary["split_root_source"] = split_root_source
    summary["frozen_pair_report_json"] = (
        str(frozen_pair_report_json) if frozen_pair_report_json is not None else None
    )
    summary["frozen_pair_report_json_source"] = frozen_pair_report_json_source
    summary["active_vs_frozen_replay_sensitivity_json"] = (
        str(active_vs_frozen_replay_sensitivity_json)
        if active_vs_frozen_replay_sensitivity_json is not None
        else None
    )
    summary["direct_variability_inputs"] = direct_variability_inputs
    summary["direct_variability_inputs_source"] = direct_variability_inputs_source
    summary["direct_variability_summary_json"] = (
        str(direct_variability_summary_json) if direct_variability_summary_json is not None else None
    )
    summary["qmd_dist_root"] = str(effective_qmd_dist_root) if effective_qmd_dist_root is not None else None
    summary["qmd_dist_root_source"] = qmd_dist_root_source
    summary["refresh_archived_anchor_bundle"] = args.refresh_archived_anchor_bundle
    summary["rerun_archived_helper"] = str(args.rerun_archived_helper.expanduser())
    summary["smart_query_bin"] = str(args.smart_query_bin.expanduser())
    pair_json, family_json, current_code_reread_json = build_report_paths(output_prefix)

    if bundle_resolution_error is not None:
        summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        raise RuntimeError(bundle_resolution_error)

    if bundle_label is None:
        summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if bundle_discovery_method == "ambiguous_split_root_scan":
            raise RuntimeError(
                "ignored-live broader expand guard did not emit a replay-aware artifact bundle line and created multiple new split bundles; "
                f"settle concurrent emitters or rebuild explicitly from one anchor via {rebuild_script} (candidates: {', '.join(bundle_discovery_candidates)})"
            )
        raise RuntimeError(
            "ignored-live broader expand guard did not emit a replay-aware artifact bundle line or create exactly one new split bundle; "
            f"see {stdout_path} and {stderr_path}"
        )

    rebuild_command: list[str] = [
        sys.executable,
        str(rebuild_script),
        bundle_label,
        str(prior_family_report_json),
        str(output_prefix),
        "--maintained-report-dir",
        str(effective_maintained_report_dir),
        "--split-root",
        str(effective_split_root),
        "--selection-mode",
        effective_selection_mode,
    ]
    if effective_qmd_dist_root is not None:
        rebuild_command.extend(["--qmd-dist-root", str(effective_qmd_dist_root)])
    if args.refresh_archived_anchor_bundle:
        rebuild_command.append("--refresh-archived-anchor-bundle")
        rebuild_command.extend(
            ["--rerun-archived-helper", str(args.rerun_archived_helper.expanduser())]
        )
        rebuild_command.extend(["--smart-query-bin", str(args.smart_query_bin.expanduser())])

    summary["rebuild_command"] = rebuild_command
    summary["pair_json"] = str(pair_json)
    summary["family_json"] = str(family_json)
    summary["current_code_reread_json"] = str(current_code_reread_json)

    rebuild_completed = run_command(rebuild_command, capture_output=False)
    summary["rebuild_exit_code"] = rebuild_completed.returncode
    summary["rebuild_status"] = "passed" if rebuild_completed.returncode == 0 else "failed"
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if rebuild_completed.returncode != 0:
        raise subprocess.CalledProcessError(rebuild_completed.returncode, rebuild_command)

    pair_report = load_json_object(pair_json)
    family_report = load_json_object(family_json)
    current_code_reread_report = load_json_object(current_code_reread_json)
    frozen_pair_report = (
        load_json_object(frozen_pair_report_json)
        if frozen_pair_report_json is not None
        else None
    )
    summary["evidence_claims"] = build_evidence_claims(
        pair_report,
        family_report,
        current_code_reread_report,
        frozen_pair_report=frozen_pair_report,
    )
    summary.update(build_convenience_summary_fields(summary))
    summary["active_vs_frozen_replay_sensitivity"] = summary["evidence_claims"].get(
        "active_vs_frozen_replay_sensitivity"
    )
    if (
        active_vs_frozen_replay_sensitivity_json is not None
        and isinstance(summary["active_vs_frozen_replay_sensitivity"], dict)
    ):
        write_json_object(
            active_vs_frozen_replay_sensitivity_json,
            summary["active_vs_frozen_replay_sensitivity"],
        )
    if direct_variability_summary_json is not None:
        direct_variability_command = [
            sys.executable,
            str(pathlib.Path(__file__).resolve().parent / "summarize_query_expand_direct_variability.py"),
            *direct_variability_inputs,
            "--json",
            "--write-json",
            str(direct_variability_summary_json),
        ]
        direct_variability_completed = run_command(direct_variability_command, capture_output=True)
        if direct_variability_completed.returncode != 0:
            raise subprocess.CalledProcessError(
                direct_variability_completed.returncode,
                direct_variability_command,
                output=direct_variability_completed.stdout,
                stderr=direct_variability_completed.stderr,
            )
        direct_variability_payload = backfill_direct_variability_payload_metadata(
            json.loads(direct_variability_completed.stdout)
        )
        direct_variability_latest_run_effect = direct_variability_payload.get("latest_run_effect") or {}
        summary["direct_variability_command"] = direct_variability_command
        summary["direct_variability_summary"] = direct_variability_payload
        summary["direct_variability_label_set"] = direct_variability_payload.get("label_set")
        summary["direct_variability_input_report_count"] = direct_variability_payload.get(
            "input_report_count"
        )
        summary["direct_variability_duplicate_report_count"] = direct_variability_payload.get(
            "duplicate_report_count"
        )
        summary["direct_variability_report_source_kinds"] = direct_variability_payload.get(
            "report_source_kinds"
        )
        summary["direct_variability_report_source_kind_counts"] = direct_variability_payload.get(
            "report_source_kind_counts"
        )
        summary["direct_variability_saved_summary_inputs"] = direct_variability_payload.get(
            "saved_summary_inputs"
        )
        summary["direct_variability_saved_summary_input_count"] = direct_variability_payload.get(
            "saved_summary_input_count"
        )
        summary["direct_variability_unique_bundle_label_count"] = direct_variability_payload.get(
            "unique_bundle_label_count"
        )
        summary["direct_variability_bundle_label_counts"] = direct_variability_payload.get(
            "bundle_label_counts"
        )
        summary["direct_variability_repeated_bundle_labels"] = direct_variability_payload.get(
            "repeated_bundle_labels"
        )
        summary["direct_variability_latest_run_report_source_kind"] = direct_variability_payload.get(
            "latest_run_report_source_kind"
        )
        summary["direct_variability_latest_run_source_summary_input"] = direct_variability_payload.get(
            "latest_run_source_summary_input"
        )
        summary["direct_variability_latest_run_source_summary_inputs"] = direct_variability_payload.get(
            "latest_run_source_summary_inputs"
        )
        summary["direct_variability_status"] = direct_variability_payload.get("status")
        summary["direct_variability_run_count"] = direct_variability_payload.get("run_count")
        summary["direct_variability_qmd_default_order_relation"] = direct_variability_payload.get(
            "qmd_default_order_relation"
        )
        summary["direct_variability_smart_query_default_order_relation"] = direct_variability_payload.get(
            "smart_query_default_order_relation"
        )
        summary["direct_variability_exact_match_count"] = direct_variability_payload.get(
            "exact_match_count"
        )
        summary["direct_variability_mismatch_count"] = direct_variability_payload.get(
            "mismatch_count"
        )
        summary["direct_variability_qmd_default_order_variants"] = direct_variability_payload.get(
            "qmd_default_order_variants"
        )
        summary["direct_variability_smart_query_default_order_variants"] = direct_variability_payload.get(
            "smart_query_default_order_variants"
        )
        summary["direct_variability_qmd_default_order_variant_frequencies"] = direct_variability_payload.get(
            "qmd_default_order_variant_frequencies"
        )
        summary["direct_variability_smart_query_default_order_variant_frequencies"] = direct_variability_payload.get(
            "smart_query_default_order_variant_frequencies"
        )
        summary["direct_variability_qmd_replay_order_variants"] = direct_variability_payload.get(
            "qmd_replay_order_variants"
        )
        summary["direct_variability_smart_query_replay_order_variants"] = direct_variability_payload.get(
            "smart_query_replay_order_variants"
        )
        summary["direct_variability_smart_query_replay_lex_only_order_variants"] = direct_variability_payload.get(
            "smart_query_replay_lex_only_order_variants"
        )
        summary["direct_variability_smart_query_replay_vec_only_order_variants"] = direct_variability_payload.get(
            "smart_query_replay_vec_only_order_variants"
        )
        summary["direct_variability_qmd_after_llm_cache_reset_order_variants"] = direct_variability_payload.get(
            "qmd_after_llm_cache_reset_order_variants"
        )
        summary["direct_variability_smart_query_after_llm_cache_reset_order_variants"] = direct_variability_payload.get(
            "smart_query_after_llm_cache_reset_order_variants"
        )
        summary["direct_variability_qmd_expansion_prelude_variants"] = direct_variability_payload.get(
            "qmd_expansion_prelude_variants"
        )
        summary["direct_variability_smart_query_expansion_prelude_variants"] = direct_variability_payload.get(
            "smart_query_expansion_prelude_variants"
        )
        summary["direct_variability_qmd_default_document_pool"] = direct_variability_payload.get(
            "qmd_default_document_pool"
        )
        summary["direct_variability_smart_query_default_document_pool"] = direct_variability_payload.get(
            "smart_query_default_document_pool"
        )
        summary["direct_variability_shared_default_document_pool"] = direct_variability_payload.get(
            "shared_default_document_pool"
        )
        summary["direct_variability_qmd_replay_matches_qmd_default_count"] = direct_variability_payload.get(
            "qmd_replay_matches_qmd_default_count"
        )
        summary[
            "direct_variability_qmd_after_llm_cache_reset_matches_qmd_default_count"
        ] = direct_variability_payload.get("qmd_after_llm_cache_reset_matches_qmd_default_count")
        summary[
            "direct_variability_smart_query_after_llm_cache_reset_matches_qmd_default_count"
        ] = direct_variability_payload.get("smart_query_after_llm_cache_reset_matches_qmd_default_count")
        summary["direct_variability_smart_query_replay_matches_qmd_default_count"] = direct_variability_payload.get(
            "smart_query_replay_matches_qmd_default_count"
        )
        summary[
            "direct_variability_smart_query_replay_lex_only_matches_qmd_default_count"
        ] = direct_variability_payload.get("smart_query_replay_lex_only_matches_qmd_default_count")
        summary[
            "direct_variability_smart_query_replay_vec_only_matches_qmd_default_count"
        ] = direct_variability_payload.get("smart_query_replay_vec_only_matches_qmd_default_count")
        summary["direct_variability_runtime_retarget_posture"] = direct_variability_payload.get(
            "runtime_retarget_posture"
        )
        summary["direct_variability_runtime_retarget_justified"] = direct_variability_payload.get(
            "runtime_retarget_justified"
        )
        summary["direct_variability_safe_to_call_slice_stable"] = direct_variability_payload.get(
            "safe_to_call_slice_stable"
        )
        summary["direct_variability_stable_pool_relation"] = direct_variability_payload.get(
            "qmd_vs_stable_smart_query_default_relation"
        )
        summary["direct_variability_stable_pool_diagnosis"] = (
            (direct_variability_payload.get("qmd_vs_stable_smart_query_default_relation") or {}).get(
                "diagnosis"
            )
        )
        summary["direct_variability_latest_run_effect"] = direct_variability_payload.get(
            "latest_run_effect"
        )
        summary["direct_variability_latest_run_bundle_label"] = direct_variability_payload.get(
            "latest_run_bundle_label",
            direct_variability_latest_run_effect.get("bundle_label"),
        )
        summary["direct_variability_latest_run_default_exact_match"] = direct_variability_payload.get(
            "latest_run_default_exact_match",
            direct_variability_latest_run_effect.get("default_exact_match"),
        )
        summary["direct_variability_latest_run_qmd_order"] = direct_variability_payload.get(
            "latest_run_qmd_order",
            direct_variability_latest_run_effect.get("qmd_order"),
        )
        summary["direct_variability_latest_run_smart_query_order"] = direct_variability_payload.get(
            "latest_run_smart_query_order",
            direct_variability_latest_run_effect.get("smart_query_order"),
        )
        summary["direct_variability_latest_run_qmd_replay_order"] = direct_variability_payload.get(
            "latest_run_qmd_replay_order",
            direct_variability_latest_run_effect.get("qmd_replay_order"),
        )
        summary["direct_variability_latest_run_smart_query_replay_order"] = direct_variability_payload.get(
            "latest_run_smart_query_replay_order",
            direct_variability_latest_run_effect.get("smart_query_replay_order"),
        )
        summary[
            "direct_variability_latest_run_smart_query_replay_lex_only_order"
        ] = direct_variability_payload.get(
            "latest_run_smart_query_replay_lex_only_order",
            direct_variability_latest_run_effect.get("smart_query_replay_lex_only_order"),
        )
        summary[
            "direct_variability_latest_run_smart_query_replay_vec_only_order"
        ] = direct_variability_payload.get(
            "latest_run_smart_query_replay_vec_only_order",
            direct_variability_latest_run_effect.get("smart_query_replay_vec_only_order"),
        )
        summary[
            "direct_variability_latest_run_qmd_after_llm_cache_reset_order"
        ] = direct_variability_payload.get(
            "latest_run_qmd_after_llm_cache_reset_order",
            direct_variability_latest_run_effect.get("qmd_after_llm_cache_reset_order"),
        )
        summary[
            "direct_variability_latest_run_smart_query_after_llm_cache_reset_order"
        ] = direct_variability_payload.get(
            "latest_run_smart_query_after_llm_cache_reset_order",
            direct_variability_latest_run_effect.get("smart_query_after_llm_cache_reset_order"),
        )
        summary["direct_variability_latest_run_qmd_expansion_prelude"] = direct_variability_payload.get(
            "latest_run_qmd_expansion_prelude",
            direct_variability_latest_run_effect.get("qmd_expansion_prelude"),
        )
        summary[
            "direct_variability_latest_run_smart_query_expansion_prelude"
        ] = direct_variability_payload.get(
            "latest_run_smart_query_expansion_prelude",
            direct_variability_latest_run_effect.get("smart_query_expansion_prelude"),
        )
        summary[
            "direct_variability_latest_run_qmd_default_variant_seen_before_latest_run"
        ] = direct_variability_payload.get(
            "latest_run_qmd_default_variant_seen_before_latest_run",
            direct_variability_latest_run_effect.get("qmd_default_variant_seen_before_latest_run"),
        )
        summary[
            "direct_variability_latest_run_smart_query_default_variant_seen_before_latest_run"
        ] = direct_variability_payload.get(
            "latest_run_smart_query_default_variant_seen_before_latest_run",
            direct_variability_latest_run_effect.get(
                "smart_query_default_variant_seen_before_latest_run"
            ),
        )
        summary["direct_variability_latest_run_default_pair_seen_before_latest_run"] = direct_variability_payload.get(
            "latest_run_default_pair_seen_before_latest_run",
            direct_variability_latest_run_effect.get("default_pair_seen_before_latest_run"),
        )
        summary["direct_variability_latest_run_qmd_replay_matches_qmd_default"] = direct_variability_payload.get(
            "latest_run_qmd_replay_matches_qmd_default",
            direct_variability_latest_run_effect.get("qmd_replay_matches_qmd_default"),
        )
        summary[
            "direct_variability_latest_run_qmd_after_llm_cache_reset_matches_qmd_default"
        ] = direct_variability_payload.get(
            "latest_run_qmd_after_llm_cache_reset_matches_qmd_default",
            direct_variability_latest_run_effect.get(
                "qmd_after_llm_cache_reset_matches_qmd_default"
            ),
        )
        summary[
            "direct_variability_latest_run_smart_query_after_llm_cache_reset_matches_qmd_default"
        ] = direct_variability_payload.get(
            "latest_run_smart_query_after_llm_cache_reset_matches_qmd_default",
            direct_variability_latest_run_effect.get(
                "smart_query_after_llm_cache_reset_matches_qmd_default"
            ),
        )
        summary["direct_variability_latest_run_smart_query_replay_matches_qmd_default"] = direct_variability_payload.get(
            "latest_run_smart_query_replay_matches_qmd_default",
            direct_variability_latest_run_effect.get("smart_query_replay_matches_qmd_default"),
        )
        summary[
            "direct_variability_latest_run_smart_query_replay_lex_only_matches_qmd_default"
        ] = direct_variability_payload.get(
            "latest_run_smart_query_replay_lex_only_matches_qmd_default",
            direct_variability_latest_run_effect.get(
                "smart_query_replay_lex_only_matches_qmd_default"
            ),
        )
        summary[
            "direct_variability_latest_run_smart_query_replay_vec_only_matches_qmd_default"
        ] = direct_variability_payload.get(
            "latest_run_smart_query_replay_vec_only_matches_qmd_default",
            direct_variability_latest_run_effect.get(
                "smart_query_replay_vec_only_matches_qmd_default"
            ),
        )
        summary["direct_variability_latest_run_qmd_replay_variant_seen_before_latest_run"] = direct_variability_payload.get(
            "latest_run_qmd_replay_variant_seen_before_latest_run",
            direct_variability_latest_run_effect.get("qmd_replay_variant_seen_before_latest_run"),
        )
        summary[
            "direct_variability_latest_run_qmd_after_llm_cache_reset_variant_seen_before_latest_run"
        ] = direct_variability_payload.get(
            "latest_run_qmd_after_llm_cache_reset_variant_seen_before_latest_run",
            direct_variability_latest_run_effect.get(
                "qmd_after_llm_cache_reset_variant_seen_before_latest_run"
            ),
        )
        summary[
            "direct_variability_latest_run_smart_query_after_llm_cache_reset_variant_seen_before_latest_run"
        ] = direct_variability_payload.get(
            "latest_run_smart_query_after_llm_cache_reset_variant_seen_before_latest_run",
            direct_variability_latest_run_effect.get(
                "smart_query_after_llm_cache_reset_variant_seen_before_latest_run"
            ),
        )
        summary["direct_variability_latest_run_smart_query_replay_variant_seen_before_latest_run"] = direct_variability_payload.get(
            "latest_run_smart_query_replay_variant_seen_before_latest_run",
            direct_variability_latest_run_effect.get(
                "smart_query_replay_variant_seen_before_latest_run"
            ),
        )
        summary[
            "direct_variability_latest_run_smart_query_replay_lex_only_variant_seen_before_latest_run"
        ] = direct_variability_payload.get(
            "latest_run_smart_query_replay_lex_only_variant_seen_before_latest_run",
            direct_variability_latest_run_effect.get(
                "smart_query_replay_lex_only_variant_seen_before_latest_run"
            ),
        )
        summary[
            "direct_variability_latest_run_smart_query_replay_vec_only_variant_seen_before_latest_run"
        ] = direct_variability_payload.get(
            "latest_run_smart_query_replay_vec_only_variant_seen_before_latest_run",
            direct_variability_latest_run_effect.get(
                "smart_query_replay_vec_only_variant_seen_before_latest_run"
            ),
        )
        summary["direct_variability_latest_run_qmd_replay_match_increases_qmd_default_count"] = direct_variability_payload.get(
            "latest_run_qmd_replay_match_increases_qmd_default_count",
            direct_variability_latest_run_effect.get("qmd_replay_match_increases_qmd_default_count"),
        )
        summary[
            "direct_variability_latest_run_qmd_after_llm_cache_reset_match_increases_qmd_default_count"
        ] = direct_variability_payload.get(
            "latest_run_qmd_after_llm_cache_reset_match_increases_qmd_default_count",
            direct_variability_latest_run_effect.get(
                "qmd_after_llm_cache_reset_match_increases_qmd_default_count"
            ),
        )
        summary[
            "direct_variability_latest_run_smart_query_after_llm_cache_reset_match_increases_qmd_default_count"
        ] = direct_variability_payload.get(
            "latest_run_smart_query_after_llm_cache_reset_match_increases_qmd_default_count",
            direct_variability_latest_run_effect.get(
                "smart_query_after_llm_cache_reset_match_increases_qmd_default_count"
            ),
        )
        summary["direct_variability_latest_run_smart_query_replay_match_increases_qmd_default_count"] = direct_variability_payload.get(
            "latest_run_smart_query_replay_match_increases_qmd_default_count",
            direct_variability_latest_run_effect.get(
                "smart_query_replay_match_increases_qmd_default_count"
            ),
        )
        summary[
            "direct_variability_latest_run_smart_query_replay_lex_only_match_increases_qmd_default_count"
        ] = direct_variability_payload.get(
            "latest_run_smart_query_replay_lex_only_match_increases_qmd_default_count",
            direct_variability_latest_run_effect.get(
                "smart_query_replay_lex_only_match_increases_qmd_default_count"
            ),
        )
        summary[
            "direct_variability_latest_run_smart_query_replay_vec_only_match_increases_qmd_default_count"
        ] = direct_variability_payload.get(
            "latest_run_smart_query_replay_vec_only_match_increases_qmd_default_count",
            direct_variability_latest_run_effect.get(
                "smart_query_replay_vec_only_match_increases_qmd_default_count"
            ),
        )
        summary["direct_variability_latest_run_classification"] = direct_variability_payload.get(
            "latest_run_classification",
            direct_variability_latest_run_effect.get("classification"),
        )
        summary["direct_variability_latest_run_discussion_value"] = direct_variability_payload.get(
            "latest_run_discussion_value",
            direct_variability_latest_run_effect.get("discussion_value"),
        )
        summary["direct_variability_report_ordering_strategy"] = direct_variability_payload.get(
            "report_ordering_strategy"
        )
        summary["direct_variability_recommended_next_step"] = direct_variability_payload.get(
            "recommended_next_step"
        )
        summary["direct_variability_summary_text"] = direct_variability_payload.get("summary")
        copy_missing_direct_variability_payload_fields(summary, direct_variability_payload)
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    for report_path in (pair_json, family_json, current_code_reread_json):
        annotate_rebuilt_report(report_path, summary=summary, summary_path=summary_path)

    print(f"live_guard_status={summary['status']}")
    print(f"live_guard_exit_code={summary['exit_code']}")
    print(f"live_guard_bundle_label={bundle_label}")
    print(f"live_guard_stdout={stdout_path}")
    print(f"live_guard_stderr={stderr_path}")
    print(f"live_guard_summary={summary_path}")
    if summary.get("direct_variability_inputs_source") is not None:
        print(f"direct_variability_inputs_source={summary['direct_variability_inputs_source']}")
    if summary.get("direct_variability_summary_json") is not None:
        print(f"direct_variability_summary_json={summary['direct_variability_summary_json']}")
    if summary.get("direct_variability_command") is not None:
        print(
            "direct_variability_command="
            f"{json.dumps(summary['direct_variability_command'], ensure_ascii=False)}"
        )
    if summary.get("direct_variability_label_set") is not None:
        print(
            "direct_variability_label_set="
            f"{json.dumps(summary['direct_variability_label_set'], ensure_ascii=False)}"
        )
    if summary.get("direct_variability_input_report_count") is not None:
        print(
            "direct_variability_input_report_count="
            f"{summary['direct_variability_input_report_count']}"
        )
    if summary.get("direct_variability_duplicate_report_count") is not None:
        print(
            "direct_variability_duplicate_report_count="
            f"{summary['direct_variability_duplicate_report_count']}"
        )
    if summary.get("direct_variability_report_source_kinds") is not None:
        print(
            "direct_variability_report_source_kinds="
            f"{','.join(summary['direct_variability_report_source_kinds'])}"
        )
    if summary.get("direct_variability_report_source_kind_counts") is not None:
        print(
            "direct_variability_report_source_kind_counts="
            f"{json.dumps(summary['direct_variability_report_source_kind_counts'], ensure_ascii=False)}"
        )
    if summary.get("direct_variability_saved_summary_input_count") is not None:
        print(
            "direct_variability_saved_summary_input_count="
            f"{summary['direct_variability_saved_summary_input_count']}"
        )
    if summary.get("direct_variability_saved_summary_inputs"):
        print(
            "direct_variability_saved_summary_inputs="
            f"{json.dumps(summary['direct_variability_saved_summary_inputs'], ensure_ascii=False)}"
        )
    if summary.get("direct_variability_unique_bundle_label_count") is not None:
        print(
            "direct_variability_unique_bundle_label_count="
            f"{summary['direct_variability_unique_bundle_label_count']}"
        )
    if summary.get("direct_variability_bundle_label_counts") is not None:
        print(
            "direct_variability_bundle_label_counts="
            f"{json.dumps(summary['direct_variability_bundle_label_counts'], ensure_ascii=False)}"
        )
    if summary.get("direct_variability_repeated_bundle_labels"):
        print(
            "direct_variability_repeated_bundle_labels="
            f"{json.dumps(summary['direct_variability_repeated_bundle_labels'], ensure_ascii=False)}"
        )
    if summary.get("direct_variability_latest_run_report_source_kind") is not None:
        latest_run_report_source = str(
            summary["direct_variability_latest_run_report_source_kind"]
        )
        latest_run_source_summary_input = summary.get(
            "direct_variability_latest_run_source_summary_input"
        )
        latest_run_source_summary_inputs = summary.get(
            "direct_variability_latest_run_source_summary_inputs"
        ) or []
        if latest_run_source_summary_input:
            latest_run_report_source = (
                f"{latest_run_report_source} via {latest_run_source_summary_input}"
            )
        if latest_run_source_summary_inputs and latest_run_source_summary_inputs != [
            latest_run_source_summary_input
        ]:
            latest_run_report_source = (
                f"{latest_run_report_source} saved-summary-inputs="
                f"{json.dumps(latest_run_source_summary_inputs, ensure_ascii=False)}"
            )
        print(
            "direct_variability_latest_run_report_source="
            f"{latest_run_report_source}"
        )
    if summary.get("direct_variability_status") is not None:
        print(f"direct_variability_status={summary['direct_variability_status']}")
    if summary.get("direct_variability_run_count") is not None:
        print(f"direct_variability_run_count={summary['direct_variability_run_count']}")
    if summary.get("direct_variability_qmd_default_order_relation") is not None:
        print(
            "direct_variability_qmd_default_order_relation="
            f"{summary['direct_variability_qmd_default_order_relation']}"
        )
    if summary.get("direct_variability_smart_query_default_order_relation") is not None:
        print(
            "direct_variability_smart_query_default_order_relation="
            f"{summary['direct_variability_smart_query_default_order_relation']}"
        )
    if summary.get("direct_variability_exact_match_count") is not None:
        print(
            "direct_variability_exact_match_count="
            f"{summary['direct_variability_exact_match_count']}"
        )
    if summary.get("direct_variability_mismatch_count") is not None:
        print(
            "direct_variability_mismatch_count="
            f"{summary['direct_variability_mismatch_count']}"
        )
    if summary.get("direct_variability_qmd_default_order_variants") is not None:
        print(
            "direct_variability_qmd_default_order_variants="
            f"{json.dumps(summary['direct_variability_qmd_default_order_variants'], ensure_ascii=False)}"
        )
    if summary.get("direct_variability_smart_query_default_order_variants") is not None:
        print(
            "direct_variability_smart_query_default_order_variants="
            f"{json.dumps(summary['direct_variability_smart_query_default_order_variants'], ensure_ascii=False)}"
        )
    if summary.get("direct_variability_qmd_default_order_variant_frequencies") is not None:
        print(
            "direct_variability_qmd_default_order_variant_frequencies="
            f"{json.dumps(summary['direct_variability_qmd_default_order_variant_frequencies'], ensure_ascii=False)}"
        )
    if summary.get("direct_variability_smart_query_default_order_variant_frequencies") is not None:
        print(
            "direct_variability_smart_query_default_order_variant_frequencies="
            f"{json.dumps(summary['direct_variability_smart_query_default_order_variant_frequencies'], ensure_ascii=False)}"
        )
    if summary.get("direct_variability_qmd_replay_order_variants") is not None:
        print(
            "direct_variability_qmd_replay_order_variants="
            f"{json.dumps(summary['direct_variability_qmd_replay_order_variants'], ensure_ascii=False)}"
        )
    if summary.get("direct_variability_smart_query_replay_order_variants") is not None:
        print(
            "direct_variability_smart_query_replay_order_variants="
            f"{json.dumps(summary['direct_variability_smart_query_replay_order_variants'], ensure_ascii=False)}"
        )
    if summary.get("direct_variability_smart_query_replay_lex_only_order_variants") is not None:
        print(
            "direct_variability_smart_query_replay_lex_only_order_variants="
            f"{json.dumps(summary['direct_variability_smart_query_replay_lex_only_order_variants'], ensure_ascii=False)}"
        )
    if summary.get("direct_variability_smart_query_replay_vec_only_order_variants") is not None:
        print(
            "direct_variability_smart_query_replay_vec_only_order_variants="
            f"{json.dumps(summary['direct_variability_smart_query_replay_vec_only_order_variants'], ensure_ascii=False)}"
        )
    if summary.get("direct_variability_qmd_after_llm_cache_reset_order_variants") is not None:
        print(
            "direct_variability_qmd_after_llm_cache_reset_order_variants="
            f"{json.dumps(summary['direct_variability_qmd_after_llm_cache_reset_order_variants'], ensure_ascii=False)}"
        )
    if summary.get("direct_variability_smart_query_after_llm_cache_reset_order_variants") is not None:
        print(
            "direct_variability_smart_query_after_llm_cache_reset_order_variants="
            f"{json.dumps(summary['direct_variability_smart_query_after_llm_cache_reset_order_variants'], ensure_ascii=False)}"
        )
    if summary.get("direct_variability_qmd_expansion_prelude_variants") is not None:
        print(
            "direct_variability_qmd_expansion_prelude_variants="
            f"{json.dumps(summary['direct_variability_qmd_expansion_prelude_variants'], ensure_ascii=False)}"
        )
    if summary.get("direct_variability_smart_query_expansion_prelude_variants") is not None:
        print(
            "direct_variability_smart_query_expansion_prelude_variants="
            f"{json.dumps(summary['direct_variability_smart_query_expansion_prelude_variants'], ensure_ascii=False)}"
        )
    if summary.get("direct_variability_qmd_default_document_pool") is not None:
        print(
            "direct_variability_qmd_default_document_pool="
            f"{','.join(summary['direct_variability_qmd_default_document_pool'])}"
        )
    if summary.get("direct_variability_smart_query_default_document_pool") is not None:
        print(
            "direct_variability_smart_query_default_document_pool="
            f"{','.join(summary['direct_variability_smart_query_default_document_pool'])}"
        )
    if summary.get("direct_variability_shared_default_document_pool") is not None:
        print(
            "direct_variability_shared_default_document_pool="
            f"{','.join(summary['direct_variability_shared_default_document_pool'])}"
        )
    if summary.get("direct_variability_qmd_replay_matches_qmd_default_count") is not None:
        print(
            "direct_variability_qmd_replay_matches_qmd_default_count="
            f"{summary['direct_variability_qmd_replay_matches_qmd_default_count']}"
        )
    if summary.get("direct_variability_qmd_after_llm_cache_reset_matches_qmd_default_count") is not None:
        print(
            "direct_variability_qmd_after_llm_cache_reset_matches_qmd_default_count="
            f"{summary['direct_variability_qmd_after_llm_cache_reset_matches_qmd_default_count']}"
        )
    if summary.get("direct_variability_smart_query_after_llm_cache_reset_matches_qmd_default_count") is not None:
        print(
            "direct_variability_smart_query_after_llm_cache_reset_matches_qmd_default_count="
            f"{summary['direct_variability_smart_query_after_llm_cache_reset_matches_qmd_default_count']}"
        )
    if summary.get("direct_variability_smart_query_replay_matches_qmd_default_count") is not None:
        print(
            "direct_variability_smart_query_replay_matches_qmd_default_count="
            f"{summary['direct_variability_smart_query_replay_matches_qmd_default_count']}"
        )
    if summary.get("direct_variability_smart_query_replay_lex_only_matches_qmd_default_count") is not None:
        print(
            "direct_variability_smart_query_replay_lex_only_matches_qmd_default_count="
            f"{summary['direct_variability_smart_query_replay_lex_only_matches_qmd_default_count']}"
        )
    if summary.get("direct_variability_smart_query_replay_vec_only_matches_qmd_default_count") is not None:
        print(
            "direct_variability_smart_query_replay_vec_only_matches_qmd_default_count="
            f"{summary['direct_variability_smart_query_replay_vec_only_matches_qmd_default_count']}"
        )
    if summary.get("direct_variability_runtime_retarget_posture") is not None:
        print(
            "direct_variability_runtime_retarget_posture="
            f"{summary['direct_variability_runtime_retarget_posture']}"
        )
    if summary.get("direct_variability_runtime_retarget_justified") is not None:
        print(
            "direct_variability_runtime_retarget_justified="
            f"{summary['direct_variability_runtime_retarget_justified']}"
        )
    if summary.get("direct_variability_safe_to_call_slice_stable") is not None:
        print(
            "direct_variability_safe_to_call_slice_stable="
            f"{summary['direct_variability_safe_to_call_slice_stable']}"
        )
    if summary.get("direct_variability_stable_pool_diagnosis") is not None:
        print(
            "direct_variability_stable_pool_diagnosis="
            f"{summary['direct_variability_stable_pool_diagnosis']}"
        )
    if summary.get("direct_variability_report_ordering_strategy") is not None:
        print(
            "direct_variability_report_ordering_strategy="
            f"{summary['direct_variability_report_ordering_strategy']}"
        )
    if summary.get("direct_variability_latest_run_bundle_label") is not None:
        print(
            "direct_variability_latest_run_bundle_label="
            f"{summary['direct_variability_latest_run_bundle_label']}"
        )
    if summary.get("direct_variability_latest_run_default_exact_match") is not None:
        print(
            "direct_variability_latest_run_default_exact_match="
            f"{summary['direct_variability_latest_run_default_exact_match']}"
        )
    if summary.get("direct_variability_latest_run_qmd_order") is not None:
        print(
            "direct_variability_latest_run_qmd_order="
            f"{','.join(summary['direct_variability_latest_run_qmd_order'])}"
        )
    if summary.get("direct_variability_latest_run_smart_query_order") is not None:
        print(
            "direct_variability_latest_run_smart_query_order="
            f"{','.join(summary['direct_variability_latest_run_smart_query_order'])}"
        )
    if summary.get("direct_variability_latest_run_qmd_replay_order") is not None:
        print(
            "direct_variability_latest_run_qmd_replay_order="
            f"{','.join(summary['direct_variability_latest_run_qmd_replay_order'])}"
        )
    if summary.get("direct_variability_latest_run_smart_query_replay_order") is not None:
        print(
            "direct_variability_latest_run_smart_query_replay_order="
            f"{','.join(summary['direct_variability_latest_run_smart_query_replay_order'])}"
        )
    if summary.get("direct_variability_latest_run_smart_query_replay_lex_only_order") is not None:
        print(
            "direct_variability_latest_run_smart_query_replay_lex_only_order="
            f"{','.join(summary['direct_variability_latest_run_smart_query_replay_lex_only_order'])}"
        )
    if summary.get("direct_variability_latest_run_smart_query_replay_vec_only_order") is not None:
        print(
            "direct_variability_latest_run_smart_query_replay_vec_only_order="
            f"{','.join(summary['direct_variability_latest_run_smart_query_replay_vec_only_order'])}"
        )
    if summary.get("direct_variability_latest_run_qmd_after_llm_cache_reset_order") is not None:
        print(
            "direct_variability_latest_run_qmd_after_llm_cache_reset_order="
            f"{','.join(summary['direct_variability_latest_run_qmd_after_llm_cache_reset_order'])}"
        )
    if summary.get("direct_variability_latest_run_smart_query_after_llm_cache_reset_order") is not None:
        print(
            "direct_variability_latest_run_smart_query_after_llm_cache_reset_order="
            f"{','.join(summary['direct_variability_latest_run_smart_query_after_llm_cache_reset_order'])}"
        )
    if summary.get("direct_variability_latest_run_qmd_expansion_prelude") is not None:
        print(
            "direct_variability_latest_run_qmd_expansion_prelude="
            f"{json.dumps(summary['direct_variability_latest_run_qmd_expansion_prelude'], ensure_ascii=False)}"
        )
    if summary.get("direct_variability_latest_run_smart_query_expansion_prelude") is not None:
        print(
            "direct_variability_latest_run_smart_query_expansion_prelude="
            f"{json.dumps(summary['direct_variability_latest_run_smart_query_expansion_prelude'], ensure_ascii=False)}"
        )
    if summary.get("direct_variability_latest_run_qmd_default_variant_seen_before_latest_run") is not None:
        print(
            "direct_variability_latest_run_qmd_default_variant_seen_before_latest_run="
            f"{summary['direct_variability_latest_run_qmd_default_variant_seen_before_latest_run']}"
        )
    if summary.get(
        "direct_variability_latest_run_smart_query_default_variant_seen_before_latest_run"
    ) is not None:
        print(
            "direct_variability_latest_run_smart_query_default_variant_seen_before_latest_run="
            f"{summary['direct_variability_latest_run_smart_query_default_variant_seen_before_latest_run']}"
        )
    if summary.get("direct_variability_latest_run_default_pair_seen_before_latest_run") is not None:
        print(
            "direct_variability_latest_run_default_pair_seen_before_latest_run="
            f"{summary['direct_variability_latest_run_default_pair_seen_before_latest_run']}"
        )
    if summary.get("direct_variability_latest_run_qmd_replay_matches_qmd_default") is not None:
        print(
            "direct_variability_latest_run_qmd_replay_matches_qmd_default="
            f"{summary['direct_variability_latest_run_qmd_replay_matches_qmd_default']}"
        )
    if summary.get("direct_variability_latest_run_qmd_after_llm_cache_reset_matches_qmd_default") is not None:
        print(
            "direct_variability_latest_run_qmd_after_llm_cache_reset_matches_qmd_default="
            f"{summary['direct_variability_latest_run_qmd_after_llm_cache_reset_matches_qmd_default']}"
        )
    if summary.get("direct_variability_latest_run_smart_query_after_llm_cache_reset_matches_qmd_default") is not None:
        print(
            "direct_variability_latest_run_smart_query_after_llm_cache_reset_matches_qmd_default="
            f"{summary['direct_variability_latest_run_smart_query_after_llm_cache_reset_matches_qmd_default']}"
        )
    if summary.get("direct_variability_latest_run_smart_query_replay_matches_qmd_default") is not None:
        print(
            "direct_variability_latest_run_smart_query_replay_matches_qmd_default="
            f"{summary['direct_variability_latest_run_smart_query_replay_matches_qmd_default']}"
        )
    if summary.get("direct_variability_latest_run_smart_query_replay_lex_only_matches_qmd_default") is not None:
        print(
            "direct_variability_latest_run_smart_query_replay_lex_only_matches_qmd_default="
            f"{summary['direct_variability_latest_run_smart_query_replay_lex_only_matches_qmd_default']}"
        )
    if summary.get("direct_variability_latest_run_smart_query_replay_vec_only_matches_qmd_default") is not None:
        print(
            "direct_variability_latest_run_smart_query_replay_vec_only_matches_qmd_default="
            f"{summary['direct_variability_latest_run_smart_query_replay_vec_only_matches_qmd_default']}"
        )
    if summary.get("direct_variability_latest_run_qmd_replay_variant_seen_before_latest_run") is not None:
        print(
            "direct_variability_latest_run_qmd_replay_variant_seen_before_latest_run="
            f"{summary['direct_variability_latest_run_qmd_replay_variant_seen_before_latest_run']}"
        )
    if summary.get("direct_variability_latest_run_qmd_after_llm_cache_reset_variant_seen_before_latest_run") is not None:
        print(
            "direct_variability_latest_run_qmd_after_llm_cache_reset_variant_seen_before_latest_run="
            f"{summary['direct_variability_latest_run_qmd_after_llm_cache_reset_variant_seen_before_latest_run']}"
        )
    if summary.get("direct_variability_latest_run_smart_query_after_llm_cache_reset_variant_seen_before_latest_run") is not None:
        print(
            "direct_variability_latest_run_smart_query_after_llm_cache_reset_variant_seen_before_latest_run="
            f"{summary['direct_variability_latest_run_smart_query_after_llm_cache_reset_variant_seen_before_latest_run']}"
        )
    if summary.get("direct_variability_latest_run_smart_query_replay_variant_seen_before_latest_run") is not None:
        print(
            "direct_variability_latest_run_smart_query_replay_variant_seen_before_latest_run="
            f"{summary['direct_variability_latest_run_smart_query_replay_variant_seen_before_latest_run']}"
        )
    if summary.get("direct_variability_latest_run_smart_query_replay_lex_only_variant_seen_before_latest_run") is not None:
        print(
            "direct_variability_latest_run_smart_query_replay_lex_only_variant_seen_before_latest_run="
            f"{summary['direct_variability_latest_run_smart_query_replay_lex_only_variant_seen_before_latest_run']}"
        )
    if summary.get("direct_variability_latest_run_smart_query_replay_vec_only_variant_seen_before_latest_run") is not None:
        print(
            "direct_variability_latest_run_smart_query_replay_vec_only_variant_seen_before_latest_run="
            f"{summary['direct_variability_latest_run_smart_query_replay_vec_only_variant_seen_before_latest_run']}"
        )
    if summary.get("direct_variability_latest_run_qmd_replay_match_increases_qmd_default_count") is not None:
        print(
            "direct_variability_latest_run_qmd_replay_match_increases_qmd_default_count="
            f"{summary['direct_variability_latest_run_qmd_replay_match_increases_qmd_default_count']}"
        )
    if summary.get("direct_variability_latest_run_qmd_after_llm_cache_reset_match_increases_qmd_default_count") is not None:
        print(
            "direct_variability_latest_run_qmd_after_llm_cache_reset_match_increases_qmd_default_count="
            f"{summary['direct_variability_latest_run_qmd_after_llm_cache_reset_match_increases_qmd_default_count']}"
        )
    if summary.get("direct_variability_latest_run_smart_query_after_llm_cache_reset_match_increases_qmd_default_count") is not None:
        print(
            "direct_variability_latest_run_smart_query_after_llm_cache_reset_match_increases_qmd_default_count="
            f"{summary['direct_variability_latest_run_smart_query_after_llm_cache_reset_match_increases_qmd_default_count']}"
        )
    if summary.get("direct_variability_latest_run_smart_query_replay_match_increases_qmd_default_count") is not None:
        print(
            "direct_variability_latest_run_smart_query_replay_match_increases_qmd_default_count="
            f"{summary['direct_variability_latest_run_smart_query_replay_match_increases_qmd_default_count']}"
        )
    if summary.get("direct_variability_latest_run_smart_query_replay_lex_only_match_increases_qmd_default_count") is not None:
        print(
            "direct_variability_latest_run_smart_query_replay_lex_only_match_increases_qmd_default_count="
            f"{summary['direct_variability_latest_run_smart_query_replay_lex_only_match_increases_qmd_default_count']}"
        )
    if summary.get("direct_variability_latest_run_smart_query_replay_vec_only_match_increases_qmd_default_count") is not None:
        print(
            "direct_variability_latest_run_smart_query_replay_vec_only_match_increases_qmd_default_count="
            f"{summary['direct_variability_latest_run_smart_query_replay_vec_only_match_increases_qmd_default_count']}"
        )
    if summary.get("direct_variability_latest_run_classification") is not None:
        print(
            "direct_variability_latest_run_classification="
            f"{summary['direct_variability_latest_run_classification']}"
        )
    if summary.get("direct_variability_latest_run_discussion_value") is not None:
        print(
            "direct_variability_latest_run_discussion_value="
            f"{summary['direct_variability_latest_run_discussion_value']}"
        )
    if summary.get("direct_variability_recommended_next_step") is not None:
        print(
            "direct_variability_recommended_next_step="
            f"{summary['direct_variability_recommended_next_step']}"
        )
    if summary.get("direct_variability_summary_text") is not None:
        print(
            "direct_variability_summary_text="
            f"{summary['direct_variability_summary_text']}"
        )
    print(
        "restored_prior_family_recovery_step_count="
        f"{summary['restored_prior_family_recovery_step_count']}"
    )
    print(
        "newest_local_pair_claim_status="
        f"{summary['evidence_claims']['newest_local_pair']['status']}"
    )
    print(
        "authoritative_family_claim="
        f"{summary['evidence_claims']['authoritative_family']['continuity_status']}"
        "/"
        f"{summary['evidence_claims']['authoritative_family']['freeze_gate_status']}"
        "/"
        f"{summary['evidence_claims']['authoritative_family']['status']}"
        "/"
        f"{summary['evidence_claims']['authoritative_family']['prior_family_report_reference_status']}"
    )
    print(
        "matching_current_code_reread_claim="
        f"{summary['evidence_claims']['matching_current_code_reread']['continuity_status']}"
        "/"
        f"{summary['evidence_claims']['matching_current_code_reread']['freeze_gate_status']}"
        "/"
        f"{summary['evidence_claims']['matching_current_code_reread']['status']}"
        "/"
        f"{summary['evidence_claims']['matching_current_code_reread']['prior_family_report_reference_status']}"
    )
    if summary.get("active_vs_frozen_replay_sensitivity_status"):
        print(
            "active_vs_frozen_replay_sensitivity_json="
            f"{summary.get('active_vs_frozen_replay_sensitivity_json') or ''}"
        )
        print(
            "active_vs_frozen_replay_sensitivity_status="
            f"{summary['active_vs_frozen_replay_sensitivity_status']}"
        )
        print(
            "active_vs_frozen_replay_sensitivity_qmd_replay_relation="
            f"{summary['active_vs_frozen_replay_sensitivity_qmd_replay_relation']}"
        )
        print(
            "active_vs_frozen_replay_sensitivity_smart_query_replay_relation="
            f"{summary['active_vs_frozen_replay_sensitivity_smart_query_replay_relation']}"
        )
        print(
            "active_vs_frozen_replay_sensitivity_summary="
            f"{summary['active_vs_frozen_replay_sensitivity_summary']}"
        )
    print(
        "newest_local_pair_open_buckets="
        f"{','.join(summary['evidence_claims']['newest_local_pair']['local_open_bucket_keys'])}"
    )
    print(
        "newest_local_pair_local_default_alignment="
        f"{summary['evidence_claims']['newest_local_pair']['local_default_alignment_status']}"
    )
    print(
        "newest_local_pair_local_replay_alignment="
        f"{summary['evidence_claims']['newest_local_pair']['local_replay_alignment_status']}"
    )
    print(
        "newest_local_pair_qmd_default_replay_relation="
        f"{summary['evidence_claims']['newest_local_pair']['qmd_default_replay_relation_status']}"
    )
    print(
        "newest_local_pair_local_qmd_internal_buckets="
        f"{','.join(summary['evidence_claims']['newest_local_pair']['local_qmd_internal_bucket_keys'])}"
    )
    print(
        "newest_local_pair_query_document_source="
        f"{summary['evidence_claims']['newest_local_pair'].get('query_document_source') or ''}"
    )
    print(
        "newest_local_pair_query_shape_summary="
        f"{summary['evidence_claims']['newest_local_pair']['query_shape_summary']}"
    )
    print(
        "after_reset_row_relation="
        f"{summary['evidence_claims']['newest_local_pair']['after_reset_row_relation']}"
    )
    print(
        "after_reset_row_relation_summary="
        f"{summary['evidence_claims']['newest_local_pair']['after_reset_row_relation_summary']}"
    )
    print(
        "after_reset_matching_smart_query_rows="
        f"{','.join(summary['evidence_claims']['newest_local_pair']['after_reset_matching_smart_query_rows'])}"
    )
    print(
        "after_reset_qmd_row_relation="
        f"{summary['evidence_claims']['newest_local_pair']['after_reset_qmd_row_relation']}"
    )
    print(
        "after_reset_qmd_row_relation_summary="
        f"{summary['evidence_claims']['newest_local_pair']['after_reset_qmd_row_relation_summary']}"
    )
    print(
        "after_reset_matching_qmd_rows="
        f"{','.join(summary['evidence_claims']['newest_local_pair']['after_reset_matching_qmd_rows'])}"
    )
    print(
        "after_reset_vs_smart_query_default="
        f"{summary['evidence_claims']['newest_local_pair']['after_reset_vs_smart_query_default_first_divergence']}"
    )
    print(
        "after_reset_vs_smart_query_replay="
        f"{summary['evidence_claims']['newest_local_pair']['after_reset_vs_smart_query_replay_first_divergence']}"
    )
    print(
        "after_reset_vs_qmd_default="
        f"{summary['evidence_claims']['newest_local_pair']['after_reset_vs_qmd_default_first_divergence']}"
    )
    print(
        "after_reset_vs_qmd_replay="
        f"{summary['evidence_claims']['newest_local_pair']['after_reset_vs_qmd_replay_first_divergence']}"
    )
    print(
        "authoritative_family_carried_drift_buckets="
        f"{','.join(summary['evidence_claims']['authoritative_family']['carried_drift_bucket_keys'])}"
    )
    print(
        "authoritative_family_bundle_count_contract_review_status="
        f"{summary['evidence_claims']['authoritative_family']['bundle_count_contract_review_status']}"
    )
    print(
        "authoritative_family_bundle_count_contract_review_summary="
        f"{summary['evidence_claims']['authoritative_family']['bundle_count_contract_review_summary']}"
    )
    print(
        "authoritative_family_pending_explicit_review_bundle_count_drift_lines="
        f"{' || '.join(summary['evidence_claims']['authoritative_family']['pending_explicit_review_bundle_count_drift_lines'])}"
    )
    print(
        "matching_current_code_reread_bundle_count_contract_review_status="
        f"{summary['evidence_claims']['matching_current_code_reread']['bundle_count_contract_review_status']}"
    )
    print(
        "matching_current_code_reread_bundle_count_contract_review_summary="
        f"{summary['evidence_claims']['matching_current_code_reread']['bundle_count_contract_review_summary']}"
    )
    print(
        "matching_current_code_reread_pending_explicit_review_bundle_count_drift_lines="
        f"{' || '.join(summary['evidence_claims']['matching_current_code_reread']['pending_explicit_review_bundle_count_drift_lines'])}"
    )
    print(
        "authoritative_family_runtime_only_blockers="
        f"{','.join(summary['evidence_claims']['authoritative_family']['runtime_only_blocking_bucket_keys'])}"
    )
    print(
        "authoritative_family_active_latest_local_red_anchor_relation="
        f"{summary['authoritative_family_active_latest_local_red_anchor_relation_status']}"
    )
    print(
        "authoritative_family_newest_emitted_vs_active_red_anchor_status="
        f"{summary['authoritative_family_newest_emitted_vs_active_red_anchor_status']}"
    )
    print(
        "authoritative_family_newest_emitted_transition_current_relation="
        f"{summary['authoritative_family_newest_emitted_split_bundle_transition_current_relation_status']}"
    )
    print(
        "authoritative_family_newest_emitted_vs_active_red_anchor_summary="
        f"{summary['authoritative_family_newest_emitted_vs_active_red_anchor_summary']}"
    )
    print(
        "authoritative_family_newest_emitted_query_document_source="
        f"{summary.get('authoritative_family_newest_emitted_split_bundle_query_document_source') or ''}"
    )
    print(
        "authoritative_family_newest_emitted_local_default_alignment="
        f"{summary.get('authoritative_family_newest_emitted_split_bundle_local_default_alignment_status') or ''}"
    )
    print(
        "authoritative_family_newest_emitted_local_replay_alignment="
        f"{summary.get('authoritative_family_newest_emitted_split_bundle_local_replay_alignment_status') or ''}"
    )
    print(
        "authoritative_family_newest_emitted_qmd_default_replay_relation="
        f"{summary.get('authoritative_family_newest_emitted_split_bundle_qmd_default_replay_relation_status') or ''}"
    )
    print(
        "authoritative_family_newest_emitted_after_reset_row_relation="
        f"{summary.get('authoritative_family_newest_emitted_split_bundle_after_reset_row_relation') or ''}"
    )
    print(
        "authoritative_family_newest_emitted_after_reset_row_relation_summary="
        f"{summary.get('authoritative_family_newest_emitted_split_bundle_after_reset_row_relation_summary') or ''}"
    )
    print(
        "authoritative_family_newest_emitted_after_reset_qmd_row_relation="
        f"{summary.get('authoritative_family_newest_emitted_split_bundle_after_reset_qmd_row_relation') or ''}"
    )
    print(
        "authoritative_family_newest_emitted_after_reset_qmd_row_relation_summary="
        f"{summary.get('authoritative_family_newest_emitted_split_bundle_after_reset_qmd_row_relation_summary') or ''}"
    )
    print(
        "authoritative_family_newest_emitted_query_shape_summary="
        f"{summary.get('authoritative_family_newest_emitted_split_bundle_query_shape_summary') or ''}"
    )
    print(
        "authoritative_family_active_latest_local_red_anchor_summary="
        f"{summary['authoritative_family_active_latest_local_red_anchor_summary']}"
    )
    print(
        "matching_current_code_reread_active_latest_local_red_anchor_relation="
        f"{summary['matching_current_code_reread_active_latest_local_red_anchor_relation_status']}"
    )
    print(
        "matching_current_code_reread_newest_emitted_vs_active_red_anchor_status="
        f"{summary['matching_current_code_reread_newest_emitted_vs_active_red_anchor_status']}"
    )
    print(
        "matching_current_code_reread_newest_emitted_transition_current_relation="
        f"{summary['matching_current_code_reread_newest_emitted_split_bundle_transition_current_relation_status']}"
    )
    print(
        "matching_current_code_reread_newest_emitted_vs_active_red_anchor_summary="
        f"{summary['matching_current_code_reread_newest_emitted_vs_active_red_anchor_summary']}"
    )
    print(
        "matching_current_code_reread_newest_emitted_query_document_source="
        f"{summary.get('matching_current_code_reread_newest_emitted_split_bundle_query_document_source') or ''}"
    )
    print(
        "matching_current_code_reread_newest_emitted_local_default_alignment="
        f"{summary.get('matching_current_code_reread_newest_emitted_split_bundle_local_default_alignment_status') or ''}"
    )
    print(
        "matching_current_code_reread_newest_emitted_local_replay_alignment="
        f"{summary.get('matching_current_code_reread_newest_emitted_split_bundle_local_replay_alignment_status') or ''}"
    )
    print(
        "matching_current_code_reread_newest_emitted_qmd_default_replay_relation="
        f"{summary.get('matching_current_code_reread_newest_emitted_split_bundle_qmd_default_replay_relation_status') or ''}"
    )
    print(
        "matching_current_code_reread_newest_emitted_after_reset_row_relation="
        f"{summary.get('matching_current_code_reread_newest_emitted_split_bundle_after_reset_row_relation') or ''}"
    )
    print(
        "matching_current_code_reread_newest_emitted_after_reset_row_relation_summary="
        f"{summary.get('matching_current_code_reread_newest_emitted_split_bundle_after_reset_row_relation_summary') or ''}"
    )
    print(
        "matching_current_code_reread_newest_emitted_after_reset_qmd_row_relation="
        f"{summary.get('matching_current_code_reread_newest_emitted_split_bundle_after_reset_qmd_row_relation') or ''}"
    )
    print(
        "matching_current_code_reread_newest_emitted_after_reset_qmd_row_relation_summary="
        f"{summary.get('matching_current_code_reread_newest_emitted_split_bundle_after_reset_qmd_row_relation_summary') or ''}"
    )
    print(
        "matching_current_code_reread_newest_emitted_query_shape_summary="
        f"{summary.get('matching_current_code_reread_newest_emitted_split_bundle_query_shape_summary') or ''}"
    )
    print(
        "matching_current_code_reread_active_latest_local_red_anchor_summary="
        f"{summary['matching_current_code_reread_active_latest_local_red_anchor_summary']}"
    )
    print(
        "latest_local_anchor_freeze_vs_runtime_relation_summary="
        f"{summary['latest_local_anchor_freeze_vs_runtime_relation_summary']}"
    )
    print(
        "current_code_honesty_delta_status="
        f"{summary['evidence_claims']['current_code_honesty_delta']['status']}"
    )
    print(
        "shared_runtime_only_blockers="
        f"{','.join(summary['evidence_claims']['current_code_honesty_delta']['shared_runtime_only_blocking_bucket_keys'])}"
    )
    print(
        "current_code_only_runtime_only_blockers="
        f"{','.join(summary['evidence_claims']['current_code_honesty_delta']['current_code_only_runtime_only_blocking_bucket_keys'])}"
    )
    print(
        "authoritative_only_runtime_only_blockers="
        f"{','.join(summary['evidence_claims']['current_code_honesty_delta']['authoritative_only_runtime_only_blocking_bucket_keys'])}"
    )
    print(
        "authoritative_carried_but_current_code_runtime_only="
        f"{','.join(summary['evidence_claims']['current_code_honesty_delta']['authoritative_carried_but_current_code_runtime_only_bucket_keys'])}"
    )

    if args.propagate_live_guard_failure and completed.returncode != 0:
        return completed.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
