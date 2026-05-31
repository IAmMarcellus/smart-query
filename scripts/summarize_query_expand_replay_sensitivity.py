#!/usr/bin/env python3
"""Summarize active-vs-frozen query-expand replay sensitivity from pair reports."""

from __future__ import annotations

import argparse
import json
import pathlib
from typing import Any


ORDER_FIELD_SPECS = (
    ("qmd_replay", "local_qmd_replay_order"),
    ("smart_query_replay", "local_smart_query_replay_order"),
    ("smart_query_replay_lex_only", "local_smart_query_replay_lex_only_order"),
    ("smart_query_replay_vec_only", "local_smart_query_replay_vec_only_order"),
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Compare active and frozen query-expand pair reports and summarize whether qmd replay "
            "changes more than smart-query replay across that split."
        )
    )
    parser.add_argument(
        "active_pair_report_json",
        nargs="?",
        help="Path to the active pair report JSON",
    )
    parser.add_argument(
        "frozen_pair_report_json",
        nargs="?",
        help="Path to the frozen pair report JSON",
    )
    parser.add_argument(
        "--report-json",
        help=(
            "Annotated family-refresh summary/report JSON that already carries either "
            "active_vs_frozen_replay_sensitivity or pair_report_json + frozen_pair_report_json"
        ),
    )
    parser.add_argument("--json", action="store_true", help="Print the JSON summary to stdout")
    parser.add_argument("--write-json", help="Also write the JSON summary to this path")
    args = parser.parse_args()
    if args.report_json:
        if args.active_pair_report_json or args.frozen_pair_report_json:
            parser.error("--report-json cannot be combined with positional pair report paths")
    elif not (args.active_pair_report_json and args.frozen_pair_report_json):
        parser.error(
            "provide active_pair_report_json and frozen_pair_report_json, or use --report-json"
        )
    return args


def read_json(path: pathlib.Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def resolve_report_path(raw_path: Any, *, base_path: pathlib.Path) -> pathlib.Path | None:
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None
    candidate = pathlib.Path(raw_path).expanduser()
    if not candidate.is_absolute():
        candidate = base_path.parent / candidate
    return candidate.resolve(strict=False)


def write_json(path: pathlib.Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")


def top_n_strings(value: Any, limit: int = 3) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value[:limit]]


def relation(left: list[str], right: list[str]) -> str:
    return "same" if left == right else "changed"


def summarize_pair_report(report_path: pathlib.Path) -> dict[str, Any]:
    payload = read_json(report_path)
    if not isinstance(payload, dict):
        raise ValueError(f"pair report was not a JSON object: {report_path}")

    split_bundle_dir = pathlib.Path(str(payload.get("split_bundle_dir") or ""))
    query_signature = payload.get("split", {}).get("query_document_signature")
    revealed_signature = payload.get("split", {}).get("revealed_typed_query_signature")

    summary: dict[str, Any] = {
        "pair_report_json": str(report_path),
        "bundle_label": split_bundle_dir.name if split_bundle_dir.name else None,
        "split_bundle_dir": str(split_bundle_dir) if split_bundle_dir else None,
        "query_document_source": payload.get("split", {}).get("query_document_source"),
        "query_document_signature": [str(item) for item in query_signature] if isinstance(query_signature, list) else [],
        "revealed_typed_query_signature": [str(item) for item in revealed_signature] if isinstance(revealed_signature, list) else [],
        "replay_divergence": payload.get("replay_vs_smart_query_replay_first_divergence"),
        "replay_lex_only_divergence": payload.get("replay_vs_smart_query_replay_lex_only_first_divergence"),
        "replay_vec_only_divergence": payload.get("replay_vs_smart_query_replay_vec_only_first_divergence"),
        "replay_shared_prefix_length": int(payload.get("replay_vs_smart_query_replay_shared_prefix_length") or 0),
        "replay_lex_only_shared_prefix_length": int(
            payload.get("replay_vs_smart_query_replay_lex_only_shared_prefix_length") or 0
        ),
        "replay_vec_only_shared_prefix_length": int(
            payload.get("replay_vs_smart_query_replay_vec_only_shared_prefix_length") or 0
        ),
        "replay_head_witness_status": payload.get("replay_head_witness_status"),
        "replay_head_witness_summary": payload.get("replay_head_witness_summary"),
    }
    for prefix, field_name in ORDER_FIELD_SPECS:
        summary[f"{prefix}_top_three"] = top_n_strings(payload.get(field_name))
    return summary


def compare_pair_summaries(active: dict[str, Any], frozen: dict[str, Any]) -> dict[str, Any]:
    relations: dict[str, str] = {}
    for prefix, _field_name in ORDER_FIELD_SPECS:
        relations[f"{prefix}_relation"] = relation(
            list(active.get(f"{prefix}_top_three") or []),
            list(frozen.get(f"{prefix}_top_three") or []),
        )

    status = "mixed_replay_sensitivity_shift"
    if (
        relations["qmd_replay_relation"] == "changed"
        and relations["smart_query_replay_relation"] == "same"
        and relations["smart_query_replay_lex_only_relation"] == "same"
        and relations["smart_query_replay_vec_only_relation"] == "same"
    ):
        status = "qmd_changes_top_three_while_smart_query_branches_stay_fixed"
    elif all(value == "same" for value in relations.values()):
        status = "active_and_frozen_top_three_orders_match_across_all_replay_branches"

    summary = (
        f"qmd replay top-three {relations['qmd_replay_relation']} "
        f"active {','.join(active.get('qmd_replay_top_three') or [])} -> "
        f"frozen {','.join(frozen.get('qmd_replay_top_three') or [])}; "
        f"smart-query replay/full={relations['smart_query_replay_relation']}, "
        f"lex={relations['smart_query_replay_lex_only_relation']}, "
        f"vec={relations['smart_query_replay_vec_only_relation']}"
    )

    return {
        "active": active,
        "frozen": frozen,
        **relations,
        "status": status,
        "summary": summary,
    }


def resolve_comparison_from_report(report_path: pathlib.Path) -> dict[str, Any]:
    payload = read_json(report_path)
    if not isinstance(payload, dict):
        raise ValueError(f"report was not a JSON object: {report_path}")

    embedded = payload.get("active_vs_frozen_replay_sensitivity")
    if isinstance(embedded, dict):
        return embedded

    embedded_json_path = resolve_report_path(
        payload.get("active_vs_frozen_replay_sensitivity_json"),
        base_path=report_path,
    )
    if embedded_json_path is not None and embedded_json_path.exists():
        comparison = read_json(embedded_json_path)
        if not isinstance(comparison, dict):
            raise ValueError(
                "active_vs_frozen_replay_sensitivity_json did not point to a JSON object: "
                f"{embedded_json_path}"
            )
        return comparison

    active_path = resolve_report_path(payload.get("pair_report_json"), base_path=report_path)
    frozen_path = resolve_report_path(payload.get("frozen_pair_report_json"), base_path=report_path)
    if active_path is None or frozen_path is None:
        raise ValueError(
            "report JSON did not carry active_vs_frozen_replay_sensitivity, "
            "active_vs_frozen_replay_sensitivity_json, or pair_report_json + "
            "frozen_pair_report_json"
        )

    return compare_pair_summaries(
        summarize_pair_report(active_path),
        summarize_pair_report(frozen_path),
    )


def render_human_summary(comparison: dict[str, Any]) -> str:
    active = comparison["active"]
    frozen = comparison["frozen"]
    lines = [
        f"status: {comparison['status']}",
        f"active bundle: {active.get('bundle_label')}",
        f"frozen bundle: {frozen.get('bundle_label')}",
        f"active query signature: {', '.join(active.get('query_document_signature') or []) or '<none>'}",
        f"frozen query signature: {', '.join(frozen.get('query_document_signature') or []) or '<none>'}",
        (
            "qmd replay top-three: "
            f"active={','.join(active.get('qmd_replay_top_three') or []) or '<none>'}; "
            f"frozen={','.join(frozen.get('qmd_replay_top_three') or []) or '<none>'}; "
            f"relation={comparison['qmd_replay_relation']}"
        ),
        (
            "smart-query replay top-three: "
            f"active={','.join(active.get('smart_query_replay_top_three') or []) or '<none>'}; "
            f"frozen={','.join(frozen.get('smart_query_replay_top_three') or []) or '<none>'}; "
            f"relation={comparison['smart_query_replay_relation']}"
        ),
        (
            "smart-query replay lex-only top-three: "
            f"active={','.join(active.get('smart_query_replay_lex_only_top_three') or []) or '<none>'}; "
            f"frozen={','.join(frozen.get('smart_query_replay_lex_only_top_three') or []) or '<none>'}; "
            f"relation={comparison['smart_query_replay_lex_only_relation']}"
        ),
        (
            "smart-query replay vec-only top-three: "
            f"active={','.join(active.get('smart_query_replay_vec_only_top_three') or []) or '<none>'}; "
            f"frozen={','.join(frozen.get('smart_query_replay_vec_only_top_three') or []) or '<none>'}; "
            f"relation={comparison['smart_query_replay_vec_only_relation']}"
        ),
        f"active replay divergence: {active.get('replay_divergence')}",
        f"active lex-only replay divergence: {active.get('replay_lex_only_divergence')}",
        f"active vec-only replay divergence: {active.get('replay_vec_only_divergence')}",
        f"active replay head witness: {active.get('replay_head_witness_summary') or '<none>'}",
        f"summary: {comparison['summary']}",
    ]
    return "\n".join(lines)


def main() -> int:
    args = parse_args()
    if args.report_json:
        comparison = resolve_comparison_from_report(
            pathlib.Path(args.report_json).expanduser().resolve(strict=False)
        )
    else:
        active_path = pathlib.Path(args.active_pair_report_json).expanduser().resolve(strict=False)
        frozen_path = pathlib.Path(args.frozen_pair_report_json).expanduser().resolve(strict=False)
        comparison = compare_pair_summaries(
            summarize_pair_report(active_path),
            summarize_pair_report(frozen_path),
        )

    if args.write_json:
        write_json(pathlib.Path(args.write_json).expanduser().resolve(strict=False), comparison)

    if args.json:
        print(json.dumps(comparison, indent=2))
    else:
        print(render_human_summary(comparison))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
