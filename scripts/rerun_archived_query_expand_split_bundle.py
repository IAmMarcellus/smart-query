#!/usr/bin/env python3
"""Rebuild smart-query outputs for an archived query-expand side-by-side bundle.

This reconstructs the archived corpus from the captured qmd sqlite state, rebuilds the
current smart-query embedding state, reruns the archived smart-query commands with the
current binary, and writes a refreshed split bundle copy.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from typing import Any

REQUIRED_COMMAND_LABELS = (
    "smart-query",
    "smart-query-replay",
    "smart-query-replay-lex-only",
    "smart-query-replay-vec-only",
)
SQLITE_STATE_RELATIVE_PATH = pathlib.Path("qmd-state-after-default-query/index.sqlite")
TOP_LEVEL_SUMMARY_RELATIVE_PATH = pathlib.Path("summary.json")


@dataclass(frozen=True)
class ArchivedDocument:
    collection: str
    relative_path: pathlib.Path
    title: str | None
    body: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Rebuild the smart-query command captures inside an archived query-expand split bundle "
            "using the current smart-query binary."
        )
    )
    parser.add_argument("bundle_dir", help="Path to the archived split bundle directory")
    parser.add_argument(
        "--output-bundle-dir",
        help=(
            "Where to write the refreshed bundle copy. Defaults to a new temp directory that copies "
            "the archived bundle and overwrites the smart-query command captures."
        ),
    )
    parser.add_argument(
        "--smart-query-bin",
        default="target/debug/smart-query",
        help="Path to the current smart-query binary to run (default: target/debug/smart-query)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Delete --output-bundle-dir first if it already exists.",
    )
    parser.add_argument(
        "--keep-workspace",
        action="store_true",
        help="Preserve the temporary reconstructed workspace and print its path in the final JSON report.",
    )
    return parser.parse_args()


def read_json(path: pathlib.Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: pathlib.Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")


def sha256_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def first_divergence(reference: list[str], observed: list[str]) -> str:
    limit = min(len(reference), len(observed))
    for index in range(limit):
        if reference[index] != observed[index]:
            return f"#{index + 1}: {reference[index]} != {observed[index]}"
    if len(reference) != len(observed):
        next_index = limit + 1
        reference_value = reference[limit] if len(reference) > limit else "<end>"
        observed_value = observed[limit] if len(observed) > limit else "<end>"
        return f"#{next_index}: {reference_value} != {observed_value}"
    return "none"


def extract_command_args(command_summary: dict[str, Any]) -> list[str]:
    raw_argv = command_summary.get("command_argv_effective") or command_summary.get("command_argv_raw")
    if not isinstance(raw_argv, list) or len(raw_argv) < 2:
        raise ValueError("command summary does not carry a runnable argv")
    argv = [str(value) for value in raw_argv]
    return argv[1:]


def parse_smart_query_order_from_stdout(stdout: str) -> list[str]:
    payload = json.loads(stdout)
    if not isinstance(payload, list):
        raise ValueError("smart-query stdout was not a JSON list")
    order: list[str] = []
    for entry in payload:
        if not isinstance(entry, dict):
            continue
        source = entry.get("source")
        if isinstance(source, dict):
            source_path = source.get("path")
            if isinstance(source_path, str) and source_path:
                order.append(source_path)
                continue
        file_path = entry.get("file")
        if isinstance(file_path, str) and file_path:
            order.append(file_path)
    return order


def load_archived_documents(sqlite_path: pathlib.Path) -> tuple[str, str, list[ArchivedDocument]]:
    connection = sqlite3.connect(sqlite_path)
    connection.row_factory = sqlite3.Row
    try:
        collection_row = connection.execute(
            "SELECT name, pattern FROM store_collections ORDER BY rowid LIMIT 1"
        ).fetchone()
        if collection_row is not None:
            collection = str(collection_row["name"])
            glob = str(collection_row["pattern"] or "**/*.md")
        else:
            fallback = connection.execute(
                "SELECT collection FROM documents WHERE active = 1 ORDER BY id LIMIT 1"
            ).fetchone()
            if fallback is None:
                raise ValueError(f"no active documents found in {sqlite_path}")
            collection = str(fallback["collection"])
            glob = "**/*.md"

        rows = connection.execute(
            """
            SELECT documents.collection, documents.path, documents.title, content.doc
            FROM documents
            JOIN content ON content.hash = documents.hash
            WHERE documents.active = 1
            ORDER BY documents.path ASC
            """
        ).fetchall()
        if not rows:
            raise ValueError(f"no active documents found in {sqlite_path}")

        documents = [
            ArchivedDocument(
                collection=str(row["collection"]),
                relative_path=pathlib.Path(str(row["path"])),
                title=str(row["title"]) if row["title"] is not None else None,
                body=str(row["doc"]),
            )
            for row in rows
        ]
        return collection, glob, documents
    finally:
        connection.close()


def build_runtime_env(cwd: pathlib.Path) -> dict[str, str]:
    env = {}
    for key in ("HOME", "LANG", "PATH", "TMPDIR"):
        value = os.environ.get(key)
        if value:
            env[key] = value
    env["PWD"] = str(cwd)
    env["STDIN_CONTEXT"] = "null"
    env["STDOUT_CONTEXT"] = "pipe"
    env["STDERR_CONTEXT"] = "pipe"
    return env


def write_reconstructed_workspace(
    workspace_dir: pathlib.Path,
    *,
    collection: str,
    glob: str,
    documents: list[ArchivedDocument],
) -> None:
    corpus_root = workspace_dir / "fixtures" / "corpus"
    state_root = workspace_dir / "state"
    corpus_root.mkdir(parents=True, exist_ok=True)
    state_root.mkdir(parents=True, exist_ok=True)

    for document in documents:
        target_path = corpus_root / document.relative_path
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_text(document.body, encoding="utf-8")

    collections_payload = {
        "collections": [
            {
                "name": collection,
                "root": "fixtures/corpus",
                "display_root": ".",
                "glob": glob,
            }
        ]
    }
    write_json(state_root / "collections.json", collections_payload)


def resolve_output_bundle_dir(
    source_bundle_dir: pathlib.Path,
    output_bundle_dir: str | None,
    *,
    force: bool,
) -> pathlib.Path:
    if output_bundle_dir is None:
        temp_root = pathlib.Path(tempfile.mkdtemp(prefix=f"{source_bundle_dir.name}-current-rerun-"))
        destination = temp_root / source_bundle_dir.name
    else:
        destination = pathlib.Path(output_bundle_dir).expanduser().resolve(strict=False)

    if destination.exists():
        if not force:
            raise FileExistsError(f"output bundle dir already exists: {destination}")
        shutil.rmtree(destination)

    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source_bundle_dir, destination)
    return destination


def run_command(
    *,
    argv: list[str],
    cwd: pathlib.Path,
    command_binary_summary: dict[str, Any],
) -> tuple[dict[str, Any], str, str]:
    completed = subprocess.run(
        argv,
        cwd=cwd,
        capture_output=True,
        text=True,
        env={**os.environ, "PWD": str(cwd)},
        check=False,
    )
    stdout = completed.stdout
    stderr = completed.stderr
    runtime_env = build_runtime_env(cwd)
    summary = {
        "success": completed.returncode == 0,
        "exit_code": completed.returncode,
        "command_argv_raw": argv,
        "command_argv_effective": argv,
        "command_argv": argv,
        "command_binary": command_binary_summary,
        "invocation_cwd": str(cwd),
        "runtime_env": runtime_env,
        "qmd_env": None,
        "trimmed_stdout": stdout,
        "trimmed_stderr": stderr,
    }
    return summary, stdout, stderr


def write_command_capture_artifact(
    bundle_dir: pathlib.Path,
    label: str,
    summary: dict[str, Any],
    stdout: str,
    stderr: str,
) -> None:
    target_dir = bundle_dir / label
    target_dir.mkdir(parents=True, exist_ok=True)
    (target_dir / "stdout.txt").write_text(stdout, encoding="utf-8")
    (target_dir / "stderr.txt").write_text(stderr, encoding="utf-8")
    write_json(target_dir / "summary.json", summary)


def update_top_level_summary(bundle_dir: pathlib.Path, refreshed_orders: dict[str, list[str]]) -> None:
    summary_path = bundle_dir / TOP_LEVEL_SUMMARY_RELATIVE_PATH
    payload = read_json(summary_path)
    if not isinstance(payload, dict):
        raise ValueError(f"top-level summary was not a JSON object: {summary_path}")

    for key, order in refreshed_orders.items():
        payload[key] = order

    qmd_replay_order = [str(value) for value in (payload.get("qmd_replay_order") or [])]
    smart_query_replay_order = [str(value) for value in refreshed_orders.get("smart_query_replay_order", [])]
    payload["qmd_vs_smart_query_replay_first_divergence"] = first_divergence(
        qmd_replay_order,
        smart_query_replay_order,
    )
    write_json(summary_path, payload)


def refresh_bundle(
    *,
    source_bundle_dir: pathlib.Path,
    output_bundle_dir: pathlib.Path,
    smart_query_bin: pathlib.Path,
    keep_workspace: bool,
) -> dict[str, Any]:
    sqlite_path = source_bundle_dir / SQLITE_STATE_RELATIVE_PATH
    if not sqlite_path.exists():
        raise FileNotFoundError(f"missing archived qmd sqlite snapshot: {sqlite_path}")

    collection, glob, documents = load_archived_documents(sqlite_path)

    workspace_manager: tempfile.TemporaryDirectory[str] | None = None
    if keep_workspace:
        workspace_dir = pathlib.Path(tempfile.mkdtemp(prefix=f"{source_bundle_dir.name}-workspace-"))
    else:
        workspace_manager = tempfile.TemporaryDirectory(prefix=f"{source_bundle_dir.name}-workspace-")
        workspace_dir = pathlib.Path(workspace_manager.name)

    try:
        write_reconstructed_workspace(
            workspace_dir,
            collection=collection,
            glob=glob,
            documents=documents,
        )

        binary_summary = {
            "requested_path": str(smart_query_bin),
            "program": str(smart_query_bin),
            "resolved_path": str(smart_query_bin.resolve(strict=True)),
            "canonical_path": str(smart_query_bin.resolve(strict=True)),
            "sha256": sha256_file(smart_query_bin),
            "size_bytes": smart_query_bin.stat().st_size,
        }

        embed_argv = [str(smart_query_bin), "embed", "--collection", collection]
        embed_summary, embed_stdout, embed_stderr = run_command(
            argv=embed_argv,
            cwd=workspace_dir,
            command_binary_summary=binary_summary,
        )
        if not embed_summary["success"]:
            raise RuntimeError(
                "failed to rebuild embeddings for reconstructed workspace:\n"
                f"stdout:\n{embed_stdout}\n\n"
                f"stderr:\n{embed_stderr}"
            )

        refreshed_orders: dict[str, list[str]] = {}
        command_reports: dict[str, Any] = {}
        order_key_by_label = {
            "smart-query": "smart_query_order",
            "smart-query-replay": "smart_query_replay_order",
            "smart-query-replay-lex-only": "smart_query_replay_lex_only_order",
            "smart-query-replay-vec-only": "smart_query_replay_vec_only_order",
        }

        for label in REQUIRED_COMMAND_LABELS:
            source_summary_path = source_bundle_dir / label / "summary.json"
            if not source_summary_path.exists():
                raise FileNotFoundError(f"missing archived command capture: {source_summary_path}")
            source_summary = read_json(source_summary_path)
            if not isinstance(source_summary, dict):
                raise ValueError(f"invalid archived command capture summary: {source_summary_path}")
            argv = [str(smart_query_bin), *extract_command_args(source_summary)]
            command_summary, stdout, stderr = run_command(
                argv=argv,
                cwd=workspace_dir,
                command_binary_summary=binary_summary,
            )
            write_command_capture_artifact(output_bundle_dir, label, command_summary, stdout, stderr)
            order = parse_smart_query_order_from_stdout(stdout) if command_summary["success"] else []
            refreshed_orders[order_key_by_label[label]] = order
            command_reports[label] = {
                "success": command_summary["success"],
                "exit_code": command_summary["exit_code"],
                "order": order,
            }

        update_top_level_summary(output_bundle_dir, refreshed_orders)

        return {
            "source_bundle_dir": str(source_bundle_dir),
            "output_bundle_dir": str(output_bundle_dir),
            "workspace_dir": str(workspace_dir) if keep_workspace else None,
            "collection": collection,
            "glob": glob,
            "document_count": len(documents),
            "embed": {
                "success": embed_summary["success"],
                "exit_code": embed_summary["exit_code"],
            },
            "commands": command_reports,
        }
    finally:
        if workspace_manager is not None:
            workspace_manager.cleanup()


def main() -> int:
    args = parse_args()
    source_bundle_dir = pathlib.Path(args.bundle_dir).expanduser().resolve(strict=True)
    smart_query_bin = pathlib.Path(args.smart_query_bin).expanduser().resolve(strict=True)
    output_bundle_dir = resolve_output_bundle_dir(
        source_bundle_dir,
        args.output_bundle_dir,
        force=args.force,
    )

    try:
        report = refresh_bundle(
            source_bundle_dir=source_bundle_dir,
            output_bundle_dir=output_bundle_dir,
            smart_query_bin=smart_query_bin,
            keep_workspace=args.keep_workspace,
        )
    except Exception as error:  # pragma: no cover - surfaced to CLI
        print(f"error: {error}", file=sys.stderr)
        return 1

    json.dump(report, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
