#!/usr/bin/env python3
"""Summarize direct live-qmd query-expand variability across repeated side-by-side runs."""

from __future__ import annotations

import argparse
import json
import pathlib
import re
from typing import Any


DEFAULT_SUMMARY_NAME = "summary.json"
BUNDLE_LABEL_SEQUENCE_RE = re.compile(r"^(?P<sequence>\d{16,20})-(?P<suffix>\d+)$")
PRIMARY_ORDER_FIELDS = (
    ("qmd_order", "qmd_order"),
    ("smart_query_order", "smart_query_order"),
)
OPTIONAL_SEQUENCE_FIELDS = (
    "qmd_replay_order",
    "smart_query_replay_order",
    "smart_query_replay_lex_only_order",
    "smart_query_replay_vec_only_order",
    "qmd_after_llm_cache_reset_order",
    "smart_query_after_llm_cache_reset_order",
    "qmd_expansion_prelude",
    "smart_query_expansion_prelude",
)
REPORT_SOURCE_KIND_BUNDLE_SUMMARY_JSON = "bundle_summary_json"
REPORT_SOURCE_KIND_SAVED_DIRECT_VARIABILITY_SUMMARY = (
    "saved_direct_variability_summary_report"
)
UNSPECIFIED_REPORT_SOURCE_KIND = "unspecified_report_source"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Compare repeated direct live-qmd side-by-side summary artifacts and classify whether "
            "variability is qmd-side, smart-query-side, or shared."
        )
    )
    parser.add_argument(
        "summary_inputs",
        nargs="+",
        help=(
            "summary.json paths, saved direct-variability summary JSON files, or side-by-side "
            "bundle directories that contain summary.json"
        ),
    )
    parser.add_argument("--json", action="store_true", help="Print JSON instead of human summary")
    parser.add_argument("--write-json", help="Also write the JSON summary to this path")
    return parser.parse_args()


def read_json(path: pathlib.Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: pathlib.Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")


def resolve_summary_path(
    raw_path: str,
    *,
    base_dir: pathlib.Path | None = None,
) -> pathlib.Path:
    candidate = pathlib.Path(raw_path).expanduser()
    if base_dir is not None and not candidate.is_absolute():
        candidate = base_dir / candidate
    candidate = candidate.resolve(strict=False)
    if candidate.is_dir():
        candidate = candidate / DEFAULT_SUMMARY_NAME
    return candidate


def expand_summary_inputs(raw_inputs: list[str]) -> list[pathlib.Path]:
    expanded_paths: list[pathlib.Path] = []
    for raw_input in raw_inputs:
        candidate = resolve_summary_path(raw_input)
        if candidate.is_file():
            payload = read_json(candidate)
            if isinstance(payload, dict) and isinstance(payload.get("reports"), list):
                reports = payload["reports"]
                if not reports:
                    raise ValueError(
                        f"direct variability summary did not include any reports: {candidate}"
                    )
                for index, report in enumerate(reports, start=1):
                    if not isinstance(report, dict):
                        raise ValueError(
                            f"direct variability summary report #{index} was not an object: {candidate}"
                        )
                    summary_json = report.get("summary_json")
                    if not isinstance(summary_json, str) or not summary_json.strip():
                        raise ValueError(
                            "direct variability summary report "
                            f"#{index} did not include a summary_json path: {candidate}"
                        )
                    expanded_paths.append(
                        resolve_summary_path(summary_json, base_dir=candidate.parent)
                    )
                continue
        expanded_paths.append(candidate)
    return expanded_paths


def collect_report_source_summary_inputs(report: dict[str, Any]) -> list[str]:
    inputs: list[str] = []
    seen_inputs: set[str] = set()

    raw_inputs = report.get("source_summary_inputs")
    if isinstance(raw_inputs, list):
        for raw_input in raw_inputs:
            normalized_input = str(raw_input or "").strip()
            if not normalized_input or normalized_input in seen_inputs:
                continue
            seen_inputs.add(normalized_input)
            inputs.append(normalized_input)

    raw_input = str(report.get("source_summary_input") or "").strip()
    if raw_input and raw_input not in seen_inputs:
        seen_inputs.add(raw_input)
        inputs.append(raw_input)

    return inputs


def merge_report_source_summary_inputs(*reports: dict[str, Any]) -> list[str]:
    merged_inputs: list[str] = []
    seen_inputs: set[str] = set()
    for report in reports:
        for source_summary_input in collect_report_source_summary_inputs(report):
            if source_summary_input in seen_inputs:
                continue
            seen_inputs.add(source_summary_input)
            merged_inputs.append(source_summary_input)
    return merged_inputs


def preferred_source_summary_input(
    source_summary_input: object,
    source_summary_inputs: list[str] | None = None,
) -> str | None:
    source_summary_input_text = str(source_summary_input or "").strip()
    normalized_source_summary_inputs = [
        str(item or "").strip() for item in (source_summary_inputs or []) if str(item or "").strip()
    ]
    if source_summary_input_text:
        return source_summary_input_text
    if len(normalized_source_summary_inputs) == 1:
        return normalized_source_summary_inputs[0]
    return None


def merge_duplicate_report_provenance(
    primary_report: dict[str, Any],
    *other_reports: dict[str, Any],
) -> dict[str, Any]:
    merged_report = dict(primary_report)
    merged_source_summary_inputs = merge_report_source_summary_inputs(
        *other_reports,
        primary_report,
    )
    if merged_source_summary_inputs:
        merged_report["source_summary_inputs"] = merged_source_summary_inputs
    else:
        merged_report.pop("source_summary_inputs", None)
    merged_source_summary_input = preferred_source_summary_input(
        merged_report.get("source_summary_input"),
        merged_source_summary_inputs,
    )
    if merged_source_summary_input:
        merged_report["source_summary_input"] = merged_source_summary_input
    else:
        merged_report.pop("source_summary_input", None)
    return merged_report


def summarize_saved_summary_report(
    report: dict[str, Any],
    *,
    summary_source_path: pathlib.Path,
    index: int,
) -> dict[str, Any]:
    summary_json = report.get("summary_json")
    resolved_summary_path: pathlib.Path | None = None
    resolved_summary_report: dict[str, Any] | None = None
    if isinstance(summary_json, str) and summary_json.strip():
        resolved_summary_path = resolve_summary_path(
            summary_json,
            base_dir=summary_source_path.parent,
        )
        if resolved_summary_path.is_file():
            resolved_summary_report = summarize_report(resolved_summary_path)

    has_any_embedded_primary_orders = any(
        isinstance(report.get(output_key), list) for output_key, _ in PRIMARY_ORDER_FIELDS
    )
    if not has_any_embedded_primary_orders:
        if resolved_summary_report is None:
            raise ValueError(
                "direct variability summary report "
                f"#{index} did not include embedded qmd_order/smart_query_order data or a "
                f"summary_json path: {summary_source_path}"
            )
        summary = dict(resolved_summary_report)
        summary["report_source_kind"] = REPORT_SOURCE_KIND_SAVED_DIRECT_VARIABILITY_SUMMARY
        summary["source_summary_input"] = str(summary_source_path)
        summary["source_summary_inputs"] = [str(summary_source_path)]
        return summary

    bundle_label = report.get("bundle_label")
    if not isinstance(bundle_label, str) or not bundle_label.strip():
        bundle_label = str((resolved_summary_report or {}).get("bundle_label") or "").strip()
    if not bundle_label:
        raise ValueError(
            "direct variability summary report "
            f"#{index} did not include a bundle_label and no summary_json path was available "
            f"to derive it: {summary_source_path}"
        )

    summary: dict[str, Any] = {
        "summary_json": (
            str(resolved_summary_path) if resolved_summary_path is not None else None
        ),
        "bundle_label": bundle_label,
        "label": report.get("label") or (resolved_summary_report or {}).get("label"),
        "report_source_kind": REPORT_SOURCE_KIND_SAVED_DIRECT_VARIABILITY_SUMMARY,
        "source_summary_input": str(summary_source_path),
        "source_summary_inputs": [str(summary_source_path)],
    }
    for output_key, _ in PRIMARY_ORDER_FIELDS:
        if isinstance(report.get(output_key), list):
            summary[output_key] = normalize_sequence(report.get(output_key))
            continue
        if resolved_summary_report is None:
            raise ValueError(
                "direct variability summary report "
                f"#{index} did not include embedded {output_key} data or a summary_json path: "
                f"{summary_source_path}"
            )
        summary[output_key] = list(resolved_summary_report.get(output_key) or [])
    for field in OPTIONAL_SEQUENCE_FIELDS:
        if isinstance(report.get(field), list):
            summary[field] = normalize_sequence(report.get(field))
            continue
        summary[field] = list((resolved_summary_report or {}).get(field) or [])
    summary["default_exact_match"] = summary["qmd_order"] == summary["smart_query_order"]
    return summary


def collect_reports_from_inputs(raw_inputs: list[str]) -> list[dict[str, Any]]:
    collected_reports: list[dict[str, Any]] = []
    for raw_input in raw_inputs:
        candidate = resolve_summary_path(raw_input)
        if candidate.is_file():
            payload = read_json(candidate)
            if isinstance(payload, dict) and isinstance(payload.get("reports"), list):
                reports = payload["reports"]
                if not reports:
                    raise ValueError(
                        f"direct variability summary did not include any reports: {candidate}"
                    )
                for index, report in enumerate(reports, start=1):
                    if not isinstance(report, dict):
                        raise ValueError(
                            f"direct variability summary report #{index} was not an object: {candidate}"
                        )
                    collected_reports.append(
                        summarize_saved_summary_report(
                            report,
                            summary_source_path=candidate,
                            index=index,
                        )
                    )
                continue
        collected_reports.append(summarize_report(candidate))
    return collected_reports


def normalize_sequence(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    normalized: list[str] = []
    for item in value:
        text = str(item)
        if text.startswith("qmd://"):
            text = pathlib.PurePosixPath(text).name
        normalized.append(text)
    return normalized


def parse_bundle_label_sequence(bundle_label: object) -> tuple[int, int] | None:
    if not isinstance(bundle_label, str):
        return None
    match = BUNDLE_LABEL_SEQUENCE_RE.fullmatch(bundle_label.strip())
    if match is None:
        return None
    return (int(match.group("sequence")), int(match.group("suffix")))


def summarize_report(summary_path: pathlib.Path) -> dict[str, Any]:
    payload = read_json(summary_path)
    if not isinstance(payload, dict):
        raise ValueError(f"summary JSON was not an object: {summary_path}")

    summary: dict[str, Any] = {
        "summary_json": str(summary_path),
        "bundle_label": summary_path.parent.name,
        "label": payload.get("label"),
        "report_source_kind": REPORT_SOURCE_KIND_BUNDLE_SUMMARY_JSON,
        "source_summary_inputs": [],
    }
    for output_key, payload_key in PRIMARY_ORDER_FIELDS:
        summary[output_key] = normalize_sequence(payload.get(payload_key))
    for field in OPTIONAL_SEQUENCE_FIELDS:
        summary[field] = normalize_sequence(payload.get(field))
    summary["default_exact_match"] = summary["qmd_order"] == summary["smart_query_order"]
    return summary


def report_dedup_key(report: dict[str, Any]) -> tuple[Any, ...]:
    bundle_label = str(report.get("bundle_label") or "").strip()
    content_key = (
        "content",
        bundle_label,
        tuple(report.get("qmd_order") or []),
        tuple(report.get("smart_query_order") or []),
        tuple(report.get("qmd_replay_order") or []),
        tuple(report.get("smart_query_replay_order") or []),
        tuple(report.get("smart_query_replay_lex_only_order") or []),
        tuple(report.get("smart_query_replay_vec_only_order") or []),
        tuple(report.get("qmd_after_llm_cache_reset_order") or []),
        tuple(report.get("smart_query_after_llm_cache_reset_order") or []),
        tuple(report.get("qmd_expansion_prelude") or []),
        tuple(report.get("smart_query_expansion_prelude") or []),
    )
    if bundle_label:
        return content_key

    summary_json = str(report.get("summary_json") or "").strip()
    if summary_json:
        return (
            "summary_json",
            str(pathlib.Path(summary_json).expanduser().resolve(strict=False)),
        )
    return content_key


def report_source_priority(report: dict[str, Any]) -> int:
    source_kind = str(report.get("report_source_kind") or "").strip()
    if source_kind == REPORT_SOURCE_KIND_BUNDLE_SUMMARY_JSON:
        return 2
    if source_kind == REPORT_SOURCE_KIND_SAVED_DIRECT_VARIABILITY_SUMMARY:
        return 1
    return 0


def report_richness_score(report: dict[str, Any]) -> int:
    score = 0
    for output_key, _ in PRIMARY_ORDER_FIELDS:
        if report.get(output_key):
            score += 1
    for field in OPTIONAL_SEQUENCE_FIELDS:
        if report.get(field):
            score += 1
    if str(report.get("summary_json") or "").strip():
        score += 1
    return score


def should_replace_deduped_report(existing: dict[str, Any], candidate: dict[str, Any]) -> bool:
    existing_priority = report_source_priority(existing)
    candidate_priority = report_source_priority(candidate)
    if candidate_priority != existing_priority:
        return candidate_priority > existing_priority

    existing_richness = report_richness_score(existing)
    candidate_richness = report_richness_score(candidate)
    if candidate_richness != existing_richness:
        return candidate_richness > existing_richness

    return True


def dedupe_reports(reports: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    deduped_reports: list[dict[str, Any]] = []
    deduped_indexes: dict[tuple[Any, ...], int] = {}
    duplicate_report_count = 0

    for report in reports:
        key = report_dedup_key(report)
        existing_index = deduped_indexes.get(key)
        if existing_index is None:
            deduped_indexes[key] = len(deduped_reports)
            deduped_reports.append(report)
            continue

        duplicate_report_count += 1
        existing_report = deduped_reports[existing_index]
        if should_replace_deduped_report(existing_report, report):
            deduped_reports[existing_index] = merge_duplicate_report_provenance(
                report,
                existing_report,
            )
        else:
            deduped_reports[existing_index] = merge_duplicate_report_provenance(
                existing_report,
                report,
            )

    return deduped_reports, duplicate_report_count


def reorder_same_bundle_label_runs_by_authority(
    reports: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    if len(reports) <= 1:
        return reports

    reordered_reports: list[dict[str, Any]] = []
    index = 0
    while index < len(reports):
        report = reports[index]
        bundle_label = str(report.get("bundle_label") or "").strip()
        run_end = index + 1
        while run_end < len(reports):
            next_bundle_label = str(reports[run_end].get("bundle_label") or "").strip()
            if next_bundle_label != bundle_label:
                break
            run_end += 1

        run = reports[index:run_end]
        if bundle_label and len(run) > 1:
            run = sorted(
                run,
                key=lambda candidate: (
                    report_source_priority(candidate),
                    report_richness_score(candidate),
                    int(candidate["input_position"]),
                ),
            )
        reordered_reports.extend(run)
        index = run_end

    return reordered_reports


def order_reports_for_analysis(reports: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], str]:
    reports_with_input_positions: list[dict[str, Any]] = []
    for input_position, report in enumerate(reports, start=1):
        annotated_report = dict(report)
        annotated_report["input_position"] = input_position
        reports_with_input_positions.append(annotated_report)

    bundle_sequences = [
        parse_bundle_label_sequence(report.get("bundle_label"))
        for report in reports_with_input_positions
    ]
    if all(sequence is not None for sequence in bundle_sequences):
        ordered_reports = sorted(
            reports_with_input_positions,
            key=lambda report: (
                parse_bundle_label_sequence(report.get("bundle_label")) or (0, 0),
                int(report["input_position"]),
            ),
        )
        ordering_strategy = "bundle_label_sequence_ascending"
    else:
        ordered_reports = list(reports_with_input_positions)
        ordering_strategy = "input_order"

    ordered_reports = reorder_same_bundle_label_runs_by_authority(ordered_reports)

    for analysis_position, report in enumerate(ordered_reports, start=1):
        report["analysis_position"] = analysis_position

    return ordered_reports, ordering_strategy


def unique_rows(reports: list[dict[str, Any]], field: str) -> list[list[str]]:
    seen: set[tuple[str, ...]] = set()
    rows: list[list[str]] = []
    for report in reports:
        row = list(report.get(field) or [])
        key = tuple(row)
        if key in seen:
            continue
        seen.add(key)
        rows.append(row)
    return rows


def relation(unique_count: int) -> str:
    return "stable" if unique_count <= 1 else "changed"


def normalize_report_source_kind(value: object) -> str:
    source_kind = str(value or "").strip()
    if source_kind:
        return source_kind
    return UNSPECIFIED_REPORT_SOURCE_KIND


def order_report_source_kinds(source_kinds: set[str]) -> list[str]:
    preferred_order = {
        REPORT_SOURCE_KIND_BUNDLE_SUMMARY_JSON: 0,
        REPORT_SOURCE_KIND_SAVED_DIRECT_VARIABILITY_SUMMARY: 1,
        UNSPECIFIED_REPORT_SOURCE_KIND: 2,
    }
    return sorted(
        source_kinds,
        key=lambda source_kind: (preferred_order.get(source_kind, 99), source_kind),
    )


def summarize_report_sources(reports: list[dict[str, Any]]) -> dict[str, Any]:
    source_kind_counts: dict[str, int] = {}
    saved_summary_inputs: list[str] = []
    seen_saved_summary_inputs: set[str] = set()

    for report in reports:
        source_kind = normalize_report_source_kind(report.get("report_source_kind"))
        source_kind_counts[source_kind] = source_kind_counts.get(source_kind, 0) + 1

        for source_summary_input in collect_report_source_summary_inputs(report):
            if source_summary_input in seen_saved_summary_inputs:
                continue
            seen_saved_summary_inputs.add(source_summary_input)
            saved_summary_inputs.append(source_summary_input)

    ordered_source_kinds = order_report_source_kinds(set(source_kind_counts))
    return {
        "report_source_kinds": ordered_source_kinds,
        "report_source_kind_counts": [
            {
                "report_source_kind": source_kind,
                "count": source_kind_counts[source_kind],
            }
            for source_kind in ordered_source_kinds
        ],
        "saved_summary_inputs": saved_summary_inputs,
        "saved_summary_input_count": len(saved_summary_inputs),
    }


def summarize_bundle_labels(reports: list[dict[str, Any]]) -> dict[str, Any]:
    bundle_label_counts: dict[str, int] = {}
    ordered_bundle_labels: list[str] = []

    for report in reports:
        bundle_label = str(report.get("bundle_label") or "").strip()
        if not bundle_label:
            continue
        if bundle_label not in bundle_label_counts:
            ordered_bundle_labels.append(bundle_label)
        bundle_label_counts[bundle_label] = bundle_label_counts.get(bundle_label, 0) + 1

    repeated_bundle_labels = [
        bundle_label
        for bundle_label in ordered_bundle_labels
        if bundle_label_counts[bundle_label] > 1
    ]
    return {
        "unique_bundle_label_count": len(bundle_label_counts),
        "bundle_label_counts": [
            {
                "bundle_label": bundle_label,
                "count": bundle_label_counts[bundle_label],
            }
            for bundle_label in ordered_bundle_labels
        ],
        "repeated_bundle_labels": repeated_bundle_labels,
        "has_repeated_bundle_labels": bool(repeated_bundle_labels),
    }


def format_report_source_segment(
    *,
    report_source_kind: object,
    source_summary_input: object = None,
    source_summary_inputs: list[str] | None = None,
    summary_json: object = None,
) -> str:
    source_kind = normalize_report_source_kind(report_source_kind)
    source_segment = source_kind
    source_summary_input_text = str(source_summary_input or "").strip()
    summary_json_text = str(summary_json or "").strip()
    normalized_source_summary_inputs = [
        str(item or "").strip() for item in (source_summary_inputs or []) if str(item or "").strip()
    ]

    if source_summary_input_text and source_kind != REPORT_SOURCE_KIND_BUNDLE_SUMMARY_JSON:
        source_segment = f"{source_segment} via {source_summary_input_text}"
    if summary_json_text:
        source_segment = f"{source_segment} summary-json={summary_json_text}"
    if normalized_source_summary_inputs and (
        normalized_source_summary_inputs != [source_summary_input_text]
        or source_kind == REPORT_SOURCE_KIND_BUNDLE_SUMMARY_JSON
    ):
        source_segment = (
            f"{source_segment} saved-summary-inputs="
            f"{json.dumps(normalized_source_summary_inputs, ensure_ascii=False)}"
        )
    return source_segment


def summarize_variant_frequencies(reports: list[dict[str, Any]], field: str) -> list[dict[str, Any]]:
    buckets: dict[tuple[str, ...], dict[str, Any]] = {}
    for report in reports:
        row = list(report.get(field) or [])
        key = tuple(row)
        bucket = buckets.setdefault(
            key,
            {
                "order": row,
                "count": 0,
                "bundle_labels": [],
                "default_exact_match_count": 0,
            },
        )
        bucket["count"] += 1
        bucket["bundle_labels"].append(report.get("bundle_label"))
        if report.get("default_exact_match"):
            bucket["default_exact_match_count"] += 1
    return sorted(
        buckets.values(),
        key=lambda bucket: (-int(bucket["count"]), tuple(bucket["order"])),
    )


def collect_document_pool(rows: list[list[str]]) -> list[str]:
    seen: set[str] = set()
    documents: list[str] = []
    for row in rows:
        for document in row:
            if document in seen:
                continue
            seen.add(document)
            documents.append(document)
    return documents


def summarize_stable_pool_relation(
    variants: list[list[str]],
    *,
    stable_reference: list[str],
) -> dict[str, Any]:
    stable_pool = set(stable_reference)
    variant_details: list[dict[str, Any]] = []
    documents_outside_pool: list[str] = []
    seen_outside_pool: set[str] = set()
    all_within_pool = True
    all_same_length = True

    for variant in variants:
        outside_pool = [document for document in variant if document not in stable_pool]
        if outside_pool:
            all_within_pool = False
        if len(variant) != len(stable_reference):
            all_same_length = False
        for document in outside_pool:
            if document in seen_outside_pool:
                continue
            seen_outside_pool.add(document)
            documents_outside_pool.append(document)
        variant_details.append(
            {
                "order": variant,
                "within_stable_reference_pool": not outside_pool,
                "documents_outside_stable_reference_pool": outside_pool,
            }
        )

    diagnosis = "stable_reference_relation_unknown"
    if documents_outside_pool:
        diagnosis = "qmd_variants_escape_stable_smart_query_default_pool"
    elif not all_same_length:
        diagnosis = "qmd_variants_stay_within_stable_smart_query_default_pool_but_change_window_width"
    elif len(variants) > 1:
        diagnosis = "qmd_variants_rotate_within_stable_smart_query_default_pool"
    elif variants and variants[0] == stable_reference:
        diagnosis = "qmd_default_exact_matches_stable_smart_query_default"
    elif variants:
        diagnosis = "stable_smart_query_default_mismatch"

    return {
        "stable_reference_order": stable_reference,
        "stable_reference_document_pool": list(stable_reference),
        "qmd_variants_within_stable_reference_pool": all_within_pool,
        "qmd_variants_same_length_as_stable_reference": all_same_length,
        "qmd_documents_outside_stable_reference_pool": documents_outside_pool,
        "qmd_variant_pool_relations": variant_details,
        "diagnosis": diagnosis,
    }


def summarize_runtime_retarget_posture(
    *,
    qmd_variants: list[list[str]],
    smart_query_variants: list[list[str]],
    exact_match_count: int,
    run_count: int,
    stable_pool_relation: dict[str, Any] | None,
) -> dict[str, Any]:
    qmd_changed = len(qmd_variants) > 1
    smart_query_changed = len(smart_query_variants) > 1
    stable_pool_diagnosis = (
        stable_pool_relation.get("diagnosis") if stable_pool_relation else "stable_pool_relation_unavailable"
    )

    posture = "shared_variability_collect_more_evidence"
    runtime_retarget_justified = False
    safe_to_call_slice_stable = False
    recommended_next_step = (
        "Reduce scope or gather another checked artifact family before proposing a runtime change."
    )

    if not qmd_changed and not smart_query_changed:
        if exact_match_count == run_count:
            posture = "stable_exact_match_no_runtime_change_needed"
            safe_to_call_slice_stable = True
            recommended_next_step = (
                "No runtime change is needed for this slice; only widen claims or unignore it if the"
                " adjacent direct slices stay equally stable."
            )
        else:
            posture = "stable_mismatch_investigate_runtime"
            runtime_retarget_justified = True
            recommended_next_step = (
                "Investigate the stable same-mismatch slice before asking for more live reruns."
            )
    elif qmd_changed and not smart_query_changed:
        posture = "qmd_default_instability_keep_runtime_fixed"
        if stable_pool_diagnosis == "qmd_variants_escape_stable_smart_query_default_pool":
            recommended_next_step = (
                "Keep runtime fixed; reuse this summary first and only rerun if a genuinely new qmd"
                " branch shape appears."
            )
        elif stable_pool_diagnosis == "qmd_variants_rotate_within_stable_smart_query_default_pool":
            recommended_next_step = (
                "Keep runtime fixed and only reopen runtime work if one stable smart-query-side"
                " mismatch family starts repeating."
            )
        elif (
            stable_pool_diagnosis
            == "qmd_variants_stay_within_stable_smart_query_default_pool_but_change_window_width"
        ):
            recommended_next_step = (
                "Keep runtime fixed and check whether qmd keeps changing the visible window width"
                " before touching candidate-limit behavior."
            )
        else:
            recommended_next_step = (
                "Keep runtime fixed until qmd default order settles or one repeatable smart-query-only"
                " mismatch emerges."
            )
    elif not qmd_changed and smart_query_changed:
        posture = "smart_query_default_instability_investigate_runtime"
        runtime_retarget_justified = True
        recommended_next_step = (
            "Investigate smart-query ranking instability before asking for more live reruns."
        )

    return {
        "posture": posture,
        "runtime_retarget_justified": runtime_retarget_justified,
        "safe_to_call_slice_stable": safe_to_call_slice_stable,
        "stable_pool_diagnosis": stable_pool_diagnosis,
        "recommended_next_step": recommended_next_step,
    }


def classify_variability(reports: list[dict[str, Any]]) -> str:
    qmd_variants = unique_rows(reports, "qmd_order")
    smart_query_variants = unique_rows(reports, "smart_query_order")
    exact_match_count = sum(1 for report in reports if report.get("default_exact_match"))

    qmd_changed = len(qmd_variants) > 1
    smart_query_changed = len(smart_query_variants) > 1

    if not qmd_changed and not smart_query_changed:
        if exact_match_count == len(reports):
            return "stable_exact_match_across_runs"
        return "stable_same_mismatch_across_runs"
    if qmd_changed and not smart_query_changed:
        if 0 < exact_match_count < len(reports):
            return "qmd_order_changes_flip_direct_parity_against_stable_smart_query_order"
        return "qmd_order_changes_while_smart_query_stays_fixed"
    if not qmd_changed and smart_query_changed:
        if 0 < exact_match_count < len(reports):
            return "smart_query_order_changes_flip_direct_parity_against_stable_qmd_order"
        return "smart_query_order_changes_while_qmd_stays_fixed"
    if 0 < exact_match_count < len(reports):
        return "qmd_and_smart_query_order_changes_flip_direct_parity"
    return "qmd_and_smart_query_order_changes"


def count_reference_matches(
    reports: list[dict[str, Any]],
    observed_field: str,
    *,
    reference_field: str = "qmd_order",
) -> int:
    return sum(
        1
        for report in reports
        if list(report.get(observed_field) or []) == list(report.get(reference_field) or [])
    )


def sequence_seen_before_latest_run(
    prior_reports: list[dict[str, Any]],
    field: str,
    latest_sequence: list[str],
) -> bool:
    latest_key = tuple(latest_sequence)
    return any(tuple(report.get(field) or []) == latest_key for report in prior_reports)


def summarize_latest_run_effect(reports: list[dict[str, Any]]) -> dict[str, Any]:
    latest = reports[-1]
    latest_qmd_order = list(latest.get("qmd_order") or [])
    latest_smart_query_order = list(latest.get("smart_query_order") or [])
    latest_qmd_replay_order = list(latest.get("qmd_replay_order") or [])
    latest_smart_query_replay_order = list(latest.get("smart_query_replay_order") or [])
    latest_smart_query_replay_lex_only_order = list(
        latest.get("smart_query_replay_lex_only_order") or []
    )
    latest_smart_query_replay_vec_only_order = list(
        latest.get("smart_query_replay_vec_only_order") or []
    )
    latest_qmd_after_llm_cache_reset_order = list(
        latest.get("qmd_after_llm_cache_reset_order") or []
    )
    latest_smart_query_after_llm_cache_reset_order = list(
        latest.get("smart_query_after_llm_cache_reset_order") or []
    )
    latest_qmd_expansion_prelude = list(latest.get("qmd_expansion_prelude") or [])
    latest_smart_query_expansion_prelude = list(latest.get("smart_query_expansion_prelude") or [])
    latest_pair = (tuple(latest_qmd_order), tuple(latest_smart_query_order))

    if len(reports) == 1:
        qmd_replay_matches_qmd_default = latest_qmd_replay_order == latest_qmd_order
        qmd_after_llm_cache_reset_matches_qmd_default = (
            latest_qmd_after_llm_cache_reset_order == latest_qmd_order
        )
        smart_query_after_llm_cache_reset_matches_qmd_default = (
            latest_smart_query_after_llm_cache_reset_order == latest_qmd_order
        )
        smart_query_replay_matches_qmd_default = latest_smart_query_replay_order == latest_qmd_order
        smart_query_replay_lex_only_matches_qmd_default = (
            latest_smart_query_replay_lex_only_order == latest_qmd_order
        )
        smart_query_replay_vec_only_matches_qmd_default = (
            latest_smart_query_replay_vec_only_order == latest_qmd_order
        )
        return {
            "bundle_label": latest.get("bundle_label"),
            "default_exact_match": latest.get("default_exact_match"),
            "qmd_order": latest_qmd_order,
            "smart_query_order": latest_smart_query_order,
            "qmd_replay_order": latest_qmd_replay_order,
            "smart_query_replay_order": latest_smart_query_replay_order,
            "smart_query_replay_lex_only_order": latest_smart_query_replay_lex_only_order,
            "smart_query_replay_vec_only_order": latest_smart_query_replay_vec_only_order,
            "qmd_after_llm_cache_reset_order": latest_qmd_after_llm_cache_reset_order,
            "smart_query_after_llm_cache_reset_order": latest_smart_query_after_llm_cache_reset_order,
            "qmd_expansion_prelude": latest_qmd_expansion_prelude,
            "smart_query_expansion_prelude": latest_smart_query_expansion_prelude,
            "qmd_default_variant_seen_before_latest_run": False,
            "smart_query_default_variant_seen_before_latest_run": False,
            "default_pair_seen_before_latest_run": False,
            "qmd_replay_variant_seen_before_latest_run": False,
            "qmd_after_llm_cache_reset_variant_seen_before_latest_run": False,
            "smart_query_after_llm_cache_reset_variant_seen_before_latest_run": False,
            "smart_query_replay_variant_seen_before_latest_run": False,
            "smart_query_replay_lex_only_variant_seen_before_latest_run": False,
            "smart_query_replay_vec_only_variant_seen_before_latest_run": False,
            "qmd_replay_matches_qmd_default": qmd_replay_matches_qmd_default,
            "qmd_after_llm_cache_reset_matches_qmd_default": qmd_after_llm_cache_reset_matches_qmd_default,
            "smart_query_after_llm_cache_reset_matches_qmd_default": smart_query_after_llm_cache_reset_matches_qmd_default,
            "smart_query_replay_matches_qmd_default": smart_query_replay_matches_qmd_default,
            "smart_query_replay_lex_only_matches_qmd_default": smart_query_replay_lex_only_matches_qmd_default,
            "smart_query_replay_vec_only_matches_qmd_default": smart_query_replay_vec_only_matches_qmd_default,
            "qmd_replay_match_increases_qmd_default_count": qmd_replay_matches_qmd_default,
            "qmd_after_llm_cache_reset_match_increases_qmd_default_count": qmd_after_llm_cache_reset_matches_qmd_default,
            "smart_query_after_llm_cache_reset_match_increases_qmd_default_count": smart_query_after_llm_cache_reset_matches_qmd_default,
            "smart_query_replay_match_increases_qmd_default_count": smart_query_replay_matches_qmd_default,
            "smart_query_replay_lex_only_match_increases_qmd_default_count": smart_query_replay_lex_only_matches_qmd_default,
            "smart_query_replay_vec_only_match_increases_qmd_default_count": smart_query_replay_vec_only_matches_qmd_default,
            "classification": "baseline_only",
            "discussion_value": "need_another_run_before_classifying_latest_effect",
        }

    prior_reports = reports[:-1]
    prior_qmd_variants = {tuple(report.get("qmd_order") or []) for report in prior_reports}
    prior_smart_query_variants = {
        tuple(report.get("smart_query_order") or []) for report in prior_reports
    }
    prior_pairs = {
        (tuple(report.get("qmd_order") or []), tuple(report.get("smart_query_order") or []))
        for report in prior_reports
    }

    qmd_seen_before = tuple(latest_qmd_order) in prior_qmd_variants
    smart_query_seen_before = tuple(latest_smart_query_order) in prior_smart_query_variants
    pair_seen_before = latest_pair in prior_pairs
    qmd_replay_seen_before = sequence_seen_before_latest_run(
        prior_reports, "qmd_replay_order", latest_qmd_replay_order
    )
    qmd_after_reset_seen_before = sequence_seen_before_latest_run(
        prior_reports,
        "qmd_after_llm_cache_reset_order",
        latest_qmd_after_llm_cache_reset_order,
    )
    smart_query_after_reset_seen_before = sequence_seen_before_latest_run(
        prior_reports,
        "smart_query_after_llm_cache_reset_order",
        latest_smart_query_after_llm_cache_reset_order,
    )
    smart_query_replay_seen_before = sequence_seen_before_latest_run(
        prior_reports, "smart_query_replay_order", latest_smart_query_replay_order
    )
    smart_query_replay_lex_only_seen_before = sequence_seen_before_latest_run(
        prior_reports,
        "smart_query_replay_lex_only_order",
        latest_smart_query_replay_lex_only_order,
    )
    smart_query_replay_vec_only_seen_before = sequence_seen_before_latest_run(
        prior_reports,
        "smart_query_replay_vec_only_order",
        latest_smart_query_replay_vec_only_order,
    )
    qmd_replay_matches_qmd_default = latest_qmd_replay_order == latest_qmd_order
    qmd_after_llm_cache_reset_matches_qmd_default = (
        latest_qmd_after_llm_cache_reset_order == latest_qmd_order
    )
    smart_query_after_llm_cache_reset_matches_qmd_default = (
        latest_smart_query_after_llm_cache_reset_order == latest_qmd_order
    )
    smart_query_replay_matches_qmd_default = latest_smart_query_replay_order == latest_qmd_order
    smart_query_replay_lex_only_matches_qmd_default = (
        latest_smart_query_replay_lex_only_order == latest_qmd_order
    )
    smart_query_replay_vec_only_matches_qmd_default = (
        latest_smart_query_replay_vec_only_order == latest_qmd_order
    )

    if not qmd_seen_before and not smart_query_seen_before:
        classification = "new_qmd_and_smart_query_default_variants"
        discussion_value = "shared_variability_new_on_both_sides"
    elif not qmd_seen_before:
        classification = "new_qmd_default_variant_against_existing_smart_query_default"
        discussion_value = "widens_qmd_branch_family"
    elif not smart_query_seen_before:
        classification = "new_smart_query_default_variant_against_existing_qmd_default"
        discussion_value = "introduces_new_smart_query_branch_family"
    elif pair_seen_before:
        if latest.get("default_exact_match"):
            classification = "repeated_existing_exact_match_pair"
            discussion_value = "repeats_existing_exact_match_branch"
        else:
            classification = "repeated_existing_mismatch_pair"
            discussion_value = "repeats_existing_mismatch_branch"
    else:
        classification = "new_qmd_smart_query_pairing_from_existing_branch_families"
        discussion_value = "recombines_existing_branch_families_without_new_variant"

    return {
        "bundle_label": latest.get("bundle_label"),
        "default_exact_match": latest.get("default_exact_match"),
        "qmd_order": latest_qmd_order,
        "smart_query_order": latest_smart_query_order,
        "qmd_replay_order": latest_qmd_replay_order,
        "smart_query_replay_order": latest_smart_query_replay_order,
        "smart_query_replay_lex_only_order": latest_smart_query_replay_lex_only_order,
        "smart_query_replay_vec_only_order": latest_smart_query_replay_vec_only_order,
        "qmd_after_llm_cache_reset_order": latest_qmd_after_llm_cache_reset_order,
        "smart_query_after_llm_cache_reset_order": latest_smart_query_after_llm_cache_reset_order,
        "qmd_expansion_prelude": latest_qmd_expansion_prelude,
        "smart_query_expansion_prelude": latest_smart_query_expansion_prelude,
        "qmd_default_variant_seen_before_latest_run": qmd_seen_before,
        "smart_query_default_variant_seen_before_latest_run": smart_query_seen_before,
        "default_pair_seen_before_latest_run": pair_seen_before,
        "qmd_replay_variant_seen_before_latest_run": qmd_replay_seen_before,
        "qmd_after_llm_cache_reset_variant_seen_before_latest_run": qmd_after_reset_seen_before,
        "smart_query_after_llm_cache_reset_variant_seen_before_latest_run": smart_query_after_reset_seen_before,
        "smart_query_replay_variant_seen_before_latest_run": smart_query_replay_seen_before,
        "smart_query_replay_lex_only_variant_seen_before_latest_run": smart_query_replay_lex_only_seen_before,
        "smart_query_replay_vec_only_variant_seen_before_latest_run": smart_query_replay_vec_only_seen_before,
        "qmd_replay_matches_qmd_default": qmd_replay_matches_qmd_default,
        "qmd_after_llm_cache_reset_matches_qmd_default": qmd_after_llm_cache_reset_matches_qmd_default,
        "smart_query_after_llm_cache_reset_matches_qmd_default": smart_query_after_llm_cache_reset_matches_qmd_default,
        "smart_query_replay_matches_qmd_default": smart_query_replay_matches_qmd_default,
        "smart_query_replay_lex_only_matches_qmd_default": smart_query_replay_lex_only_matches_qmd_default,
        "smart_query_replay_vec_only_matches_qmd_default": smart_query_replay_vec_only_matches_qmd_default,
        "qmd_replay_match_increases_qmd_default_count": qmd_replay_matches_qmd_default,
        "qmd_after_llm_cache_reset_match_increases_qmd_default_count": qmd_after_llm_cache_reset_matches_qmd_default,
        "smart_query_after_llm_cache_reset_match_increases_qmd_default_count": smart_query_after_llm_cache_reset_matches_qmd_default,
        "smart_query_replay_match_increases_qmd_default_count": smart_query_replay_matches_qmd_default,
        "smart_query_replay_lex_only_match_increases_qmd_default_count": smart_query_replay_lex_only_matches_qmd_default,
        "smart_query_replay_vec_only_match_increases_qmd_default_count": smart_query_replay_vec_only_matches_qmd_default,
        "classification": classification,
        "discussion_value": discussion_value,
    }


def summarize_reports(reports: list[dict[str, Any]]) -> dict[str, Any]:
    if not reports:
        raise ValueError("expected at least one report")

    input_report_count = len(reports)
    reports, duplicate_report_count = dedupe_reports(reports)

    reports, report_ordering_strategy = order_reports_for_analysis(reports)

    labels = sorted({str(report.get("label") or "") for report in reports})
    qmd_variants = unique_rows(reports, "qmd_order")
    smart_query_variants = unique_rows(reports, "smart_query_order")
    qmd_replay_variants = unique_rows(reports, "qmd_replay_order")
    smart_query_replay_variants = unique_rows(reports, "smart_query_replay_order")
    smart_query_replay_lex_only_variants = unique_rows(reports, "smart_query_replay_lex_only_order")
    smart_query_replay_vec_only_variants = unique_rows(reports, "smart_query_replay_vec_only_order")
    qmd_after_reset_variants = unique_rows(reports, "qmd_after_llm_cache_reset_order")
    smart_query_after_reset_variants = unique_rows(
        reports, "smart_query_after_llm_cache_reset_order"
    )
    qmd_prelude_variants = unique_rows(reports, "qmd_expansion_prelude")
    smart_query_prelude_variants = unique_rows(reports, "smart_query_expansion_prelude")
    exact_match_count = sum(1 for report in reports if report.get("default_exact_match"))

    status = classify_variability(reports)
    qmd_relation = relation(len(qmd_variants))
    smart_query_relation = relation(len(smart_query_variants))
    qmd_replay_match_count = count_reference_matches(reports, "qmd_replay_order")
    qmd_after_reset_match_count = count_reference_matches(
        reports, "qmd_after_llm_cache_reset_order"
    )
    smart_query_after_reset_match_count = count_reference_matches(
        reports, "smart_query_after_llm_cache_reset_order"
    )
    smart_query_replay_match_count = count_reference_matches(
        reports, "smart_query_replay_order"
    )
    smart_query_replay_lex_only_match_count = count_reference_matches(
        reports, "smart_query_replay_lex_only_order"
    )
    smart_query_replay_vec_only_match_count = count_reference_matches(
        reports, "smart_query_replay_vec_only_order"
    )

    qmd_variant_frequencies = summarize_variant_frequencies(reports, "qmd_order")
    smart_query_variant_frequencies = summarize_variant_frequencies(reports, "smart_query_order")
    qmd_document_pool = collect_document_pool(qmd_variants)
    smart_query_document_pool = collect_document_pool(smart_query_variants)
    shared_default_document_pool = [
        document for document in qmd_document_pool if document in set(smart_query_document_pool)
    ]

    stable_pool_relation: dict[str, Any] | None = None
    if len(smart_query_variants) == 1 and smart_query_variants:
        stable_pool_relation = summarize_stable_pool_relation(
            qmd_variants,
            stable_reference=smart_query_variants[0],
        )
    report_source_summary = summarize_report_sources(reports)
    bundle_label_summary = summarize_bundle_labels(reports)
    runtime_retarget = summarize_runtime_retarget_posture(
        qmd_variants=qmd_variants,
        smart_query_variants=smart_query_variants,
        exact_match_count=exact_match_count,
        run_count=len(reports),
        stable_pool_relation=stable_pool_relation,
    )
    latest_run_effect = summarize_latest_run_effect(reports)
    latest_report = reports[-1]
    latest_bundle_label = str(latest_report.get("bundle_label") or "").strip()
    latest_bundle_reports = [
        report
        for report in reports
        if str(report.get("bundle_label") or "").strip() == latest_bundle_label
    ]
    latest_run_source_summary_inputs = merge_report_source_summary_inputs(
        *(latest_bundle_reports or [latest_report])
    )
    latest_run_source_summary_input = preferred_source_summary_input(
        latest_report.get("source_summary_input"),
        latest_run_source_summary_inputs,
    )

    summary = {
        "label_set": labels,
        "input_report_count": input_report_count,
        "duplicate_report_count": duplicate_report_count,
        "run_count": len(reports),
        "report_ordering_strategy": report_ordering_strategy,
        "report_source_kinds": report_source_summary["report_source_kinds"],
        "report_source_kind_counts": report_source_summary["report_source_kind_counts"],
        "saved_summary_inputs": report_source_summary["saved_summary_inputs"],
        "saved_summary_input_count": report_source_summary["saved_summary_input_count"],
        "unique_bundle_label_count": bundle_label_summary["unique_bundle_label_count"],
        "bundle_label_counts": bundle_label_summary["bundle_label_counts"],
        "repeated_bundle_labels": bundle_label_summary["repeated_bundle_labels"],
        "status": status,
        "qmd_default_order_relation": qmd_relation,
        "smart_query_default_order_relation": smart_query_relation,
        "exact_match_count": exact_match_count,
        "mismatch_count": len(reports) - exact_match_count,
        "qmd_default_order_variants": qmd_variants,
        "smart_query_default_order_variants": smart_query_variants,
        "qmd_default_order_variant_frequencies": qmd_variant_frequencies,
        "smart_query_default_order_variant_frequencies": smart_query_variant_frequencies,
        "qmd_default_document_pool": qmd_document_pool,
        "smart_query_default_document_pool": smart_query_document_pool,
        "shared_default_document_pool": shared_default_document_pool,
        "qmd_vs_stable_smart_query_default_relation": stable_pool_relation,
        "runtime_retarget_posture": runtime_retarget["posture"],
        "runtime_retarget_justified": runtime_retarget["runtime_retarget_justified"],
        "safe_to_call_slice_stable": runtime_retarget["safe_to_call_slice_stable"],
        "recommended_next_step": runtime_retarget["recommended_next_step"],
        "latest_run_effect": latest_run_effect,
        "latest_run_bundle_label": latest_run_effect.get("bundle_label"),
        "latest_run_report_source_kind": normalize_report_source_kind(
            latest_report.get("report_source_kind")
        ),
        "latest_run_source_summary_input": latest_run_source_summary_input,
        "latest_run_source_summary_inputs": latest_run_source_summary_inputs,
        "latest_run_summary_json": (
            str(latest_report.get("summary_json") or "").strip() or None
        ),
        "latest_run_default_exact_match": latest_run_effect.get("default_exact_match"),
        "latest_run_qmd_order": latest_run_effect.get("qmd_order"),
        "latest_run_smart_query_order": latest_run_effect.get("smart_query_order"),
        "latest_run_qmd_replay_order": latest_run_effect.get("qmd_replay_order"),
        "latest_run_smart_query_replay_order": latest_run_effect.get("smart_query_replay_order"),
        "latest_run_smart_query_replay_lex_only_order": latest_run_effect.get(
            "smart_query_replay_lex_only_order"
        ),
        "latest_run_smart_query_replay_vec_only_order": latest_run_effect.get(
            "smart_query_replay_vec_only_order"
        ),
        "latest_run_qmd_after_llm_cache_reset_order": latest_run_effect.get(
            "qmd_after_llm_cache_reset_order"
        ),
        "latest_run_smart_query_after_llm_cache_reset_order": latest_run_effect.get(
            "smart_query_after_llm_cache_reset_order"
        ),
        "latest_run_qmd_expansion_prelude": latest_run_effect.get("qmd_expansion_prelude"),
        "latest_run_smart_query_expansion_prelude": latest_run_effect.get(
            "smart_query_expansion_prelude"
        ),
        "latest_run_qmd_default_variant_seen_before_latest_run": latest_run_effect.get(
            "qmd_default_variant_seen_before_latest_run"
        ),
        "latest_run_smart_query_default_variant_seen_before_latest_run": latest_run_effect.get(
            "smart_query_default_variant_seen_before_latest_run"
        ),
        "latest_run_default_pair_seen_before_latest_run": latest_run_effect.get(
            "default_pair_seen_before_latest_run"
        ),
        "latest_run_qmd_replay_variant_seen_before_latest_run": latest_run_effect.get(
            "qmd_replay_variant_seen_before_latest_run"
        ),
        "latest_run_qmd_after_llm_cache_reset_variant_seen_before_latest_run": latest_run_effect.get(
            "qmd_after_llm_cache_reset_variant_seen_before_latest_run"
        ),
        "latest_run_smart_query_after_llm_cache_reset_variant_seen_before_latest_run": latest_run_effect.get(
            "smart_query_after_llm_cache_reset_variant_seen_before_latest_run"
        ),
        "latest_run_smart_query_replay_variant_seen_before_latest_run": latest_run_effect.get(
            "smart_query_replay_variant_seen_before_latest_run"
        ),
        "latest_run_smart_query_replay_lex_only_variant_seen_before_latest_run": latest_run_effect.get(
            "smart_query_replay_lex_only_variant_seen_before_latest_run"
        ),
        "latest_run_smart_query_replay_vec_only_variant_seen_before_latest_run": latest_run_effect.get(
            "smart_query_replay_vec_only_variant_seen_before_latest_run"
        ),
        "latest_run_qmd_replay_matches_qmd_default": latest_run_effect.get(
            "qmd_replay_matches_qmd_default"
        ),
        "latest_run_qmd_after_llm_cache_reset_matches_qmd_default": latest_run_effect.get(
            "qmd_after_llm_cache_reset_matches_qmd_default"
        ),
        "latest_run_smart_query_after_llm_cache_reset_matches_qmd_default": latest_run_effect.get(
            "smart_query_after_llm_cache_reset_matches_qmd_default"
        ),
        "latest_run_smart_query_replay_matches_qmd_default": latest_run_effect.get(
            "smart_query_replay_matches_qmd_default"
        ),
        "latest_run_smart_query_replay_lex_only_matches_qmd_default": latest_run_effect.get(
            "smart_query_replay_lex_only_matches_qmd_default"
        ),
        "latest_run_smart_query_replay_vec_only_matches_qmd_default": latest_run_effect.get(
            "smart_query_replay_vec_only_matches_qmd_default"
        ),
        "latest_run_qmd_replay_match_increases_qmd_default_count": latest_run_effect.get(
            "qmd_replay_match_increases_qmd_default_count"
        ),
        "latest_run_qmd_after_llm_cache_reset_match_increases_qmd_default_count": latest_run_effect.get(
            "qmd_after_llm_cache_reset_match_increases_qmd_default_count"
        ),
        "latest_run_smart_query_after_llm_cache_reset_match_increases_qmd_default_count": latest_run_effect.get(
            "smart_query_after_llm_cache_reset_match_increases_qmd_default_count"
        ),
        "latest_run_smart_query_replay_match_increases_qmd_default_count": latest_run_effect.get(
            "smart_query_replay_match_increases_qmd_default_count"
        ),
        "latest_run_smart_query_replay_lex_only_match_increases_qmd_default_count": latest_run_effect.get(
            "smart_query_replay_lex_only_match_increases_qmd_default_count"
        ),
        "latest_run_smart_query_replay_vec_only_match_increases_qmd_default_count": latest_run_effect.get(
            "smart_query_replay_vec_only_match_increases_qmd_default_count"
        ),
        "latest_run_classification": latest_run_effect.get("classification"),
        "latest_run_discussion_value": latest_run_effect.get("discussion_value"),
        "qmd_replay_order_variants": qmd_replay_variants,
        "smart_query_replay_order_variants": smart_query_replay_variants,
        "smart_query_replay_lex_only_order_variants": smart_query_replay_lex_only_variants,
        "smart_query_replay_vec_only_order_variants": smart_query_replay_vec_only_variants,
        "qmd_after_llm_cache_reset_order_variants": qmd_after_reset_variants,
        "smart_query_after_llm_cache_reset_order_variants": smart_query_after_reset_variants,
        "qmd_expansion_prelude_variants": qmd_prelude_variants,
        "smart_query_expansion_prelude_variants": smart_query_prelude_variants,
        "qmd_replay_matches_qmd_default_count": qmd_replay_match_count,
        "qmd_after_llm_cache_reset_matches_qmd_default_count": qmd_after_reset_match_count,
        "smart_query_after_llm_cache_reset_matches_qmd_default_count": smart_query_after_reset_match_count,
        "smart_query_replay_matches_qmd_default_count": smart_query_replay_match_count,
        "smart_query_replay_lex_only_matches_qmd_default_count": smart_query_replay_lex_only_match_count,
        "smart_query_replay_vec_only_matches_qmd_default_count": smart_query_replay_vec_only_match_count,
        "reports": reports,
    }

    stable_pool_diagnosis = (
        stable_pool_relation.get("diagnosis") if stable_pool_relation else "stable_pool_relation_unavailable"
    )
    summary["summary"] = (
        f"status={status}; qmd_default={qmd_relation} ({len(qmd_variants)} variants); "
        f"smart_query_default={smart_query_relation} ({len(smart_query_variants)} variants); "
        f"exact_matches={exact_match_count}/{len(reports)}; "
        f"qmd_replay_matches={qmd_replay_match_count}/{len(reports)}; "
        f"smart_query_replay_matches={smart_query_replay_match_count}/{len(reports)}; "
        f"smart_query_replay_vec_matches={smart_query_replay_vec_only_match_count}/{len(reports)}; "
        f"duplicate_reports={duplicate_report_count}; "
        f"stable_pool_diagnosis={stable_pool_diagnosis}; "
        f"latest_run_discussion_value={latest_run_effect['discussion_value']}; "
        "latest_run_smart_query_replay_match_increase="
        f"{latest_run_effect['smart_query_replay_match_increases_qmd_default_count']}; "
        f"runtime_retarget_posture={runtime_retarget['posture']}"
    )
    return summary


def render_human_summary(summary: dict[str, Any]) -> str:
    qmd_expansion_prelude_variants = summary.get("qmd_expansion_prelude_variants") or []
    smart_query_expansion_prelude_variants = summary.get("smart_query_expansion_prelude_variants") or []
    qmd_default_order_variants = summary.get("qmd_default_order_variants") or []
    smart_query_default_order_variants = summary.get("smart_query_default_order_variants") or []
    lines = [
        f"status: {summary['status']}",
        f"labels: {', '.join(summary.get('label_set') or []) or '<none>'}",
        f"runs: {summary['run_count']}",
        (
            "duplicate reports removed: "
            f"{summary.get('duplicate_report_count', 0)}"
        ),
        (
            "default exact matches: "
            f"{summary['exact_match_count']}/{summary['run_count']}"
        ),
        (
            "unique bundle labels: "
            f"{summary.get('unique_bundle_label_count', 0)}"
        ),
        (
            "qmd default variants: "
            f"{len(qmd_default_order_variants)}"
        ),
        (
            "smart-query default variants: "
            f"{len(smart_query_default_order_variants)}"
        ),
        (
            "qmd default order variants: "
            f"{json.dumps(qmd_default_order_variants, ensure_ascii=False)}"
        ),
        (
            "smart-query default order variants: "
            f"{json.dumps(smart_query_default_order_variants, ensure_ascii=False)}"
        ),
        (
            "qmd default variant frequencies: "
            f"{json.dumps(summary.get('qmd_default_order_variant_frequencies') or [], ensure_ascii=False)}"
        ),
        (
            "smart-query default variant frequencies: "
            f"{json.dumps(summary.get('smart_query_default_order_variant_frequencies') or [], ensure_ascii=False)}"
        ),
        (
            "qmd default document pool: "
            f"{','.join(summary.get('qmd_default_document_pool') or []) or '<none>'}"
        ),
        (
            "smart-query default document pool: "
            f"{','.join(summary.get('smart_query_default_document_pool') or []) or '<none>'}"
        ),
        (
            "shared default document pool: "
            f"{','.join(summary.get('shared_default_document_pool') or []) or '<none>'}"
        ),
        (
            "qmd replay matches qmd default: "
            f"{summary['qmd_replay_matches_qmd_default_count']}/{summary['run_count']}"
        ),
        (
            "stable-pool diagnosis: "
            f"{(summary.get('qmd_vs_stable_smart_query_default_relation') or {}).get('diagnosis', 'unavailable')}"
        ),
        (
            "runtime retarget posture: "
            f"{summary.get('runtime_retarget_posture', 'unavailable')}"
        ),
        (
            "runtime retarget justified: "
            f"{summary.get('runtime_retarget_justified')}"
        ),
        (
            "safe to call this slice stable: "
            f"{summary.get('safe_to_call_slice_stable')}"
        ),
        (
            "qmd after-reset matches qmd default: "
            f"{summary['qmd_after_llm_cache_reset_matches_qmd_default_count']}/{summary['run_count']}"
        ),
        (
            "smart-query after-reset matches qmd default: "
            f"{summary['smart_query_after_llm_cache_reset_matches_qmd_default_count']}/{summary['run_count']}"
        ),
        (
            "smart-query replay matches qmd default: "
            f"{summary['smart_query_replay_matches_qmd_default_count']}/{summary['run_count']}"
        ),
        (
            "smart-query replay lex-only matches qmd default: "
            f"{summary['smart_query_replay_lex_only_matches_qmd_default_count']}/{summary['run_count']}"
        ),
        (
            "smart-query replay vec-only matches qmd default: "
            f"{summary['smart_query_replay_vec_only_matches_qmd_default_count']}/{summary['run_count']}"
        ),
        (
            "report ordering strategy: "
            f"{summary.get('report_ordering_strategy', 'input_order')}"
        ),
        (
            "report sources: "
            + ", ".join(
                f"{entry.get('report_source_kind')}={entry.get('count')}"
                for entry in (summary.get("report_source_kind_counts") or [])
            )
        ),
        (
            "saved summary inputs used: "
            f"{summary.get('saved_summary_input_count', 0)}"
        ),
        (
            "qmd expansion prelude variants: "
            f"{json.dumps(qmd_expansion_prelude_variants, ensure_ascii=False)}"
        ),
        (
            "smart-query expansion prelude variants: "
            f"{json.dumps(smart_query_expansion_prelude_variants, ensure_ascii=False)}"
        ),
    ]
    saved_summary_inputs = summary.get("saved_summary_inputs") or []
    if saved_summary_inputs:
        lines.append(
            "saved summary input paths: "
            f"{json.dumps(saved_summary_inputs, ensure_ascii=False)}"
        )
    bundle_label_counts = summary.get("bundle_label_counts") or []
    if bundle_label_counts:
        lines.append(
            "bundle label counts: "
            f"{json.dumps(bundle_label_counts, ensure_ascii=False)}"
        )
    repeated_bundle_labels = summary.get("repeated_bundle_labels") or []
    if repeated_bundle_labels:
        lines.append(
            "repeated bundle labels: "
            f"{json.dumps(repeated_bundle_labels, ensure_ascii=False)}"
        )
    latest_run_effect = summary.get("latest_run_effect") or {}
    lines.append(
        "latest run effect: "
        f"{latest_run_effect.get('classification', 'unavailable')}"
        " / "
        f"{latest_run_effect.get('discussion_value', 'unavailable')}"
    )
    lines.append(
        "latest run bundle: "
        f"{summary.get('latest_run_bundle_label', 'unavailable')}"
        " / match="
        f"{summary.get('latest_run_default_exact_match', 'unavailable')}"
    )
    latest_run_source = format_report_source_segment(
        report_source_kind=summary.get("latest_run_report_source_kind") or "unavailable",
        source_summary_input=summary.get("latest_run_source_summary_input"),
        source_summary_inputs=summary.get("latest_run_source_summary_inputs") or [],
        summary_json=summary.get("latest_run_summary_json"),
    )
    lines.append(f"latest run report source: {latest_run_source}")
    lines.append(
        "latest run qmd default order: "
        f"{','.join(summary.get('latest_run_qmd_order') or []) or '<none>'}"
    )
    lines.append(
        "latest run smart-query default order: "
        f"{','.join(summary.get('latest_run_smart_query_order') or []) or '<none>'}"
    )
    lines.append(
        "latest run qmd replay order: "
        f"{','.join(summary.get('latest_run_qmd_replay_order') or []) or '<none>'}"
    )
    lines.append(
        "latest run smart-query replay order: "
        f"{','.join(summary.get('latest_run_smart_query_replay_order') or []) or '<none>'}"
    )
    lines.append(
        "latest run smart-query replay lex-only order: "
        f"{','.join(summary.get('latest_run_smart_query_replay_lex_only_order') or []) or '<none>'}"
    )
    lines.append(
        "latest run smart-query replay vec-only order: "
        f"{','.join(summary.get('latest_run_smart_query_replay_vec_only_order') or []) or '<none>'}"
    )
    lines.append(
        "latest run qmd after-reset order: "
        f"{','.join(summary.get('latest_run_qmd_after_llm_cache_reset_order') or []) or '<none>'}"
    )
    lines.append(
        "latest run smart-query after-reset order: "
        f"{','.join(summary.get('latest_run_smart_query_after_llm_cache_reset_order') or []) or '<none>'}"
    )
    lines.append(
        "latest run qmd expansion prelude: "
        f"{json.dumps(summary.get('latest_run_qmd_expansion_prelude') or [], ensure_ascii=False)}"
    )
    lines.append(
        "latest run smart-query expansion prelude: "
        f"{json.dumps(summary.get('latest_run_smart_query_expansion_prelude') or [], ensure_ascii=False)}"
    )
    lines.append(
        "latest run default variants seen before: "
        "qmd_default="
        f"{summary.get('latest_run_qmd_default_variant_seen_before_latest_run', 'unavailable')}"
        ", smart_query_default="
        f"{summary.get('latest_run_smart_query_default_variant_seen_before_latest_run', 'unavailable')}"
        ", default_pair="
        f"{summary.get('latest_run_default_pair_seen_before_latest_run', 'unavailable')}"
    )
    lines.append(
        "latest run match-vs-qmd-default witnesses: "
        "qmd_replay="
        f"{summary.get('latest_run_qmd_replay_matches_qmd_default', 'unavailable')}"
        " / increases count="
        f"{summary.get('latest_run_qmd_replay_match_increases_qmd_default_count', 'unavailable')}"
        ", qmd_after_reset="
        f"{summary.get('latest_run_qmd_after_llm_cache_reset_matches_qmd_default', 'unavailable')}"
        " / increases count="
        f"{summary.get('latest_run_qmd_after_llm_cache_reset_match_increases_qmd_default_count', 'unavailable')}"
        ", smart_query_after_reset="
        f"{summary.get('latest_run_smart_query_after_llm_cache_reset_matches_qmd_default', 'unavailable')}"
        " / increases count="
        f"{summary.get('latest_run_smart_query_after_llm_cache_reset_match_increases_qmd_default_count', 'unavailable')}"
        ", smart_query_replay="
        f"{summary.get('latest_run_smart_query_replay_matches_qmd_default', 'unavailable')}"
        " / increases count="
        f"{summary.get('latest_run_smart_query_replay_match_increases_qmd_default_count', 'unavailable')}"
        ", smart_query_replay_lex_only="
        f"{summary.get('latest_run_smart_query_replay_lex_only_matches_qmd_default', 'unavailable')}"
        " / increases count="
        f"{summary.get('latest_run_smart_query_replay_lex_only_match_increases_qmd_default_count', 'unavailable')}"
        ", smart_query_replay_vec_only="
        f"{summary.get('latest_run_smart_query_replay_vec_only_matches_qmd_default', 'unavailable')}"
        " / increases count="
        f"{summary.get('latest_run_smart_query_replay_vec_only_match_increases_qmd_default_count', 'unavailable')}"
    )
    lines.append(
        "latest run replay/order variants seen before: "
        "qmd_replay="
        f"{summary.get('latest_run_qmd_replay_variant_seen_before_latest_run', 'unavailable')}"
        ", qmd_after_reset="
        f"{summary.get('latest_run_qmd_after_llm_cache_reset_variant_seen_before_latest_run', 'unavailable')}"
        ", smart_query_after_reset="
        f"{summary.get('latest_run_smart_query_after_llm_cache_reset_variant_seen_before_latest_run', 'unavailable')}"
        ", smart_query_replay="
        f"{summary.get('latest_run_smart_query_replay_variant_seen_before_latest_run', 'unavailable')}"
        ", smart_query_replay_lex_only="
        f"{summary.get('latest_run_smart_query_replay_lex_only_variant_seen_before_latest_run', 'unavailable')}"
        ", smart_query_replay_vec_only="
        f"{summary.get('latest_run_smart_query_replay_vec_only_variant_seen_before_latest_run', 'unavailable')}"
    )
    relation = summary.get("qmd_vs_stable_smart_query_default_relation") or {}
    if relation:
        lines.append(
            "stable smart-query default reference order: "
            f"{','.join(relation.get('stable_reference_order') or []) or '<none>'}"
        )
        lines.append(
            "stable smart-query default reference pool: "
            f"{','.join(relation.get('stable_reference_document_pool') or []) or '<none>'}"
        )
        lines.append(
            "qmd variants within stable smart-query default pool: "
            f"{relation.get('qmd_variants_within_stable_reference_pool', 'unavailable')}"
        )
        lines.append(
            "qmd variants same length as stable smart-query default: "
            f"{relation.get('qmd_variants_same_length_as_stable_reference', 'unavailable')}"
        )
        lines.append(
            "qmd variant pool relations: "
            f"{json.dumps(relation.get('qmd_variant_pool_relations') or [], ensure_ascii=False)}"
        )
        outside_pool = relation.get("qmd_documents_outside_stable_reference_pool") or []
        lines.append(
            "qmd docs outside stable smart-query default pool: "
            f"{','.join(outside_pool) or '<none>'}"
        )
    for report in summary.get("reports") or []:
        report_source_segment = format_report_source_segment(
            report_source_kind=report.get("report_source_kind"),
            source_summary_input=report.get("source_summary_input"),
            source_summary_inputs=collect_report_source_summary_inputs(report),
            summary_json=report.get("summary_json"),
        )
        lines.append(
            "- "
            f"{report.get('bundle_label')}: source={report_source_segment} "
            f"match={report.get('default_exact_match')} "
            f"qmd={','.join(report.get('qmd_order') or []) or '<none>'} "
            f"smart-query={','.join(report.get('smart_query_order') or []) or '<none>'} "
            "qmd-prelude="
            f"{json.dumps(report.get('qmd_expansion_prelude') or [], ensure_ascii=False)} "
            "smart-query-prelude="
            f"{json.dumps(report.get('smart_query_expansion_prelude') or [], ensure_ascii=False)} "
            "qmd-replay="
            f"{','.join(report.get('qmd_replay_order') or []) or '<none>'} "
            "smart-query-replay="
            f"{','.join(report.get('smart_query_replay_order') or []) or '<none>'} "
            "smart-query-replay-lex-only="
            f"{','.join(report.get('smart_query_replay_lex_only_order') or []) or '<none>'} "
            "smart-query-replay-vec-only="
            f"{','.join(report.get('smart_query_replay_vec_only_order') or []) or '<none>'} "
            "qmd-after-reset="
            f"{','.join(report.get('qmd_after_llm_cache_reset_order') or []) or '<none>'} "
            "smart-query-after-reset="
            f"{','.join(report.get('smart_query_after_llm_cache_reset_order') or []) or '<none>'}"
        )
    lines.append(f"recommended next step: {summary.get('recommended_next_step', '<none>')}")
    lines.append(f"summary: {summary['summary']}")
    return "\n".join(lines)


def main() -> int:
    args = parse_args()
    reports = collect_reports_from_inputs(args.summary_inputs)
    summary = summarize_reports(reports)

    if args.write_json:
        write_json(pathlib.Path(args.write_json).expanduser().resolve(strict=False), summary)

    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        print(render_human_summary(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
