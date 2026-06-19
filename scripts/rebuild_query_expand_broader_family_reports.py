#!/usr/bin/env python3
import argparse
import json
import pathlib
import shutil
import subprocess
import sys
from typing import Any, Sequence


DEFAULT_MAINTAINED_REPORT_DIR = pathlib.Path(
    "target/probe-artifacts/query-expand-broader/20260424T065009Z-67964"
)
DEFAULT_SPLIT_ROOT = pathlib.Path("target/probe-artifacts/query-expand-side-by-side")
DEFAULT_RERUN_ARCHIVED_HELPER = pathlib.Path(
    "scripts/rerun_archived_query_expand_split_bundle.py"
)
DEFAULT_SMART_QUERY_BIN = pathlib.Path("target/debug/smart-query")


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


def build_archived_refresh_paths(
    output_prefix: pathlib.Path,
    bundle_label: str,
) -> tuple[pathlib.Path, pathlib.Path]:
    prefix = output_prefix.expanduser()
    parent = prefix.parent
    stem = prefix.name
    refreshed_bundle_dir = parent / f"{stem}-archived-current-rerun" / bundle_label
    overlay_split_root = parent / f"{stem}-archived-current-rerun-overlay"
    return refreshed_bundle_dir, overlay_split_root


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


def remove_path(path: pathlib.Path) -> None:
    if not path.exists() and not path.is_symlink():
        return
    if path.is_symlink() or path.is_file():
        path.unlink()
        return
    shutil.rmtree(path)


def create_split_root_overlay(
    split_root: pathlib.Path,
    refreshed_bundle_dir: pathlib.Path,
    overlay_split_root: pathlib.Path,
) -> pathlib.Path:
    bundle_label = refreshed_bundle_dir.name
    remove_path(overlay_split_root)
    overlay_split_root.mkdir(parents=True, exist_ok=True)

    bundle_replaced = False
    for child in sorted(split_root.iterdir()):
        if not child.is_dir():
            continue
        link_path = overlay_split_root / child.name
        target = refreshed_bundle_dir if child.name == bundle_label else child.resolve()
        link_path.symlink_to(target, target_is_directory=True)
        if child.name == bundle_label:
            bundle_replaced = True

    if not bundle_replaced:
        raise FileNotFoundError(
            f"anchor bundle label '{bundle_label}' was not present under split root {split_root}"
        )

    return overlay_split_root.resolve()


def prepare_archived_anchor_bundle_refresh(
    *,
    bundle_dir: pathlib.Path,
    split_root: pathlib.Path,
    output_prefix: pathlib.Path,
    rerun_archived_helper: pathlib.Path,
    smart_query_bin: pathlib.Path,
) -> tuple[pathlib.Path, pathlib.Path, dict[str, Any]]:
    refreshed_bundle_dir, overlay_split_root = build_archived_refresh_paths(
        output_prefix,
        bundle_dir.name,
    )
    rerun_command = [
        sys.executable,
        str(rerun_archived_helper),
        str(bundle_dir),
        "--output-bundle-dir",
        str(refreshed_bundle_dir),
        "--smart-query-bin",
        str(smart_query_bin),
        "--force",
    ]
    run_command(rerun_command)
    effective_bundle_dir = refreshed_bundle_dir.resolve()
    effective_split_root = create_split_root_overlay(
        split_root,
        effective_bundle_dir,
        overlay_split_root,
    )
    metadata = {
        "archived_anchor_bundle_refresh_requested": True,
        "archived_anchor_bundle_refresh_source_bundle_dir": str(bundle_dir),
        "archived_anchor_bundle_refresh_output_bundle_dir": str(effective_bundle_dir),
        "archived_anchor_bundle_refresh_overlay_split_root": str(effective_split_root),
        "archived_anchor_bundle_refresh_command": rerun_command,
    }
    return effective_bundle_dir, effective_split_root, metadata


def load_direct_variability_metadata(prior_family_report_json: pathlib.Path) -> dict[str, Any]:
    payload = json.loads(prior_family_report_json.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object in {prior_family_report_json}")
    return {
        key: value
        for key, value in payload.items()
        if key.startswith("direct_variability_")
    }


DIRECT_VARIABILITY_STDOUT_EXCLUDED_KEYS = {
    "direct_variability_latest_run_report_source_kind",
    "direct_variability_latest_run_source_summary_input",
    "direct_variability_latest_run_source_summary_inputs",
    "direct_variability_summary",
}


def format_direct_variability_stdout_value(value: Any) -> str:
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def print_extra_direct_variability_fields(metadata: dict[str, Any]) -> None:
    for key in sorted(metadata):
        if not key.startswith("direct_variability_"):
            continue
        if key in DIRECT_VARIABILITY_STDOUT_EXCLUDED_KEYS:
            continue
        value = metadata.get(key)
        if value is None:
            continue
        print(f"{key}={format_direct_variability_stdout_value(value)}")


def annotate_rebuilt_reports(
    report_paths: Sequence[pathlib.Path],
    metadata: dict[str, Any],
    *,
    overwrite: bool = True,
) -> None:
    for report_path in report_paths:
        payload = json.loads(report_path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError(f"expected JSON object in {report_path}")
        if overwrite:
            payload.update(metadata)
        else:
            for key, value in metadata.items():
                if key not in payload:
                    payload[key] = value
        report_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")



def print_direct_variability_provenance(metadata: dict[str, Any]) -> None:
    emitted_keys: set[str] = set()
    if metadata.get("direct_variability_inputs_source") is not None:
        print(
            "direct_variability_inputs_source="
            f"{metadata['direct_variability_inputs_source']}"
        )
        emitted_keys.add("direct_variability_inputs_source")
    if metadata.get("direct_variability_summary_json") is not None:
        print(
            "direct_variability_summary_json="
            f"{metadata['direct_variability_summary_json']}"
        )
        emitted_keys.add("direct_variability_summary_json")
    if metadata.get("direct_variability_command") is not None:
        print(
            "direct_variability_command="
            f"{json.dumps(metadata['direct_variability_command'], ensure_ascii=False)}"
        )
        emitted_keys.add("direct_variability_command")
    if metadata.get("direct_variability_report_source_kinds") is not None:
        print(
            "direct_variability_report_source_kinds="
            f"{','.join(metadata['direct_variability_report_source_kinds'])}"
        )
        emitted_keys.add("direct_variability_report_source_kinds")
    if metadata.get("direct_variability_report_source_kind_counts") is not None:
        print(
            "direct_variability_report_source_kind_counts="
            f"{json.dumps(metadata['direct_variability_report_source_kind_counts'], ensure_ascii=False)}"
        )
        emitted_keys.add("direct_variability_report_source_kind_counts")
    if metadata.get("direct_variability_saved_summary_input_count") is not None:
        print(
            "direct_variability_saved_summary_input_count="
            f"{metadata['direct_variability_saved_summary_input_count']}"
        )
        emitted_keys.add("direct_variability_saved_summary_input_count")
    if metadata.get("direct_variability_saved_summary_inputs"):
        print(
            "direct_variability_saved_summary_inputs="
            f"{json.dumps(metadata['direct_variability_saved_summary_inputs'], ensure_ascii=False)}"
        )
        emitted_keys.add("direct_variability_saved_summary_inputs")
    if metadata.get("direct_variability_unique_bundle_label_count") is not None:
        print(
            "direct_variability_unique_bundle_label_count="
            f"{metadata['direct_variability_unique_bundle_label_count']}"
        )
        emitted_keys.add("direct_variability_unique_bundle_label_count")
    if metadata.get("direct_variability_bundle_label_counts") is not None:
        print(
            "direct_variability_bundle_label_counts="
            f"{json.dumps(metadata['direct_variability_bundle_label_counts'], ensure_ascii=False)}"
        )
        emitted_keys.add("direct_variability_bundle_label_counts")
    if metadata.get("direct_variability_repeated_bundle_labels"):
        print(
            "direct_variability_repeated_bundle_labels="
            f"{json.dumps(metadata['direct_variability_repeated_bundle_labels'], ensure_ascii=False)}"
        )
        emitted_keys.add("direct_variability_repeated_bundle_labels")
    if metadata.get("direct_variability_latest_run_report_source_kind") is not None:
        latest_run_report_source = str(
            metadata["direct_variability_latest_run_report_source_kind"]
        )
        latest_run_source_summary_input = metadata.get(
            "direct_variability_latest_run_source_summary_input"
        )
        latest_run_source_summary_inputs = metadata.get(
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
        emitted_keys.update(
            {
                "direct_variability_latest_run_report_source_kind",
                "direct_variability_latest_run_source_summary_input",
                "direct_variability_latest_run_source_summary_inputs",
            }
        )
    if metadata.get("direct_variability_status") is not None:
        print(
            "direct_variability_status="
            f"{metadata['direct_variability_status']}"
        )
        emitted_keys.add("direct_variability_status")
    if metadata.get("direct_variability_run_count") is not None:
        print(
            "direct_variability_run_count="
            f"{metadata['direct_variability_run_count']}"
        )
        emitted_keys.add("direct_variability_run_count")
    if metadata.get("direct_variability_qmd_default_order_relation") is not None:
        print(
            "direct_variability_qmd_default_order_relation="
            f"{metadata['direct_variability_qmd_default_order_relation']}"
        )
        emitted_keys.add("direct_variability_qmd_default_order_relation")
    if metadata.get("direct_variability_smart_query_default_order_relation") is not None:
        print(
            "direct_variability_smart_query_default_order_relation="
            f"{metadata['direct_variability_smart_query_default_order_relation']}"
        )
        emitted_keys.add("direct_variability_smart_query_default_order_relation")
    if metadata.get("direct_variability_exact_match_count") is not None:
        print(
            "direct_variability_exact_match_count="
            f"{metadata['direct_variability_exact_match_count']}"
        )
        emitted_keys.add("direct_variability_exact_match_count")
    if metadata.get("direct_variability_mismatch_count") is not None:
        print(
            "direct_variability_mismatch_count="
            f"{metadata['direct_variability_mismatch_count']}"
        )
        emitted_keys.add("direct_variability_mismatch_count")
    if metadata.get("direct_variability_qmd_default_order_variants") is not None:
        print(
            "direct_variability_qmd_default_order_variants="
            f"{json.dumps(metadata['direct_variability_qmd_default_order_variants'], ensure_ascii=False)}"
        )
    if metadata.get("direct_variability_smart_query_default_order_variants") is not None:
        print(
            "direct_variability_smart_query_default_order_variants="
            f"{json.dumps(metadata['direct_variability_smart_query_default_order_variants'], ensure_ascii=False)}"
        )
    if metadata.get("direct_variability_qmd_default_order_variant_frequencies") is not None:
        print(
            "direct_variability_qmd_default_order_variant_frequencies="
            f"{json.dumps(metadata['direct_variability_qmd_default_order_variant_frequencies'], ensure_ascii=False)}"
        )
    if metadata.get("direct_variability_smart_query_default_order_variant_frequencies") is not None:
        print(
            "direct_variability_smart_query_default_order_variant_frequencies="
            f"{json.dumps(metadata['direct_variability_smart_query_default_order_variant_frequencies'], ensure_ascii=False)}"
        )
    if metadata.get("direct_variability_qmd_replay_order_variants") is not None:
        print(
            "direct_variability_qmd_replay_order_variants="
            f"{json.dumps(metadata['direct_variability_qmd_replay_order_variants'], ensure_ascii=False)}"
        )
    if metadata.get("direct_variability_smart_query_replay_order_variants") is not None:
        print(
            "direct_variability_smart_query_replay_order_variants="
            f"{json.dumps(metadata['direct_variability_smart_query_replay_order_variants'], ensure_ascii=False)}"
        )
    if metadata.get("direct_variability_smart_query_replay_lex_only_order_variants") is not None:
        print(
            "direct_variability_smart_query_replay_lex_only_order_variants="
            f"{json.dumps(metadata['direct_variability_smart_query_replay_lex_only_order_variants'], ensure_ascii=False)}"
        )
    if metadata.get("direct_variability_smart_query_replay_vec_only_order_variants") is not None:
        print(
            "direct_variability_smart_query_replay_vec_only_order_variants="
            f"{json.dumps(metadata['direct_variability_smart_query_replay_vec_only_order_variants'], ensure_ascii=False)}"
        )
    if metadata.get("direct_variability_qmd_after_llm_cache_reset_order_variants") is not None:
        print(
            "direct_variability_qmd_after_llm_cache_reset_order_variants="
            f"{json.dumps(metadata['direct_variability_qmd_after_llm_cache_reset_order_variants'], ensure_ascii=False)}"
        )
    if metadata.get("direct_variability_smart_query_after_llm_cache_reset_order_variants") is not None:
        print(
            "direct_variability_smart_query_after_llm_cache_reset_order_variants="
            f"{json.dumps(metadata['direct_variability_smart_query_after_llm_cache_reset_order_variants'], ensure_ascii=False)}"
        )
    if metadata.get("direct_variability_qmd_expansion_prelude_variants") is not None:
        print(
            "direct_variability_qmd_expansion_prelude_variants="
            f"{json.dumps(metadata['direct_variability_qmd_expansion_prelude_variants'], ensure_ascii=False)}"
        )
    if metadata.get("direct_variability_smart_query_expansion_prelude_variants") is not None:
        print(
            "direct_variability_smart_query_expansion_prelude_variants="
            f"{json.dumps(metadata['direct_variability_smart_query_expansion_prelude_variants'], ensure_ascii=False)}"
        )
    if metadata.get("direct_variability_qmd_default_document_pool") is not None:
        print(
            "direct_variability_qmd_default_document_pool="
            f"{','.join(metadata['direct_variability_qmd_default_document_pool'])}"
        )
    if metadata.get("direct_variability_smart_query_default_document_pool") is not None:
        print(
            "direct_variability_smart_query_default_document_pool="
            f"{','.join(metadata['direct_variability_smart_query_default_document_pool'])}"
        )
    if metadata.get("direct_variability_shared_default_document_pool") is not None:
        print(
            "direct_variability_shared_default_document_pool="
            f"{','.join(metadata['direct_variability_shared_default_document_pool'])}"
        )
    if metadata.get("direct_variability_qmd_replay_matches_qmd_default_count") is not None:
        print(
            "direct_variability_qmd_replay_matches_qmd_default_count="
            f"{metadata['direct_variability_qmd_replay_matches_qmd_default_count']}"
        )
    if metadata.get("direct_variability_qmd_after_llm_cache_reset_matches_qmd_default_count") is not None:
        print(
            "direct_variability_qmd_after_llm_cache_reset_matches_qmd_default_count="
            f"{metadata['direct_variability_qmd_after_llm_cache_reset_matches_qmd_default_count']}"
        )
    if metadata.get("direct_variability_smart_query_after_llm_cache_reset_matches_qmd_default_count") is not None:
        print(
            "direct_variability_smart_query_after_llm_cache_reset_matches_qmd_default_count="
            f"{metadata['direct_variability_smart_query_after_llm_cache_reset_matches_qmd_default_count']}"
        )
    if metadata.get("direct_variability_smart_query_replay_matches_qmd_default_count") is not None:
        print(
            "direct_variability_smart_query_replay_matches_qmd_default_count="
            f"{metadata['direct_variability_smart_query_replay_matches_qmd_default_count']}"
        )
    if metadata.get("direct_variability_smart_query_replay_lex_only_matches_qmd_default_count") is not None:
        print(
            "direct_variability_smart_query_replay_lex_only_matches_qmd_default_count="
            f"{metadata['direct_variability_smart_query_replay_lex_only_matches_qmd_default_count']}"
        )
    if metadata.get("direct_variability_smart_query_replay_vec_only_matches_qmd_default_count") is not None:
        print(
            "direct_variability_smart_query_replay_vec_only_matches_qmd_default_count="
            f"{metadata['direct_variability_smart_query_replay_vec_only_matches_qmd_default_count']}"
        )
    if metadata.get("direct_variability_runtime_retarget_posture") is not None:
        print(
            "direct_variability_runtime_retarget_posture="
            f"{metadata['direct_variability_runtime_retarget_posture']}"
        )
    if metadata.get("direct_variability_runtime_retarget_justified") is not None:
        print(
            "direct_variability_runtime_retarget_justified="
            f"{metadata['direct_variability_runtime_retarget_justified']}"
        )
    if metadata.get("direct_variability_safe_to_call_slice_stable") is not None:
        print(
            "direct_variability_safe_to_call_slice_stable="
            f"{metadata['direct_variability_safe_to_call_slice_stable']}"
        )
    if metadata.get("direct_variability_stable_pool_diagnosis") is not None:
        print(
            "direct_variability_stable_pool_diagnosis="
            f"{metadata['direct_variability_stable_pool_diagnosis']}"
        )
    if metadata.get("direct_variability_report_ordering_strategy") is not None:
        print(
            "direct_variability_report_ordering_strategy="
            f"{metadata['direct_variability_report_ordering_strategy']}"
        )
    if metadata.get("direct_variability_latest_run_bundle_label") is not None:
        print(
            "direct_variability_latest_run_bundle_label="
            f"{metadata['direct_variability_latest_run_bundle_label']}"
        )
    if metadata.get("direct_variability_latest_run_default_exact_match") is not None:
        print(
            "direct_variability_latest_run_default_exact_match="
            f"{metadata['direct_variability_latest_run_default_exact_match']}"
        )
    if metadata.get("direct_variability_latest_run_qmd_order") is not None:
        print(
            "direct_variability_latest_run_qmd_order="
            f"{','.join(metadata['direct_variability_latest_run_qmd_order'])}"
        )
    if metadata.get("direct_variability_latest_run_smart_query_order") is not None:
        print(
            "direct_variability_latest_run_smart_query_order="
            f"{','.join(metadata['direct_variability_latest_run_smart_query_order'])}"
        )
    if metadata.get("direct_variability_latest_run_qmd_replay_order") is not None:
        print(
            "direct_variability_latest_run_qmd_replay_order="
            f"{','.join(metadata['direct_variability_latest_run_qmd_replay_order'])}"
        )
    if metadata.get("direct_variability_latest_run_smart_query_replay_order") is not None:
        print(
            "direct_variability_latest_run_smart_query_replay_order="
            f"{','.join(metadata['direct_variability_latest_run_smart_query_replay_order'])}"
        )
    if metadata.get("direct_variability_latest_run_smart_query_replay_lex_only_order") is not None:
        print(
            "direct_variability_latest_run_smart_query_replay_lex_only_order="
            f"{','.join(metadata['direct_variability_latest_run_smart_query_replay_lex_only_order'])}"
        )
    if metadata.get("direct_variability_latest_run_smart_query_replay_vec_only_order") is not None:
        print(
            "direct_variability_latest_run_smart_query_replay_vec_only_order="
            f"{','.join(metadata['direct_variability_latest_run_smart_query_replay_vec_only_order'])}"
        )
    if metadata.get("direct_variability_latest_run_qmd_after_llm_cache_reset_order") is not None:
        print(
            "direct_variability_latest_run_qmd_after_llm_cache_reset_order="
            f"{','.join(metadata['direct_variability_latest_run_qmd_after_llm_cache_reset_order'])}"
        )
    if metadata.get("direct_variability_latest_run_smart_query_after_llm_cache_reset_order") is not None:
        print(
            "direct_variability_latest_run_smart_query_after_llm_cache_reset_order="
            f"{','.join(metadata['direct_variability_latest_run_smart_query_after_llm_cache_reset_order'])}"
        )
    if metadata.get("direct_variability_latest_run_qmd_expansion_prelude") is not None:
        print(
            "direct_variability_latest_run_qmd_expansion_prelude="
            f"{json.dumps(metadata['direct_variability_latest_run_qmd_expansion_prelude'], ensure_ascii=False)}"
        )
    if metadata.get("direct_variability_latest_run_smart_query_expansion_prelude") is not None:
        print(
            "direct_variability_latest_run_smart_query_expansion_prelude="
            f"{json.dumps(metadata['direct_variability_latest_run_smart_query_expansion_prelude'], ensure_ascii=False)}"
        )
    if metadata.get("direct_variability_latest_run_qmd_default_variant_seen_before_latest_run") is not None:
        print(
            "direct_variability_latest_run_qmd_default_variant_seen_before_latest_run="
            f"{metadata['direct_variability_latest_run_qmd_default_variant_seen_before_latest_run']}"
        )
    if metadata.get("direct_variability_latest_run_smart_query_default_variant_seen_before_latest_run") is not None:
        print(
            "direct_variability_latest_run_smart_query_default_variant_seen_before_latest_run="
            f"{metadata['direct_variability_latest_run_smart_query_default_variant_seen_before_latest_run']}"
        )
    if metadata.get("direct_variability_latest_run_default_pair_seen_before_latest_run") is not None:
        print(
            "direct_variability_latest_run_default_pair_seen_before_latest_run="
            f"{metadata['direct_variability_latest_run_default_pair_seen_before_latest_run']}"
        )
    if metadata.get("direct_variability_latest_run_qmd_replay_matches_qmd_default") is not None:
        print(
            "direct_variability_latest_run_qmd_replay_matches_qmd_default="
            f"{metadata['direct_variability_latest_run_qmd_replay_matches_qmd_default']}"
        )
    if metadata.get("direct_variability_latest_run_qmd_after_llm_cache_reset_matches_qmd_default") is not None:
        print(
            "direct_variability_latest_run_qmd_after_llm_cache_reset_matches_qmd_default="
            f"{metadata['direct_variability_latest_run_qmd_after_llm_cache_reset_matches_qmd_default']}"
        )
    if metadata.get("direct_variability_latest_run_smart_query_after_llm_cache_reset_matches_qmd_default") is not None:
        print(
            "direct_variability_latest_run_smart_query_after_llm_cache_reset_matches_qmd_default="
            f"{metadata['direct_variability_latest_run_smart_query_after_llm_cache_reset_matches_qmd_default']}"
        )
    if metadata.get("direct_variability_latest_run_smart_query_replay_matches_qmd_default") is not None:
        print(
            "direct_variability_latest_run_smart_query_replay_matches_qmd_default="
            f"{metadata['direct_variability_latest_run_smart_query_replay_matches_qmd_default']}"
        )
    if metadata.get("direct_variability_latest_run_smart_query_replay_lex_only_matches_qmd_default") is not None:
        print(
            "direct_variability_latest_run_smart_query_replay_lex_only_matches_qmd_default="
            f"{metadata['direct_variability_latest_run_smart_query_replay_lex_only_matches_qmd_default']}"
        )
    if metadata.get("direct_variability_latest_run_smart_query_replay_vec_only_matches_qmd_default") is not None:
        print(
            "direct_variability_latest_run_smart_query_replay_vec_only_matches_qmd_default="
            f"{metadata['direct_variability_latest_run_smart_query_replay_vec_only_matches_qmd_default']}"
        )
    if metadata.get("direct_variability_latest_run_qmd_replay_variant_seen_before_latest_run") is not None:
        print(
            "direct_variability_latest_run_qmd_replay_variant_seen_before_latest_run="
            f"{metadata['direct_variability_latest_run_qmd_replay_variant_seen_before_latest_run']}"
        )
    if metadata.get("direct_variability_latest_run_qmd_after_llm_cache_reset_variant_seen_before_latest_run") is not None:
        print(
            "direct_variability_latest_run_qmd_after_llm_cache_reset_variant_seen_before_latest_run="
            f"{metadata['direct_variability_latest_run_qmd_after_llm_cache_reset_variant_seen_before_latest_run']}"
        )
    if metadata.get("direct_variability_latest_run_smart_query_after_llm_cache_reset_variant_seen_before_latest_run") is not None:
        print(
            "direct_variability_latest_run_smart_query_after_llm_cache_reset_variant_seen_before_latest_run="
            f"{metadata['direct_variability_latest_run_smart_query_after_llm_cache_reset_variant_seen_before_latest_run']}"
        )
    if metadata.get("direct_variability_latest_run_smart_query_replay_variant_seen_before_latest_run") is not None:
        print(
            "direct_variability_latest_run_smart_query_replay_variant_seen_before_latest_run="
            f"{metadata['direct_variability_latest_run_smart_query_replay_variant_seen_before_latest_run']}"
        )
    if metadata.get("direct_variability_latest_run_smart_query_replay_lex_only_variant_seen_before_latest_run") is not None:
        print(
            "direct_variability_latest_run_smart_query_replay_lex_only_variant_seen_before_latest_run="
            f"{metadata['direct_variability_latest_run_smart_query_replay_lex_only_variant_seen_before_latest_run']}"
        )
    if metadata.get("direct_variability_latest_run_smart_query_replay_vec_only_variant_seen_before_latest_run") is not None:
        print(
            "direct_variability_latest_run_smart_query_replay_vec_only_variant_seen_before_latest_run="
            f"{metadata['direct_variability_latest_run_smart_query_replay_vec_only_variant_seen_before_latest_run']}"
        )
    if metadata.get("direct_variability_latest_run_qmd_replay_match_increases_qmd_default_count") is not None:
        print(
            "direct_variability_latest_run_qmd_replay_match_increases_qmd_default_count="
            f"{metadata['direct_variability_latest_run_qmd_replay_match_increases_qmd_default_count']}"
        )
    if metadata.get("direct_variability_latest_run_qmd_after_llm_cache_reset_match_increases_qmd_default_count") is not None:
        print(
            "direct_variability_latest_run_qmd_after_llm_cache_reset_match_increases_qmd_default_count="
            f"{metadata['direct_variability_latest_run_qmd_after_llm_cache_reset_match_increases_qmd_default_count']}"
        )
    if metadata.get("direct_variability_latest_run_smart_query_after_llm_cache_reset_match_increases_qmd_default_count") is not None:
        print(
            "direct_variability_latest_run_smart_query_after_llm_cache_reset_match_increases_qmd_default_count="
            f"{metadata['direct_variability_latest_run_smart_query_after_llm_cache_reset_match_increases_qmd_default_count']}"
        )
    if metadata.get("direct_variability_latest_run_smart_query_replay_match_increases_qmd_default_count") is not None:
        print(
            "direct_variability_latest_run_smart_query_replay_match_increases_qmd_default_count="
            f"{metadata['direct_variability_latest_run_smart_query_replay_match_increases_qmd_default_count']}"
        )
    if metadata.get("direct_variability_latest_run_smart_query_replay_lex_only_match_increases_qmd_default_count") is not None:
        print(
            "direct_variability_latest_run_smart_query_replay_lex_only_match_increases_qmd_default_count="
            f"{metadata['direct_variability_latest_run_smart_query_replay_lex_only_match_increases_qmd_default_count']}"
        )
    if metadata.get("direct_variability_latest_run_smart_query_replay_vec_only_match_increases_qmd_default_count") is not None:
        print(
            "direct_variability_latest_run_smart_query_replay_vec_only_match_increases_qmd_default_count="
            f"{metadata['direct_variability_latest_run_smart_query_replay_vec_only_match_increases_qmd_default_count']}"
        )
    if metadata.get("direct_variability_latest_run_classification") is not None:
        print(
            "direct_variability_latest_run_classification="
            f"{metadata['direct_variability_latest_run_classification']}"
        )
    if metadata.get("direct_variability_latest_run_discussion_value") is not None:
        print(
            "direct_variability_latest_run_discussion_value="
            f"{metadata['direct_variability_latest_run_discussion_value']}"
        )
    if metadata.get("direct_variability_recommended_next_step") is not None:
        print(
            "direct_variability_recommended_next_step="
            f"{metadata['direct_variability_recommended_next_step']}"
        )
        emitted_keys.add("direct_variability_recommended_next_step")
    if metadata.get("direct_variability_summary_text") is not None:
        print(
            "direct_variability_summary_text="
            f"{metadata['direct_variability_summary_text']}"
        )
        emitted_keys.add("direct_variability_summary_text")

    extra_metadata = {
        key: value for key, value in metadata.items() if key not in emitted_keys
    }
    print_extra_direct_variability_fields(extra_metadata)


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
    parser.add_argument(
        "--refresh-archived-anchor-bundle",
        action="store_true",
        help=(
            "rerun the archived anchor bundle with the current smart-query binary and rebuild the family/current-code reread reports against an overlay split root that swaps in the refreshed bundle"
        ),
    )
    parser.add_argument(
        "--rerun-archived-helper",
        type=pathlib.Path,
        default=DEFAULT_RERUN_ARCHIVED_HELPER,
        help=(
            "path to scripts/rerun_archived_query_expand_split_bundle.py "
            f"(default: {DEFAULT_RERUN_ARCHIVED_HELPER})"
        ),
    )
    parser.add_argument(
        "--smart-query-bin",
        type=pathlib.Path,
        default=DEFAULT_SMART_QUERY_BIN,
        help=f"current smart-query binary to pass to the archived rerun helper (default: {DEFAULT_SMART_QUERY_BIN})",
    )
    args = parser.parse_args()

    script_dir = pathlib.Path(__file__).resolve().parent
    compare_script = script_dir / "compare_query_expand_broader_artifacts.py"
    maintained_report_dir = args.maintained_report_dir.resolve()
    split_root = args.split_root.resolve()
    prior_family_report_json = args.prior_family_report_json.resolve()
    bundle_dir = resolve_bundle_dir(args.anchor_bundle, split_root)
    pair_json, family_json, reread_json = build_output_paths(args.output_prefix)
    rerun_archived_helper = args.rerun_archived_helper.expanduser().resolve()
    smart_query_bin = args.smart_query_bin.expanduser().resolve()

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
    if args.refresh_archived_anchor_bundle and not rerun_archived_helper.exists():
        raise FileNotFoundError(f"missing archived rerun helper: {rerun_archived_helper}")
    if args.refresh_archived_anchor_bundle and not smart_query_bin.exists():
        raise FileNotFoundError(f"missing smart-query binary: {smart_query_bin}")

    effective_bundle_dir = bundle_dir
    effective_split_root = split_root
    direct_variability_metadata = load_direct_variability_metadata(prior_family_report_json)
    archived_refresh_metadata: dict[str, Any] = {
        "archived_anchor_bundle_refresh_requested": False,
    }
    if args.refresh_archived_anchor_bundle:
        effective_bundle_dir, effective_split_root, archived_refresh_metadata = (
            prepare_archived_anchor_bundle_refresh(
                bundle_dir=bundle_dir,
                split_root=split_root,
                output_prefix=args.output_prefix,
                rerun_archived_helper=rerun_archived_helper,
                smart_query_bin=smart_query_bin,
            )
        )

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
            str(effective_bundle_dir),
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
            str(effective_split_root),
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
            str(effective_split_root),
        ]
    )

    report_paths = (pair_json, family_json, reread_json)
    annotate_rebuilt_reports(
        report_paths,
        direct_variability_metadata,
        overwrite=False,
    )
    annotate_rebuilt_reports(
        report_paths,
        archived_refresh_metadata,
    )

    print(f"pair_json={pair_json}")
    print(f"family_json={family_json}")
    print(f"current_code_reread_json={reread_json}")
    print_direct_variability_provenance(direct_variability_metadata)
    for key, value in archived_refresh_metadata.items():
        print(f"{key}={value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
