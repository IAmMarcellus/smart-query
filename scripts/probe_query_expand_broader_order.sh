#!/usr/bin/env bash
set -euo pipefail

RUNS="${1:-${QUERY_EXPAND_BROADER_PROBE_RUNS:-5}}"
if ! [[ "$RUNS" =~ ^[0-9]+$ ]] || [ "$RUNS" -lt 1 ]; then
  echo "expected a positive integer run count, got: $RUNS" >&2
  exit 1
fi

if ! command -v qmd >/dev/null 2>&1; then
  echo "qmd is required on PATH for this probe" >&2
  exit 1
fi

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SMART_QUERY_BIN="$ROOT/target/debug/smart-query"
QUERY="expand: retrieval"
SMART_QUERY_RUNS_ROOT="$(mktemp -d)"
QMD_RUNS_ROOT="$(mktemp -d)"
ORIGINAL_HOME="${HOME:-}"
ORIGINAL_XDG_CACHE_HOME="${XDG_CACHE_HOME:-}"
SHARED_QMD_MODELS_DIR=""
if [ -n "$ORIGINAL_XDG_CACHE_HOME" ] && [ -d "$ORIGINAL_XDG_CACHE_HOME/qmd/models" ]; then
  SHARED_QMD_MODELS_DIR="$ORIGINAL_XDG_CACHE_HOME/qmd/models"
elif [ -n "$ORIGINAL_HOME" ] && [ -d "$ORIGINAL_HOME/.cache/qmd/models" ]; then
  SHARED_QMD_MODELS_DIR="$ORIGINAL_HOME/.cache/qmd/models"
fi
REPORT_PARENT="${QUERY_EXPAND_BROADER_REPORT_PARENT:-$ROOT/target/probe-artifacts/query-expand-broader}"
REPORT_TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
REPORT_DIR="${QUERY_EXPAND_BROADER_REPORT_DIR:-$REPORT_PARENT/$REPORT_TIMESTAMP-$$}"
REPORT_JSONL="$REPORT_DIR/probe-results.jsonl"
LATEST_LINK="$REPORT_PARENT/latest"

cleanup() {
  if [ -d "$SMART_QUERY_RUNS_ROOT" ]; then
    for run_dir in "$SMART_QUERY_RUNS_ROOT"/*; do
      [ -d "$run_dir" ] || continue
      local collection_name
      collection_name="$(basename "$run_dir")"
      (
        cd "$run_dir" >/dev/null 2>&1 || exit 0
        "$SMART_QUERY_BIN" collection remove "$collection_name" >/dev/null 2>&1 || true
        "$SMART_QUERY_BIN" cleanup >/dev/null 2>&1 || true
      )
    done
  fi

  if [ -d "$QMD_RUNS_ROOT" ]; then
    for run_dir in "$QMD_RUNS_ROOT"/*; do
      [ -d "$run_dir" ] || continue
      local collection_name
      collection_name="$(basename "$run_dir")"
      (
        cd "$run_dir" >/dev/null 2>&1 || exit 0
        run_qmd_isolated "$run_dir" qmd collection remove "$collection_name" >/dev/null 2>&1 || true
        run_qmd_isolated "$run_dir" qmd cleanup >/dev/null 2>&1 || true
      )
    done
  fi

  rm -rf "$SMART_QUERY_RUNS_ROOT" "$QMD_RUNS_ROOT"
}
trap cleanup EXIT

ensure_qmd_env_dir() {
  local run_dir="$1"
  local cache_home="$run_dir/qmd-home/.cache"
  local qmd_cache_dir="$cache_home/qmd"
  local local_models_dir="$qmd_cache_dir/models"

  mkdir -p \
    "$run_dir/qmd-home/.config" \
    "$run_dir/qmd-home/.local/share" \
    "$run_dir/qmd-home/.local/state" \
    "$qmd_cache_dir"

  if [ -n "$SHARED_QMD_MODELS_DIR" ] && [ ! -e "$local_models_dir" ]; then
    ln -s "$SHARED_QMD_MODELS_DIR" "$local_models_dir" 2>/dev/null || cp -R "$SHARED_QMD_MODELS_DIR" "$local_models_dir"
  fi
}

run_qmd_isolated() {
  local run_dir="$1"
  local cache_home="$run_dir/qmd-home/.cache"
  shift
  ensure_qmd_env_dir "$run_dir"
  (
    cd "$run_dir"
    HOME="$run_dir/qmd-home" \
    PWD="$run_dir" \
    XDG_CONFIG_HOME="$run_dir/qmd-home/.config" \
    XDG_DATA_HOME="$run_dir/qmd-home/.local/share" \
    XDG_STATE_HOME="$run_dir/qmd-home/.local/state" \
    XDG_CACHE_HOME="$cache_home" \
    SHARED_QMD_MODELS_DIR="$SHARED_QMD_MODELS_DIR" \
      "$@"
  )
}

clear_qmd_llm_cache() {
  local run_dir="$1"
  local sqlite_path="$run_dir/qmd-home/.cache/qmd/index.sqlite"
  if [ ! -f "$sqlite_path" ]; then
    return 0
  fi

  python3 - "$sqlite_path" <<'PY'
import sqlite3
import sys

sqlite_path = sys.argv[1]
connection = sqlite3.connect(sqlite_path)
try:
    connection.execute("DELETE FROM llm_cache")
    connection.commit()
finally:
    connection.close()
PY
}

capture_qmd_state_snapshot() {
  local phase="$1"
  local run_label="$2"
  local workdir="$3"
  local collection_name="$4"
  local snapshot_dir="$REPORT_DIR/qmd-state/$phase/$run_label"

  mkdir -p "$snapshot_dir"

  python3 - "$phase" "$run_label" "$workdir" "$collection_name" "$snapshot_dir" <<'PY' >> "$REPORT_JSONL"
import hashlib
import json
import os
import pathlib
import shutil
import sqlite3
import struct
import sys

phase, run_label, workdir, collection_name, snapshot_dir = sys.argv[1:6]
qmd_home = pathlib.Path(workdir) / "qmd-home"
config_path = qmd_home / ".config/qmd/index.yml"
cache_root = qmd_home / ".cache/qmd"
index_path = cache_root / "index.sqlite"
models_path = cache_root / "models"


def normalize_text(text: str) -> str:
    return text.replace(workdir, "<workdir>").replace(collection_name, "<collection>")


def normalize_value(value):
    if isinstance(value, str):
        return normalize_text(value)
    if isinstance(value, list):
        return [normalize_value(item) for item in value]
    if isinstance(value, dict):
        return {
            normalize_text(str(key)) if isinstance(key, str) else key: normalize_value(item)
            for key, item in value.items()
        }
    return value


def digest_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def digest_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def shared_qmd_models_source() -> str | None:
    cache_home = os.environ.get("XDG_CACHE_HOME")
    if cache_home:
        candidate = pathlib.Path(cache_home) / "qmd/models"
        if candidate.exists():
            return str(candidate)

    home = os.environ.get("HOME")
    if home:
        candidate = pathlib.Path(home) / ".cache/qmd/models"
        if candidate.exists():
            return str(candidate)

    return None


def parse_simple_scalar(raw: str):
    value = raw.strip()
    if not value:
        return ""
    if value in {"null", "Null", "NULL", "~"}:
        return None
    if value in {"true", "True", "TRUE"}:
        return True
    if value in {"false", "False", "FALSE"}:
        return False
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        return value[1:-1]
    return value


def simple_yaml_load(text: str):
    root = {}
    stack = [(-1, root)]

    for raw_line in text.splitlines():
        if not raw_line.strip() or raw_line.lstrip().startswith("#"):
            continue

        indent = len(raw_line) - len(raw_line.lstrip(" "))
        line = raw_line.strip()
        if ":" not in line:
            continue

        key, remainder = line.split(":", 1)
        key = key.strip()
        remainder = remainder.strip()

        while stack and indent <= stack[-1][0]:
            stack.pop()

        parent = stack[-1][1]
        if remainder == "":
            node = {}
            parent[key] = node
            stack.append((indent, node))
        else:
            parent[key] = parse_simple_scalar(remainder)

    return root


def load_yaml_mapping(text: str):
    try:
        import yaml  # type: ignore
    except ModuleNotFoundError:
        yaml = None

    if yaml is not None:
        loaded = yaml.safe_load(text)
        return loaded if loaded is not None else {}

    return simple_yaml_load(text)


def normalize_expansion_step(step: str):
    lower = step.lower().strip()
    prefix, sep, body = lower.partition(":")
    if not sep:
        return lower

    tokens = set(__import__("re").findall(r"[a-z0-9]+", body))
    markers = []
    if "definition" in tokens:
        markers.append("definition")
    if "importance" in tokens:
        markers.append("importance")
    if "retrieval" in tokens:
        markers.append("retrieval")
    if "research" in tokens:
        markers.append("research")
    if "context" in tokens or "contexts" in tokens:
        markers.append("contexts")
    if "data" in tokens or "processing" in tokens:
        markers.append("data")
    if "application" in tokens or "applications" in tokens:
        markers.append("applications")
    if "significance" in tokens:
        markers.append("significance")
    if "effective" in tokens or "efficient" in tokens or "efficiency" in tokens:
        markers.append("efficiency")
    if "development" in tokens or "modern" in tokens:
        markers.append("development")
    if "future" in tokens or "ethical" in tokens or "debates" in tokens or "topic" in tokens:
        markers.append("speculative")
    if "understanding" in tokens:
        markers.append("understanding")
    if "retrieving" in tokens:
        markers.append("retrieving")

    if not markers:
        markers.append("other")

    return f"{prefix}:{'+'.join(markers)}"


def normalize_expansion_signature(prelude):
    if not prelude:
        return []
    return [normalize_expansion_step(step) for step in prelude]


def preview_text(text: str, limit: int = 240) -> str:
    compact = " ".join(text.split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 3] + "..."


def summarize_llm_result(value):
    if isinstance(value, dict) and "bytes_sha256" in value:
        return {
            "kind": "bytes",
            "bytes_sha256": value["bytes_sha256"],
            "size": value["size"],
        }

    if not isinstance(value, str):
        return {
            "kind": "other",
            "value": value,
        }

    result_text = value
    result_sha256 = digest_text(result_text)

    try:
        parsed = json.loads(result_text)
    except json.JSONDecodeError:
        parsed = None

    if isinstance(parsed, list):
        query_plan = []
        for item in parsed:
            if not isinstance(item, dict):
                query_plan = []
                break
            kind = item.get("type")
            query = item.get("query")
            if not isinstance(kind, str) or not isinstance(query, str):
                query_plan = []
                break
            query_plan.append(f"{kind}: {query}")

        if query_plan:
            return {
                "kind": "typed-query-plan",
                "result_sha256": result_sha256,
                "query_plan": query_plan,
                "query_signature": normalize_expansion_signature(query_plan),
                "preview": preview_text(" | ".join(query_plan)),
            }

        return {
            "kind": "json",
            "result_sha256": result_sha256,
            "preview": preview_text(result_text),
        }

    try:
        numeric_value = float(result_text)
    except ValueError:
        numeric_value = None

    if numeric_value is not None:
        return {
            "kind": "numeric-text",
            "result_sha256": result_sha256,
            "numeric_value": numeric_value,
            "preview": result_text,
        }

    return {
        "kind": "text",
        "result_sha256": result_sha256,
        "preview": preview_text(result_text),
    }


def digest_llm_result(value):
    if isinstance(value, str):
        return digest_text(value)
    return digest_text(json.dumps(value, sort_keys=True, ensure_ascii=False))


def digest_json(value):
    return digest_text(json.dumps(value, sort_keys=True, ensure_ascii=False))


def llm_cache_preserved_input_fields(row):
    return {
        key: row[key]
        for key in sorted(row)
        if key not in {"rowid", "hash", "created_at", "result"}
    }


def summarize_llm_cache_preserved_input_value(value):
    if isinstance(value, dict) and "bytes_sha256" in value:
        return {
            "kind": "bytes",
            "bytes_sha256": value["bytes_sha256"],
            "size": value.get("size"),
        }

    if isinstance(value, str):
        summary = {
            "kind": "text",
            "digest": digest_text(value),
            "preview": preview_text(value),
        }
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            parsed = None
        if parsed is not None:
            normalized = json.dumps(parsed, sort_keys=True, ensure_ascii=False)
            summary["kind"] = "json-text"
            summary["normalized_digest"] = digest_text(normalized)
            summary["preview"] = preview_text(normalized)
        return summary

    if isinstance(value, (dict, list)):
        normalized = json.dumps(value, sort_keys=True, ensure_ascii=False)
        return {
            "kind": "json",
            "digest": digest_text(normalized),
            "preview": preview_text(normalized),
        }

    if value is None:
        return {"kind": "null"}

    return {
        "kind": type(value).__name__,
        "value": value,
    }


def summarize_llm_cache_preserved_input_fields(fields):
    return {
        key: summarize_llm_cache_preserved_input_value(value)
        for key, value in fields.items()
    }


def summarize_models_manifest_file_entry(root: pathlib.Path, path: pathlib.Path):
    raw_bytes = path.read_bytes()
    return {
        "path": path.relative_to(root).as_posix(),
        "kind": "file",
        "size": path.stat().st_size,
        "sha256": digest_bytes(raw_bytes),
    }


def collect_models_manifest_entries(root: pathlib.Path, current: pathlib.Path | None = None):
    current = root if current is None else current
    manifest = []
    for path in sorted(current.iterdir(), key=lambda item: item.name):
        relative = path.relative_to(root).as_posix()
        if path.is_symlink():
            manifest.append({
                "path": relative,
                "kind": "symlink",
                "target": normalize_text(os.readlink(path)),
            })
            continue

        if path.is_dir():
            manifest.append({
                "path": relative,
                "kind": "dir",
            })
            manifest.extend(collect_models_manifest_entries(root, path))
            continue

        manifest.append(summarize_models_manifest_file_entry(root, path))

    return manifest


def models_summary(path: pathlib.Path):
    if not path.exists() and not path.is_symlink():
        return {
            "exists": False,
            "mode": "missing",
            "kind": "missing",
            "target": None,
            "entries": [],
        }

    if path.is_symlink():
        target = os.readlink(path)
        entries = []
        try:
            resolved = path.resolve()
        except OSError:
            resolved = None
        if resolved and resolved.exists() and resolved.is_dir():
            entries = collect_models_manifest_entries(resolved)
        elif resolved and resolved.exists() and resolved.is_file():
            entries = [summarize_models_manifest_file_entry(resolved.parent, resolved)]
        return {
            "exists": True,
            "mode": "symlink",
            "kind": "symlink",
            "path": normalize_text(str(path)),
            "target": normalize_text(target),
            "entries": entries,
        }

    if path.is_dir():
        return {
            "exists": True,
            "mode": "directory",
            "kind": "dir",
            "path": normalize_text(str(path)),
            "target": None,
            "entries": collect_models_manifest_entries(path),
        }

    return {
        "exists": True,
        "mode": "other",
        "kind": "file",
        "path": normalize_text(str(path)),
        "target": None,
        "size": path.stat().st_size,
        "entries": [],
    }


def manifest_entries(root: pathlib.Path, *, skip_roots: list[pathlib.Path] | None = None):
    skip_roots = [path.resolve() for path in (skip_roots or [])]
    manifest = []
    for current_root, dirs, files in os.walk(root, topdown=True, followlinks=False):
        dirs.sort()
        files.sort()
        root_path = pathlib.Path(current_root)

        filtered_dirs = []
        for dirname in dirs:
            full_path = root_path / dirname
            try:
                resolved_path = full_path.resolve()
            except OSError:
                resolved_path = full_path
            if any(resolved_path == skip_root or skip_root in resolved_path.parents for skip_root in skip_roots):
                continue
            filtered_dirs.append(dirname)
        dirs[:] = filtered_dirs

        pruned_dirs = []
        for dirname in dirs:
            full_path = root_path / dirname
            rel = full_path.relative_to(root).as_posix()
            if rel == ".cache/qmd/models":
                if full_path.is_symlink():
                    manifest.append({
                        "path": rel,
                        "type": "symlink",
                        "target": normalize_text(os.readlink(full_path)),
                    })
                else:
                    manifest.append({
                        "path": rel,
                        "type": "dir",
                    })
                continue

            if full_path.is_symlink():
                manifest.append({
                    "path": rel,
                    "type": "symlink",
                    "target": normalize_text(os.readlink(full_path)),
                })
                continue

            manifest.append({
                "path": rel,
                "type": "dir",
            })
            pruned_dirs.append(dirname)

        dirs[:] = pruned_dirs

        for filename in files:
            full_path = root_path / filename
            try:
                resolved_path = full_path.resolve()
            except OSError:
                resolved_path = full_path
            if any(resolved_path == skip_root or skip_root in resolved_path.parents for skip_root in skip_roots):
                continue
            rel = full_path.relative_to(root).as_posix()
            if full_path.is_symlink():
                manifest.append({
                    "path": rel,
                    "type": "symlink",
                    "target": normalize_text(os.readlink(full_path)),
                })
                continue

            raw_bytes = full_path.read_bytes()
            entry = {
                "path": rel,
                "type": "file",
                "size": full_path.stat().st_size,
                "sha256": digest_bytes(raw_bytes),
                "raw_sha256": digest_bytes(raw_bytes),
            }
            if full_path.suffix in {".json", ".jsonl", ".txt", ".yml", ".yaml"}:
                try:
                    raw_text = raw_bytes.decode("utf-8")
                except UnicodeDecodeError:
                    pass
                else:
                    normalized_text = normalize_text(raw_text)
                    entry["normalized_sha256"] = digest_text(normalized_text)
            manifest.append(entry)

    manifest.sort(key=lambda item: (item["path"], item["type"]))
    return manifest


def sqlite_summary(path: pathlib.Path):
    if not path.exists():
        return {
            "exists": False,
            "size": None,
            "tables": [],
            "row_counts": {},
            "row_count_errors": {},
            "page_count": None,
            "page_size": None,
        }

    summary = {
        "exists": True,
        "size": path.stat().st_size,
        "tables": [],
        "table_rows": {},
        "row_counts": {},
        "row_count_errors": {},
        "page_count": None,
        "page_size": None,
    }

    connection = sqlite3.connect(path)
    try:
        def decode_u64_le_values(blob: bytes):
            if len(blob) % 8 != 0:
                return []
            return [
                value[0]
                for value in struct.iter_unpack("<Q", blob)
            ]

        def decode_set_bit_positions(blob: bytes):
            positions = []
            for byte_index, byte in enumerate(blob):
                for bit_index in range(8):
                    if (byte >> bit_index) & 1:
                        positions.append(byte_index * 8 + bit_index)
            return positions

        def digest_json(value):
            return digest_text(json.dumps(value, sort_keys=True, ensure_ascii=False))

        def summarize_blob(table_name: str, column: str, value: bytes):
            summary = {
                "bytes_sha256": digest_bytes(value),
                "size": len(value),
            }
            if table_name == "vectors_vec_chunks" and column == "validity":
                set_bits = decode_set_bit_positions(value)
                summary.update({
                    "encoding": "bitset-lsb",
                    "set_bit_count": len(set_bits),
                    "set_bit_positions_prefix": set_bits[:16],
                })
            elif table_name == "vectors_vec_chunks" and column == "rowids":
                values = decode_u64_le_values(value)
                nonzero_values = [item for item in values if item != 0]
                summary.update({
                    "encoding": "u64le-array",
                    "u64_count": len(values),
                    "nonzero_count": len(nonzero_values),
                    "nonzero_values_prefix": nonzero_values[:16],
                })
            return summary

        def extract_table_rows(table_name: str):
            columns = [
                row[1]
                for row in connection.execute(
                    f'PRAGMA table_info("{table_name}")'
                )
            ]
            rows = []
            quoted = '"' + table_name.replace('"', '""') + '"'
            select_columns = columns
            query = f"SELECT * FROM {quoted} ORDER BY rowid"
            if not any(column.lower() == "rowid" for column in columns):
                select_columns = ["rowid", *columns]
                query = f"SELECT rowid, * FROM {quoted} ORDER BY rowid"
            for row in connection.execute(query):
                normalized = {}
                for column, value in zip(select_columns, row):
                    if isinstance(value, str):
                        normalized[column] = normalize_text(value)
                    elif isinstance(value, bytes):
                        normalized[column] = summarize_blob(table_name, column, value)
                    else:
                        normalized[column] = value
                rows.append(normalized)
            return select_columns, rows

        def capture_vector_index_semantics():
            tables = set(summary["tables"])
            if "vectors_vec_chunks" not in tables or "vectors_vec_vector_chunks00" not in tables:
                return {
                    "exists": False,
                    "chunks": [],
                }

            vector_bytes_by_rowid = {
                rowid: vectors
                for rowid, vectors in connection.execute(
                    'SELECT rowid, vectors FROM "vectors_vec_vector_chunks00" ORDER BY rowid'
                )
            }
            chunks = []
            aggregate_rowids = []
            aggregate_rowid_vectors = []
            for rowid, chunk_id, chunk_size, validity_blob, rowids_blob in connection.execute(
                'SELECT rowid, chunk_id, size, validity, rowids FROM "vectors_vec_chunks" ORDER BY rowid'
            ):
                rowid_values = decode_u64_le_values(rowids_blob)
                nonzero_pairs = [
                    {"slot": slot, "rowid": rowid_value}
                    for slot, rowid_value in enumerate(rowid_values)
                    if rowid_value != 0
                ]
                validity_positions = decode_set_bit_positions(validity_blob)
                vector_blob = vector_bytes_by_rowid.get(rowid)
                slot_width = None
                ordered_rowid_vectors = []
                if vector_blob and rowid_values and len(vector_blob) % len(rowid_values) == 0:
                    slot_width = len(vector_blob) // len(rowid_values)
                    for pair in nonzero_pairs:
                        start = pair["slot"] * slot_width
                        end = start + slot_width
                        ordered_rowid_vectors.append({
                            **pair,
                            "vector_bytes_sha256": digest_bytes(vector_blob[start:end]),
                        })
                sorted_rowid_vectors = sorted(
                    ordered_rowid_vectors,
                    key=lambda item: (item["rowid"], item["vector_bytes_sha256"]),
                )
                aggregate_rowids.extend(pair["rowid"] for pair in nonzero_pairs)
                aggregate_rowid_vectors.extend(sorted_rowid_vectors)
                chunks.append({
                    "rowid": rowid,
                    "chunk_id": chunk_id,
                    "chunk_size": chunk_size,
                    "slot_count": len(rowid_values),
                    "validity": {
                        "size_bytes": len(validity_blob),
                        "bytes_sha256": digest_bytes(validity_blob),
                        "set_bit_count": len(validity_positions),
                        "set_bit_positions_prefix": validity_positions[:16],
                        "set_bit_positions_digest": digest_json(validity_positions),
                    },
                    "rowids": {
                        "size_bytes": len(rowids_blob),
                        "bytes_sha256": digest_bytes(rowids_blob),
                        "u64_count": len(rowid_values),
                        "nonzero_count": len(nonzero_pairs),
                        "nonzero_slot_indices_prefix": [pair["slot"] for pair in nonzero_pairs[:16]],
                        "nonzero_values_prefix": [pair["rowid"] for pair in nonzero_pairs[:16]],
                        "nonzero_slot_indices_digest": digest_json([pair["slot"] for pair in nonzero_pairs]),
                        "nonzero_values_digest": digest_json([pair["rowid"] for pair in nonzero_pairs]),
                    },
                    "validity_matches_nonzero_slots": validity_positions == [pair["slot"] for pair in nonzero_pairs],
                    "vectors": {
                        "size_bytes": len(vector_blob) if vector_blob else None,
                        "bytes_sha256": digest_bytes(vector_blob) if vector_blob else None,
                        "slot_width_bytes": slot_width,
                        "slot_count_matches_rowids": bool(vector_blob and rowid_values and len(vector_blob) % len(rowid_values) == 0),
                        "ordered_nonzero_rowid_vector_signature": digest_json(ordered_rowid_vectors),
                        "sorted_nonzero_rowid_vector_signature": digest_json(sorted_rowid_vectors),
                        "ordered_nonzero_rowid_vector_pairs_prefix": ordered_rowid_vectors[:8],
                        "sorted_nonzero_rowid_vector_pairs_prefix": sorted_rowid_vectors[:8],
                    },
                })

            aggregate_rowids = sorted(aggregate_rowids)
            aggregate_rowid_vectors = sorted(
                aggregate_rowid_vectors,
                key=lambda item: (item["rowid"], item["vector_bytes_sha256"]),
            )
            return {
                "exists": True,
                "chunk_count": len(chunks),
                "active_rowid_count": len(aggregate_rowids),
                "active_rowid_signature": digest_json(aggregate_rowids),
                "active_rowid_vector_signature": digest_json(aggregate_rowid_vectors),
                "active_rowids_prefix": aggregate_rowids[:16],
                "active_rowid_vectors_prefix": aggregate_rowid_vectors[:8],
                "chunks": chunks,
            }

        def store_table_summary(table_name: str):
            columns, rows = extract_table_rows(table_name)
            row_digests = [
                digest_text(json.dumps(row, sort_keys=True, ensure_ascii=False))
                for row in rows
            ]
            return {
                "columns": columns,
                "rows": rows,
                "row_digests": sorted(row_digests),
                "signature": digest_text(
                    json.dumps(sorted(row_digests), sort_keys=True, ensure_ascii=False)
                ),
            }

        summary["page_count"] = connection.execute("PRAGMA page_count").fetchone()[0]
        summary["page_size"] = connection.execute("PRAGMA page_size").fetchone()[0]
        tables = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            )
        ]
        summary["tables"] = tables
        for table in (
            "content",
            "content_vectors",
            "documents",
            "documents_fts",
            "llm_cache",
            "store_collections",
            "store_config",
            "vectors_vec",
            "vectors_vec_chunks",
            "vectors_vec_info",
            "vectors_vec_rowids",
        ):
            if table in tables:
                quoted = '"' + table.replace('"', '""') + '"'
                try:
                    summary["row_counts"][table] = connection.execute(
                        f"SELECT COUNT(*) FROM {quoted}"
                    ).fetchone()[0]
                except sqlite3.OperationalError as error:
                    summary["row_count_errors"][table] = str(error)

        summary["store_tables"] = {}
        for table_name in ("store_collections", "store_config"):
            if table_name in tables:
                summary["store_tables"][table_name] = store_table_summary(table_name)

        for table_name in (
            "content",
            "content_vectors",
            "documents",
            "vectors_vec_info",
            "vectors_vec_chunks",
            "vectors_vec_rowids",
            "vectors_vec_vector_chunks00",
        ):
            if table_name in tables:
                _, rows = extract_table_rows(table_name)
                summary["table_rows"][table_name] = rows

        summary["vector_index_semantics"] = capture_vector_index_semantics()

        if "llm_cache" in tables:
            llm_columns, llm_rows = extract_table_rows("llm_cache")
            llm_row_digests = []
            llm_result_digests = []
            llm_result_summary_digests = []
            llm_preserved_input_digests = []
            llm_preserved_input_columns = set()
            llm_cache_rows = []
            for normalized in llm_rows:
                llm_row_digests.append(
                    digest_text(json.dumps(normalized, sort_keys=True, ensure_ascii=False))
                )
                result = normalized.get("result")
                result_summary = summarize_llm_result(result)
                result_digest = digest_llm_result(result)
                result_summary_digest = digest_text(
                    json.dumps(result_summary, sort_keys=True, ensure_ascii=False)
                )
                preserved_input_fields = llm_cache_preserved_input_fields(normalized)
                preserved_input_summary = summarize_llm_cache_preserved_input_fields(
                    preserved_input_fields
                )
                preserved_input_digest = (
                    digest_text(
                        json.dumps(
                            preserved_input_fields,
                            sort_keys=True,
                            ensure_ascii=False,
                        )
                    )
                    if preserved_input_fields
                    else None
                )
                llm_result_digests.append(result_digest)
                llm_result_summary_digests.append(result_summary_digest)
                if preserved_input_digest:
                    llm_preserved_input_digests.append(preserved_input_digest)
                llm_preserved_input_columns.update(preserved_input_fields)
                llm_cache_rows.append(
                    {
                        "rowid": normalized.get("rowid"),
                        "hash": normalized.get("hash"),
                        "hash_prefix": (normalized.get("hash") or "")[:12] or None,
                        "created_at": normalized.get("created_at"),
                        "preserved_input_columns": sorted(preserved_input_fields),
                        "preserved_input_summary": preserved_input_summary,
                        "preserved_input_digest": preserved_input_digest,
                        "result": result,
                        "result_summary": result_summary,
                        "result_digest": result_digest,
                        "result_summary_digest": result_summary_digest,
                    }
                )
            summary["llm_cache_columns"] = llm_columns
            summary["llm_cache_rows"] = llm_cache_rows
            summary["llm_cache_row_digests"] = sorted(llm_row_digests)
            summary["llm_cache_signature"] = digest_text(
                json.dumps(sorted(llm_row_digests), sort_keys=True)
            )
            summary["llm_cache_preserved_input_columns"] = sorted(llm_preserved_input_columns)
            summary["llm_cache_preserved_input_digests"] = sorted(llm_preserved_input_digests)
            summary["llm_cache_preserved_input_signature"] = digest_text(
                json.dumps(sorted(llm_preserved_input_digests), sort_keys=True)
            )
            summary["llm_cache_result_digests"] = sorted(llm_result_digests)
            summary["llm_cache_result_signature"] = digest_text(
                json.dumps(sorted(llm_result_digests), sort_keys=True)
            )
            summary["llm_cache_result_summary_digests"] = sorted(llm_result_summary_digests)
            summary["llm_cache_result_summary_signature"] = digest_text(
                json.dumps(sorted(llm_result_summary_digests), sort_keys=True)
            )
    finally:
        connection.close()

    return summary


raw_config_text = None
raw_config_digest = None
normalized_config_text = None
normalized_config_digest = None
raw_config_snapshot_path = None
normalized_config_snapshot_path = None
parsed_config = None
parsed_config_digest = None
normalized_parsed_config = None
normalized_parsed_config_digest = None
parsed_config_snapshot_path = None
normalized_parsed_config_snapshot_path = None
if config_path.exists():
    raw_config_text = config_path.read_text(encoding="utf-8")
    raw_config_digest = digest_text(raw_config_text)
    normalized_config_text = normalize_text(raw_config_text)
    normalized_config_digest = digest_text(normalized_config_text)
    parsed_config = load_yaml_mapping(raw_config_text)
    parsed_config_digest = digest_text(
        json.dumps(parsed_config, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    )
    normalized_parsed_config = normalize_value(parsed_config)
    normalized_parsed_config_digest = digest_text(
        json.dumps(
            normalized_parsed_config,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
    )

    raw_config_snapshot_path = pathlib.Path(snapshot_dir) / "index.raw.yml"
    raw_config_snapshot_path.write_text(raw_config_text, encoding="utf-8")
    normalized_config_snapshot_path = pathlib.Path(snapshot_dir) / "index.normalized.yml"
    normalized_config_snapshot_path.write_text(normalized_config_text, encoding="utf-8")
    parsed_config_snapshot_path = pathlib.Path(snapshot_dir) / "index.parsed.json"
    parsed_config_snapshot_path.write_text(
        json.dumps(parsed_config, indent=2, sort_keys=True, ensure_ascii=False),
        encoding="utf-8",
    )
    normalized_parsed_config_snapshot_path = pathlib.Path(snapshot_dir) / "index.parsed.normalized.json"
    normalized_parsed_config_snapshot_path.write_text(
        json.dumps(
            normalized_parsed_config,
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

models = models_summary(models_path)
manifest = manifest_entries(qmd_home)
workspace_manifest = manifest_entries(pathlib.Path(workdir), skip_roots=[qmd_home])
sqlite = sqlite_summary(index_path)
store_config_hash = None
for row in ((sqlite.get("store_tables") or {}).get("store_config") or {}).get("rows", []):
    if row.get("key") == "config_hash":
        store_config_hash = row.get("value")
        break

store_config_hash_match = None
if store_config_hash:
    if store_config_hash == raw_config_digest:
        store_config_hash_match = "raw-config-digest"
    elif store_config_hash == normalized_config_digest:
        store_config_hash_match = "normalized-config-digest"
    elif store_config_hash == parsed_config_digest:
        store_config_hash_match = "parsed-config-digest"
    elif store_config_hash == normalized_parsed_config_digest:
        store_config_hash_match = "normalized-parsed-config-digest"
    else:
        store_config_hash_match = "other"

workspace_summary = {
    "workspace_root": workdir,
    "workspace_root_normalized": normalize_text(workdir),
    "collection_name": collection_name,
    "collection_uri_prefix": f"qmd://{collection_name}",
    "qmd_env": {
        "home": str(qmd_home),
        "home_normalized": normalize_text(str(qmd_home)),
        "pwd": workdir,
        "xdg_config_home": str(qmd_home / ".config"),
        "xdg_cache_home": str(qmd_home / ".cache"),
        "xdg_data_home": str(qmd_home / ".local/share"),
        "xdg_state_home": str(qmd_home / ".local/state"),
        "shared_models_source": (
            normalize_text(shared_qmd_models_source()) if shared_qmd_models_source() else None
        ),
    },
}

paths_summary = {
    "config_path": str(config_path),
    "config_path_normalized": normalize_text(str(config_path)),
    "sqlite_path": str(index_path),
    "sqlite_path_normalized": normalize_text(str(index_path)),
}

summary = {
    "phase": phase,
    "run_label": run_label,
    "workspace": workspace_summary,
    "paths": paths_summary,
    "workdir": workdir,
    "collection_name": collection_name,
    "qmd_home": str(qmd_home),
    "config_path": str(config_path),
    "sqlite_path": str(index_path),
    "raw_config_digest": raw_config_digest,
    "raw_config_text": raw_config_text,
    "raw_config_snapshot_path": str(raw_config_snapshot_path) if raw_config_snapshot_path else None,
    "config_digest": normalized_config_digest,
    "config_text": normalized_config_text,
    "normalized_config_snapshot_path": str(normalized_config_snapshot_path) if normalized_config_snapshot_path else None,
    "parsed_config_digest": parsed_config_digest,
    "parsed_config": parsed_config,
    "parsed_config_snapshot_path": str(parsed_config_snapshot_path) if parsed_config_snapshot_path else None,
    "normalized_parsed_config_digest": normalized_parsed_config_digest,
    "normalized_parsed_config": normalized_parsed_config,
    "normalized_parsed_config_snapshot_path": str(normalized_parsed_config_snapshot_path)
    if normalized_parsed_config_snapshot_path
    else None,
    "store_config_hash": store_config_hash,
    "store_config_hash_match": store_config_hash_match,
    "models": models,
    "sqlite": sqlite,
    "manifest": manifest,
    "workspace_manifest": workspace_manifest,
}

summary_path = pathlib.Path(snapshot_dir) / "summary.json"
summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

signature_payload = {
    "raw_config_digest": raw_config_digest,
    "config_digest": normalized_config_digest,
    "parsed_config_digest": parsed_config_digest,
    "normalized_parsed_config_digest": normalized_parsed_config_digest,
    "store_config_hash": store_config_hash,
    "models": models,
    "sqlite": sqlite,
    "manifest": manifest,
    "workspace_manifest": workspace_manifest,
}

print(json.dumps({
    "tool": "qmd-state",
    "phase": phase,
    "run_label": run_label,
    "workdir": workdir,
    "collection_name": collection_name,
    "snapshot_path": str(summary_path),
    "raw_config_digest": raw_config_digest,
    "config_digest": normalized_config_digest,
    "parsed_config_digest": parsed_config_digest,
    "normalized_parsed_config_digest": normalized_parsed_config_digest,
    "store_config_hash": store_config_hash,
    "store_config_hash_match": store_config_hash_match,
    "raw_config_snapshot_path": str(raw_config_snapshot_path) if raw_config_snapshot_path else None,
    "normalized_config_snapshot_path": str(normalized_config_snapshot_path) if normalized_config_snapshot_path else None,
    "parsed_config_snapshot_path": str(parsed_config_snapshot_path) if parsed_config_snapshot_path else None,
    "normalized_parsed_config_snapshot_path": str(normalized_parsed_config_snapshot_path)
    if normalized_parsed_config_snapshot_path
    else None,
    "models_mode": models["mode"],
    "models_target": models["target"],
    "models_entries": models["entries"],
    "sqlite_exists": sqlite["exists"],
    "sqlite_size": sqlite["size"],
    "sqlite_tables": sqlite["tables"],
    "sqlite_row_counts": sqlite["row_counts"],
    "store_table_signatures": {
        table_name: table_summary["signature"]
        for table_name, table_summary in (sqlite.get("store_tables") or {}).items()
    },
    "store_table_rows": {
        table_name: table_summary["rows"]
        for table_name, table_summary in (sqlite.get("store_tables") or {}).items()
    },
    "llm_cache_signature": sqlite.get("llm_cache_signature"),
    "llm_cache_result_signature": sqlite.get("llm_cache_result_signature"),
    "llm_cache_result_digests": sqlite.get("llm_cache_result_digests"),
    "llm_cache_rows": sqlite.get("llm_cache_rows"),
    "llm_cache_query_plans": [
        row["result_summary"]["query_plan"]
        for row in sqlite.get("llm_cache_rows", [])
        if row.get("result_summary", {}).get("kind") == "typed-query-plan"
    ],
    "llm_cache_query_signatures": [
        row["result_summary"]["query_signature"]
        for row in sqlite.get("llm_cache_rows", [])
        if row.get("result_summary", {}).get("kind") == "typed-query-plan"
    ],
    "snapshot_signature": digest_text(json.dumps(signature_payload, sort_keys=True)),
}))
PY

  printf '%s\n' "$snapshot_dir"
}

describe_stdio_fd_context() {
  python3 - "$1" <<'PY'
import os
import pathlib
import stat
import sys

fd = int(sys.argv[1])
fd_path = pathlib.Path(f"/proc/self/fd/{fd}")
try:
    target = os.readlink(fd_path)
except OSError:
    target = None

try:
    metadata = os.fstat(fd)
except OSError:
    print("closed")
    raise SystemExit(0)

if target == "/dev/null":
    print("null")
elif os.isatty(fd):
    print("tty")
elif stat.S_ISFIFO(metadata.st_mode):
    print("pipe")
elif stat.S_ISREG(metadata.st_mode):
    print("file")
elif stat.S_ISSOCK(metadata.st_mode):
    print("socket")
elif stat.S_ISCHR(metadata.st_mode):
    print("char-device")
else:
    print("other")
PY
}

capture_query_output_internal() {
  local tool="$1"
  local mode="$2"
  local run_label="$3"
  local workdir="$4"
  local collection_name="$5"
  local stdin_context="$6"
  local stdin_mode="$7"
  shift 7

  local capture_dir="$REPORT_DIR/$tool/$mode/$run_label"
  local stdout_path="$capture_dir/stdout.txt"
  local stderr_path="$capture_dir/stderr.txt"
  local capture_stdout_context="${CAPTURE_QUERY_STDOUT_CONTEXT:-file}"
  local capture_stderr_context="${CAPTURE_QUERY_STDERR_CONTEXT:-file}"
  local capture_strategy="${CAPTURE_QUERY_CAPTURE_STRATEGY:-direct}"

  mkdir -p "$capture_dir"
  if [ "$capture_strategy" = "piped-null-stdin" ]; then
    python3 - "$stdout_path" "$stderr_path" -- "$@" <<'PY'
import pathlib
import subprocess
import sys

stdout_path, stderr_path = sys.argv[1:3]
argv = sys.argv[4:]

completed = subprocess.run(
    argv,
    stdin=subprocess.DEVNULL,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    check=False,
)

pathlib.Path(stdout_path).write_bytes(completed.stdout)
pathlib.Path(stderr_path).write_bytes(completed.stderr)

raise SystemExit(completed.returncode)
PY
  elif [ "$stdin_mode" = "null" ]; then
    "$@" < /dev/null >"$stdout_path" 2>"$stderr_path"
  else
    "$@" >"$stdout_path" 2>"$stderr_path"
  fi

  CAPTURE_STDIN_CONTEXT="$stdin_context" \
  CAPTURE_STDOUT_CONTEXT="$capture_stdout_context" \
  CAPTURE_STDERR_CONTEXT="$capture_stderr_context" \
  CAPTURE_QMD_SHARED_MODELS_ENV="${SHARED_QMD_MODELS_DIR:-}" \
  python3 - "$tool" "$mode" "$run_label" "$workdir" "$collection_name" "$stdout_path" "$stderr_path" -- "$@" <<'PY' >> "$REPORT_JSONL"
import hashlib
import json
import os
import pathlib
import re
import shlex
import shutil
import sys


def digest_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def digest_json(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()

def parse_query_count(text: str):
    for pattern in (
        r"Structured search:\s+(\d+)\s+queries",
        r"Searching\s+(\d+)\s+queries\.\.\.",
    ):
        match = re.search(pattern, text)
        if match:
            return int(match.group(1))
    return None

def parse_expansion_prelude(text: str):
    items = []
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("├─ ") or stripped.startswith("└─ "):
            items.append(stripped[2:].strip())
    return items

def normalize_file_label(value):
    if not value:
        return value
    match = re.match(r"^qmd://[^/]+/(.+)$", value)
    if match:
        return match.group(1)
    return value

def normalize_expansion_step(step: str):
    lower = step.lower().strip()
    prefix, sep, body = lower.partition(":")
    if not sep:
        return lower

    tokens = set(re.findall(r"[a-z0-9]+", body))
    markers = []
    if "definition" in tokens:
        markers.append("definition")
    if "importance" in tokens:
        markers.append("importance")
    if "retrieval" in tokens:
        markers.append("retrieval")
    if "research" in tokens:
        markers.append("research")
    if "context" in tokens or "contexts" in tokens:
        markers.append("contexts")
    if "data" in tokens or "processing" in tokens:
        markers.append("data")
    if "application" in tokens or "applications" in tokens:
        markers.append("applications")
    if "significance" in tokens:
        markers.append("significance")
    if "effective" in tokens or "efficient" in tokens:
        markers.append("efficiency")
    if "development" in tokens or "modern" in tokens:
        markers.append("development")
    if "future" in tokens or "ethical" in tokens or "debates" in tokens or "topic" in tokens:
        markers.append("speculative")
    if "understanding" in tokens:
        markers.append("understanding")
    if "retrieving" in tokens:
        markers.append("retrieving")

    if not markers:
        markers.append("other")

    return f"{prefix}:{'+'.join(markers)}"

def normalize_expansion_signature(prelude):
    if not prelude:
        return []
    return [normalize_expansion_step(step) for step in prelude]

tool, mode, run_label, workdir, collection_name, stdout_path, stderr_path = sys.argv[1:8]
raw_command_argv = sys.argv[9:] if len(sys.argv) > 8 else []


def effective_command_argv(raw_argv):
    if raw_argv[:1] == ["run_qmd_isolated"] and len(raw_argv) >= 3:
        return raw_argv[2:]
    return raw_argv


def shared_qmd_models_source():
    cache_home = os.environ.get("XDG_CACHE_HOME")
    if cache_home:
        candidate = pathlib.Path(cache_home) / "qmd/models"
        if candidate.exists():
            return str(candidate)

    home = os.environ.get("HOME")
    if home:
        candidate = pathlib.Path(home) / ".cache/qmd/models"
        if candidate.exists():
            return str(candidate)

    return None


def qmd_invocation_env(tool_name: str, root: str):
    if not tool_name.startswith("qmd"):
        return None
    qmd_home = pathlib.Path(root) / "qmd-home"
    return {
        "home": str(qmd_home),
        "pwd": str(pathlib.Path(root)),
        "xdg_config_home": str(qmd_home / ".config"),
        "xdg_cache_home": str(qmd_home / ".cache"),
        "xdg_data_home": str(qmd_home / ".local/share"),
        "xdg_state_home": str(qmd_home / ".local/state"),
        "shared_models_source": shared_qmd_models_source(),
        "shared_models_env": os.environ.get("CAPTURE_QMD_SHARED_MODELS_ENV"),
    }


def command_binary_summary(argv):
    if not argv:
        return None
    program = argv[0]
    resolved = shutil.which(program) if os.path.sep not in program else program
    if not resolved:
        resolved = program
    resolved_path = pathlib.Path(resolved)
    if not resolved_path.exists() or not resolved_path.is_file():
        return {
            "program": program,
            "resolved_path": str(resolved_path),
        }
    raw_bytes = resolved_path.read_bytes()
    try:
        canonical_path = str(resolved_path.resolve())
    except OSError:
        canonical_path = None
    summary = {
        "program": program,
        "requested_path": program,
        "resolved_path": str(resolved_path),
        "canonical_path": canonical_path,
        "size_bytes": resolved_path.stat().st_size,
        "sha256": digest_bytes(raw_bytes),
    }
    launcher_targets = launcher_target_summaries(raw_bytes)
    if launcher_targets:
        summary["launcher_targets"] = launcher_targets
    package_roots = command_package_root_summaries(
        [resolved_path]
        + [
            pathlib.Path(entry["path"])
            for entry in launcher_targets
            if isinstance(entry, dict) and entry.get("path")
        ]
    )
    if package_roots:
        summary["package_roots"] = package_roots
    qmd_expand_contract = summarize_qmd_expand_contract(
        [resolved_path]
        + [
            pathlib.Path(entry["path"])
            for entry in launcher_targets
            if isinstance(entry, dict) and entry.get("path")
        ]
    )
    if qmd_expand_contract:
        summary["qmd_expand_contract"] = qmd_expand_contract
    return summary


def command_package_root_summaries(paths):
    seen = set()
    summaries = []
    for path in paths:
        root = nearest_package_root(path)
        if root is None:
            continue
        root_key = str(root)
        if root_key in seen:
            continue
        seen.add(root_key)
        summary = summarize_command_package_root(root)
        if summary is not None:
            summaries.append(summary)
    return summaries


def nearest_package_root(path):
    current = path if path.is_dir() else path.parent
    if current is None:
        return None
    while True:
        if (current / "package.json").is_file():
            try:
                return current.resolve()
            except OSError:
                return current
        if current.parent == current:
            return None
        current = current.parent


def summarize_qmd_expand_contract(paths):
    seen = set()
    for path in paths:
        root = nearest_package_root(path)
        if root is None:
            continue
        root_key = str(root)
        if root_key in seen:
            continue
        seen.add(root_key)

        package_json_path = root / "package.json"
        if not package_json_path.is_file():
            continue
        try:
            package_metadata = json.loads(package_json_path.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
        if package_metadata.get("name") != "@tobilu/qmd":
            continue

        llm_js_path = root / "dist/llm.js"
        if not llm_js_path.is_file():
            continue
        llm_js_bytes = llm_js_path.read_bytes()
        llm_js_text = llm_js_bytes.decode("utf-8", errors="replace")
        summary = summarize_qmd_expand_contract_from_text(llm_js_text)
        if not summary:
            continue
        summary["path"] = str(llm_js_path)
        summary["sha256"] = digest_bytes(llm_js_bytes)
        return summary

    return None


def summarize_qmd_expand_contract_from_text(source):
    summary = {}

    default_context_size = extract_js_u64_literal(
        source, "const DEFAULT_EXPAND_CONTEXT_SIZE ="
    )
    if default_context_size is not None:
        summary["default_expand_context_size"] = default_context_size

    if "process.env.QMD_EXPAND_CONTEXT_SIZE" in source:
        summary["expand_context_size_env"] = "QMD_EXPAND_CONTEXT_SIZE"

    if "_ciMode = !!process.env.CI" in source:
        summary["ci_env_guard"] = "CI"

    prompt_section = extract_between(
        source,
        "const prompt = intent",
        "// Create a bounded context for expansion to prevent large default VRAM allocations.",
    )
    if prompt_section is not None:
        prompt_templates = {}
        with_intent = extract_backtick_literal_after(prompt_section, "? `")
        without_intent = extract_backtick_literal_after(prompt_section, ": `")
        if with_intent is not None:
            prompt_templates["with_intent"] = with_intent
        if without_intent is not None:
            prompt_templates["without_intent"] = without_intent
        if prompt_templates:
            summary["prompt_templates"] = prompt_templates

    prompt_options_section = extract_between(
        source,
        "const result = await session.prompt(prompt, {",
        "});",
    )
    if prompt_options_section is not None:
        sampling = {}
        max_tokens = extract_js_u64_literal(prompt_options_section, "maxTokens:")
        if max_tokens is not None:
            sampling["max_tokens"] = max_tokens
        temperature = extract_js_f64_literal(prompt_options_section, "temperature:")
        if temperature is not None:
            sampling["temperature"] = temperature
        top_k = extract_js_u64_literal(prompt_options_section, "topK:")
        if top_k is not None:
            sampling["top_k"] = top_k
        top_p = extract_js_f64_literal(prompt_options_section, "topP:")
        if top_p is not None:
            sampling["top_p"] = top_p
        repeat_penalty_last_tokens = extract_js_u64_literal(
            prompt_options_section, "lastTokens:"
        )
        if repeat_penalty_last_tokens is not None:
            sampling["repeat_penalty_last_tokens"] = repeat_penalty_last_tokens
        presence_penalty = extract_js_f64_literal(
            prompt_options_section, "presencePenalty:"
        )
        if presence_penalty is not None:
            sampling["presence_penalty"] = presence_penalty
        sampling["explicit_seed"] = "seed:" in prompt_options_section
        if sampling:
            summary["sampling"] = sampling

    return summary or None


def extract_between(source, start, end):
    start_offset = source.find(start)
    if start_offset == -1:
        return None
    start_offset += len(start)
    end_offset = source.find(end, start_offset)
    if end_offset == -1:
        return None
    return source[start_offset:end_offset]


def extract_backtick_literal_after(source, marker):
    start_offset = source.find(marker)
    if start_offset == -1:
        return None
    start_offset += len(marker)
    end_offset = source.find("`", start_offset)
    if end_offset == -1:
        return None
    return source[start_offset:end_offset]


def extract_js_u64_literal(source, marker):
    match = re.search(re.escape(marker) + r"\s*(\d+)", source)
    if not match:
        return None
    return int(match.group(1))


def extract_js_f64_literal(source, marker):
    match = re.search(re.escape(marker) + r"\s*(\d+(?:\.\d+)?)", source)
    if not match:
        return None
    return float(match.group(1))


def summarize_command_package_root(root):
    package_json_path = root / "package.json"
    if not package_json_path.is_file():
        return None

    package_json_bytes = package_json_path.read_bytes()
    try:
        package_metadata = json.loads(package_json_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        package_metadata = {}

    manifest, truncated = collect_command_package_manifest_entries(root)
    dependency_packages = summarize_command_package_dependencies(root, package_metadata)

    try:
        canonical_root_path = str(root.resolve())
    except OSError:
        canonical_root_path = None

    summary = {
        "root_path": str(root),
        "canonical_root_path": canonical_root_path,
        "package_name": package_metadata.get("name"),
        "package_version": package_metadata.get("version"),
        "package_json_sha256": digest_bytes(package_json_bytes),
        "manifest_entry_count": len(manifest),
        "manifest_truncated": truncated,
        "manifest_signature": digest_json(manifest),
        "manifest": manifest,
    }
    if dependency_packages:
        summary["dependency_packages"] = dependency_packages
    return summary


def summarize_command_package_dependencies(root, package_metadata):
    dependency_groups = []
    for group_key in ("dependencies", "optionalDependencies"):
        group = package_metadata.get(group_key)
        if not isinstance(group, dict):
            continue
        for dependency_name in sorted(group):
            requested_version = group.get(dependency_name)
            if not isinstance(requested_version, str):
                continue
            dependency_groups.append((dependency_name, group_key, requested_version))

    summaries = []
    for dependency_name, dependency_group, requested_version in dependency_groups:
        dependency_root = resolve_command_package_dependency_root(root, dependency_name)
        if dependency_root is None:
            summaries.append(
                {
                    "dependency_name": dependency_name,
                    "dependency_group": dependency_group,
                    "requested_version": requested_version,
                    "resolved": False,
                }
            )
            continue

        package_json_path = dependency_root / "package.json"
        if not package_json_path.is_file():
            summaries.append(
                {
                    "dependency_name": dependency_name,
                    "dependency_group": dependency_group,
                    "requested_version": requested_version,
                    "resolved": False,
                }
            )
            continue

        package_json_bytes = package_json_path.read_bytes()
        try:
            dependency_metadata = json.loads(package_json_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            dependency_metadata = {}

        manifest, truncated = collect_command_package_manifest_entries_with_limit(
            dependency_root, limit=128
        )
        try:
            canonical_root_path = str(dependency_root.resolve())
        except OSError:
            canonical_root_path = None

        summaries.append(
            {
                "dependency_name": dependency_name,
                "dependency_group": dependency_group,
                "requested_version": requested_version,
                "resolved": True,
                "root_path": str(dependency_root),
                "canonical_root_path": canonical_root_path,
                "package_name": dependency_metadata.get("name"),
                "package_version": dependency_metadata.get("version"),
                "package_json_sha256": digest_bytes(package_json_bytes),
                "manifest_entry_count": len(manifest),
                "manifest_truncated": truncated,
                "manifest_signature": digest_json(manifest),
                "manifest_preview_paths": [
                    entry.get("path")
                    for entry in manifest
                    if isinstance(entry, dict) and isinstance(entry.get("path"), str)
                ][:16],
            }
        )

    return summaries


def resolve_command_package_dependency_root(root, dependency_name):
    dependency_path = pathlib.Path(*dependency_name.split("/"))

    for current in [root, *root.parents]:
        candidates = [current / "node_modules" / dependency_path]
        if current.name == "node_modules":
            candidates.append(current / dependency_path)
        for candidate in candidates:
            if (candidate / "package.json").is_file():
                try:
                    return candidate.resolve()
                except OSError:
                    return candidate
    return None


def collect_command_package_manifest_entries(root):
    return collect_command_package_manifest_entries_with_limit(root, limit=256)


def collect_command_package_manifest_entries_with_limit(root, limit):
    entries = []
    truncated = False

    def visit(current):
        nonlocal truncated
        if truncated or len(entries) >= limit:
            truncated = True
            return
        for child in sorted(current.iterdir(), key=lambda entry: entry.name):
            if truncated or len(entries) >= limit:
                truncated = True
                return
            relative = child.relative_to(root).as_posix()
            metadata = child.lstat()
            if child.is_symlink():
                entries.append(
                    {
                        "path": relative,
                        "kind": "symlink",
                        "target": os.readlink(child),
                    }
                )
                continue
            if child.is_dir():
                entries.append({"path": relative, "kind": "dir"})
                visit(child)
                continue
            entry = {
                "path": relative,
                "kind": "file",
                "size_bytes": metadata.st_size,
            }
            if should_hash_package_manifest_file(child, metadata.st_size):
                entry["sha256"] = digest_bytes(child.read_bytes())
            entries.append(entry)

    visit(root)
    return entries, truncated


def launcher_target_summaries(raw_bytes):
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        return []

    candidates = []
    lines = text.splitlines()
    if lines and lines[0].startswith("#!"):
        shebang = lines[0][2:].strip()
        if shebang:
            interpreter = shlex.split(shebang)[0]
            candidates.append(("shebang", interpreter))

    for line_index, line in enumerate(lines[:8], start=1):
        stripped = line.lstrip()
        if not stripped.startswith("exec "):
            continue
        for token_index, token in enumerate(shlex.split(stripped[5:])):
            candidates.append((f"exec:{line_index}:{token_index}", token))

    seen = set()
    summaries = []
    for source, token in candidates:
        if not token.startswith(os.path.sep):
            continue
        candidate = pathlib.Path(token)
        if not candidate.is_file():
            continue
        candidate_text = str(candidate)
        if candidate_text in seen:
            continue
        seen.add(candidate_text)
        metadata = candidate.stat()
        try:
            canonical_path = str(candidate.resolve())
        except OSError:
            canonical_path = None
        entry = {
            "source": source,
            "path": candidate_text,
            "canonical_path": canonical_path,
            "size_bytes": metadata.st_size,
        }
        if should_hash_launcher_target(candidate, metadata.st_size):
            entry["sha256"] = digest_bytes(candidate.read_bytes())
        summaries.append(entry)

    return summaries


def should_hash_launcher_target(path, size_bytes):
    if size_bytes <= 1024 * 1024:
        return True
    return path.suffix in {".js", ".mjs", ".cjs", ".py", ".sh", ".bash", ".zsh", ".ts", ".mts", ".cts"}


def should_hash_package_manifest_file(path, size_bytes):
    if size_bytes <= 1024 * 1024:
        return True
    return path.suffix in {
        ".json",
        ".jsonl",
        ".txt",
        ".md",
        ".yaml",
        ".yml",
        ".toml",
        ".ini",
        ".cfg",
        ".tmpl",
        ".prompt",
        ".jinja",
        ".j2",
        ".py",
        ".js",
        ".mjs",
        ".cjs",
        ".ts",
        ".mts",
        ".cts",
    }


def runtime_env_summary():
    env_keys = [
        "PATH",
        "PWD",
        "HOME",
        "XDG_CONFIG_HOME",
        "XDG_DATA_HOME",
        "XDG_STATE_HOME",
        "XDG_CACHE_HOME",
        "LANG",
        "LC_ALL",
        "LC_CTYPE",
        "LC_COLLATE",
        "LC_MESSAGES",
        "TZ",
        "TMPDIR",
        "TEMP",
        "TMP",
        "TERM",
        "COLORTERM",
        "CLICOLOR",
        "CLICOLOR_FORCE",
        "NO_COLOR",
        "SHELL",
        "INIT_CWD",
        "CI",
        "INDEX_PATH",
        "WSL_DISTRO_NAME",
        "WSL_INTEROP",
        "npm_config_user_agent",
        "QMD_CONFIG_DIR",
        "QMD_EDITOR_URI",
        "QMD_EMBED_CONTEXT_SIZE",
        "QMD_EMBED_MODEL",
        "QMD_EXPAND_CONTEXT_SIZE",
        "QMD_GENERATE_MODEL",
        "QMD_LLAMA_GPU",
        "QMD_RERANK_CONTEXT_SIZE",
        "QMD_RERANK_MODEL",
    ]
    summary = {key: os.environ[key] for key in env_keys if os.environ.get(key)}
    for env_key, summary_key in (
        ("CAPTURE_STDIN_CONTEXT", "STDIN_CONTEXT"),
        ("CAPTURE_STDOUT_CONTEXT", "STDOUT_CONTEXT"),
        ("CAPTURE_STDERR_CONTEXT", "STDERR_CONTEXT"),
    ):
        value = os.environ.get(env_key)
        if value:
            summary[summary_key] = value
    return summary or None


command_argv_effective = effective_command_argv(raw_command_argv)
stdout_text = pathlib.Path(stdout_path).read_text(encoding="utf-8")
stderr_text = pathlib.Path(stderr_path).read_text(encoding="utf-8")
combined = f"{stderr_text}\n{stdout_text}" if stderr_text else stdout_text
combined = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", combined)
combined = combined.replace("\r", "")
query_count = parse_query_count(combined)
expansion_prelude = parse_expansion_prelude(combined)
expansion_signature = normalize_expansion_signature(expansion_prelude)
query_document_path = os.environ.get("CAPTURE_QUERY_PATH")
query_document_source = os.environ.get("CAPTURE_QUERY_SOURCE")
query_document_text = None
query_document_signature = []
if query_document_path:
    query_document_text = pathlib.Path(query_document_path).read_text(encoding="utf-8")
    query_document_signature = normalize_expansion_signature(
        [line.strip() for line in query_document_text.splitlines() if line.strip()]
    )
start = combined.find("[")
if start == -1:
    raise SystemExit(
        f"{tool} {mode} {run_label}: no JSON array found in captured output\nSTDERR:\n{stderr_text}\nSTDOUT:\n{stdout_text}"
    )
items = json.loads(combined[start:])
files = [item.get("file") for item in items]
normalized_files = [normalize_file_label(value) for value in files]
print(json.dumps({
    "tool": tool,
    "mode": mode,
    "run_label": run_label,
    "workdir": workdir,
    "collection_name": collection_name,
    "query_count": query_count,
    "expansion_prelude": expansion_prelude,
    "expansion_signature": expansion_signature,
    "hit_count": len(items),
    "files": files,
    "normalized_files": normalized_files,
    "scores": [item.get("score") for item in items],
    "stdout_path": stdout_path,
    "stderr_path": stderr_path,
    "command_argv_raw": raw_command_argv,
    "command_argv_effective": command_argv_effective,
    "command_binary": command_binary_summary(command_argv_effective),
    "invocation_cwd": workdir,
    "runtime_env": runtime_env_summary(),
    "qmd_env": qmd_invocation_env(tool, workdir),
    "query_document_path": query_document_path,
    "query_document_source": query_document_source,
    "query_document_text": query_document_text,
    "query_document_signature": query_document_signature,
}))
PY

  printf '%s\n' "$capture_dir"
}

capture_query_output() {
  local tool="$1"
  local mode="$2"
  local run_label="$3"
  local workdir="$4"
  local collection_name="$5"
  shift 5

  local stdin_context
  stdin_context="$(describe_stdio_fd_context 0)"
  capture_query_output_internal \
    "$tool" "$mode" "$run_label" "$workdir" "$collection_name" "$stdin_context" "inherit" "$@"
}

capture_query_output_with_null_stdin() {
  local tool="$1"
  local mode="$2"
  local run_label="$3"
  local workdir="$4"
  local collection_name="$5"
  shift 5

  capture_query_output_internal \
    "$tool" "$mode" "$run_label" "$workdir" "$collection_name" "null" "null" "$@"
}

capture_query_output_with_null_stdin_and_piped_output() {
  local tool="$1"
  local mode="$2"
  local run_label="$3"
  local workdir="$4"
  local collection_name="$5"
  shift 5

  CAPTURE_QUERY_STDOUT_CONTEXT="pipe" \
  CAPTURE_QUERY_STDERR_CONTEXT="pipe" \
  CAPTURE_QUERY_CAPTURE_STRATEGY="piped-null-stdin" \
  capture_query_output_internal \
    "$tool" "$mode" "$run_label" "$workdir" "$collection_name" "null" "null" "$@"
}

build_revealed_typed_replay_query() {
  local qmd_capture_dir="$1"
  local replay_query_path="$qmd_capture_dir/revealed-typed-query.txt"

  python3 - "$qmd_capture_dir/stderr.txt" "$replay_query_path" <<'PY'
import pathlib
import sys

stderr_path, output_path = sys.argv[1:3]
text = pathlib.Path(stderr_path).read_text(encoding="utf-8")
typed_steps = []
seen = set()

for line in text.splitlines():
    stripped = line.lstrip()
    if not (stripped.startswith("├─ ") or stripped.startswith("└─ ")):
        continue

    step = stripped[2:].strip()
    lower = step.lower()
    if lower.startswith("expand:") or lower.startswith("hyde:"):
        continue
    if not (
        lower.startswith("lex:")
        or lower.startswith("vec:")
        or lower.startswith("intent:")
    ):
        continue
    if step in seen:
        continue
    seen.add(step)
    typed_steps.append(step)

if not typed_steps:
    raise SystemExit(1)

path = pathlib.Path(output_path)
path.write_text("\n".join(typed_steps) + "\n", encoding="utf-8")
print(path)
PY
}

build_full_typed_replay_query_from_qmd_state_snapshot() {
  local state_summary_path="$1"
  local replay_query_path="$2"

  python3 - "$state_summary_path" "$replay_query_path" <<'PY'
import json
import pathlib
import sys

summary_path, output_path = sys.argv[1:3]
summary = json.loads(pathlib.Path(summary_path).read_text(encoding="utf-8"))

rows = (
    summary.get("sqlite", {})
    .get("llm_cache_rows", [])
)

for row in rows:
    result_summary = row.get("result_summary") or {}
    if result_summary.get("kind") != "typed-query-plan":
        continue

    query_plan = result_summary.get("query_plan") or []
    lines = [line.strip() for line in query_plan if isinstance(line, str) and line.strip()]
    if not lines:
        continue

    path = pathlib.Path(output_path)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(path)
    raise SystemExit(0)

raise SystemExit(1)
PY
}

build_replay_query_from_qmd_capture_and_state() {
  local qmd_capture_dir="$1"
  local state_summary_path="$2"
  local replay_query_path="$qmd_capture_dir/replay-query.txt"
  local revealed_query_path="$qmd_capture_dir/revealed-typed-query.txt"

  if [ -f "$state_summary_path" ] \
    && build_full_typed_replay_query_from_qmd_state_snapshot "$state_summary_path" "$replay_query_path" >/dev/null
  then
    printf '%s\t%s\n' "$replay_query_path" "qmd-state-typed-plan"
    return 0
  fi

  if build_revealed_typed_replay_query "$qmd_capture_dir" >/dev/null; then
    printf '%s\t%s\n' "$revealed_query_path" "qmd-output-revealed-typed-query"
    return 0
  fi

  return 1
}

prepare_probe_run_dir() {
  local run_dir="$1"

  mkdir -p "$run_dir/fixtures/corpus"
  cp "$ROOT/fixtures/corpus-vsearch-query-shaped/"*.md "$run_dir/fixtures/corpus/"
  ensure_qmd_env_dir "$run_dir"
}

clone_probe_run_dir() {
  local source_dir="$1"
  local destination_dir="$2"

  rm -rf "$destination_dir"
  mkdir -p "$(dirname "$destination_dir")"
  cp -a "$source_dir/." "$destination_dir/"
}

run_fresh_split_probe() {
  local run="$1"
  local run_label="run-$run"
  local collection_name="sq-expand-probe-$$-$run"
  local smart_query_run_dir="$SMART_QUERY_RUNS_ROOT/$collection_name"
  local qmd_run_dir="$QMD_RUNS_ROOT/$collection_name"
  local qmd_null_stdin_run_dir="$QMD_RUNS_ROOT/$collection_name-null-stdin"
  local qmd_null_stdin_pipe_run_dir="$QMD_RUNS_ROOT/$collection_name-null-stdin-pipe"

  prepare_probe_run_dir "$smart_query_run_dir"
  prepare_probe_run_dir "$qmd_run_dir"

  (
    cd "$smart_query_run_dir"

    "$SMART_QUERY_BIN" collection add "$collection_name" fixtures/corpus --glob "**/*.md" >/dev/null
    "$SMART_QUERY_BIN" embed -c "$collection_name" >/dev/null

    capture_query_output smart-query default "$run_label" "$smart_query_run_dir" "$collection_name" \
      "$SMART_QUERY_BIN" query "$QUERY" --collection "$collection_name" --json
    capture_query_output smart-query candidate-limit "$run_label" "$smart_query_run_dir" "$collection_name" \
      "$SMART_QUERY_BIN" query "$QUERY" --collection "$collection_name" --json -C 2
    capture_query_output smart-query no-rerank "$run_label" "$smart_query_run_dir" "$collection_name" \
      "$SMART_QUERY_BIN" query "$QUERY" --collection "$collection_name" --json --no-rerank
  ) >/dev/null

  (
    cd "$qmd_run_dir"

    local qmd_default_capture_dir
    local qmd_candidate_limit_capture_dir
    local qmd_no_rerank_capture_dir
    local qmd_after_default_state_summary_path="$REPORT_DIR/qmd-state/after-default-query/$run_label/summary.json"
    local replay_query_metadata
    local replay_query_path
    local replay_query
    local replay_query_source

    run_qmd_isolated "$qmd_run_dir" qmd collection add fixtures/corpus --name "$collection_name" --glob "**/*.md" >/dev/null
    run_qmd_isolated "$qmd_run_dir" qmd update "$collection_name" >/dev/null
    run_qmd_isolated "$qmd_run_dir" qmd embed -c "$collection_name" >/dev/null
    capture_qmd_state_snapshot after-embed-before-query "$run_label" "$qmd_run_dir" "$collection_name" >/dev/null
    clone_probe_run_dir "$qmd_run_dir" "$qmd_null_stdin_run_dir"
    clone_probe_run_dir "$qmd_run_dir" "$qmd_null_stdin_pipe_run_dir"

    qmd_default_capture_dir="$(capture_query_output qmd-default default "$run_label" "$qmd_run_dir" "$collection_name" \
      run_qmd_isolated "$qmd_run_dir" qmd query "$QUERY" --collection "$collection_name" --json
    )"
    capture_qmd_state_snapshot after-default-query "$run_label" "$qmd_run_dir" "$collection_name" >/dev/null
    capture_query_output_with_null_stdin qmd-null-stdin default "$run_label" "$qmd_null_stdin_run_dir" "$collection_name" \
      run_qmd_isolated "$qmd_null_stdin_run_dir" qmd query "$QUERY" --collection "$collection_name" --json >/dev/null
    capture_qmd_state_snapshot after-null-stdin-default-query "$run_label" "$qmd_null_stdin_run_dir" "$collection_name" >/dev/null
    (
      cd "$qmd_null_stdin_pipe_run_dir"
      capture_query_output_with_null_stdin_and_piped_output qmd-null-stdin-pipe default "$run_label" "$qmd_null_stdin_pipe_run_dir" "$collection_name" \
        env \
          HOME="$qmd_null_stdin_pipe_run_dir/qmd-home" \
          PWD="$qmd_null_stdin_pipe_run_dir" \
          XDG_CONFIG_HOME="$qmd_null_stdin_pipe_run_dir/qmd-home/.config" \
          XDG_DATA_HOME="$qmd_null_stdin_pipe_run_dir/qmd-home/.local/share" \
          XDG_STATE_HOME="$qmd_null_stdin_pipe_run_dir/qmd-home/.local/state" \
          XDG_CACHE_HOME="$qmd_null_stdin_pipe_run_dir/qmd-home/.cache" \
          SHARED_QMD_MODELS_DIR="$SHARED_QMD_MODELS_DIR" \
          qmd query "$QUERY" --collection "$collection_name" --json >/dev/null
    )
    capture_qmd_state_snapshot after-null-stdin-pipe-default-query "$run_label" "$qmd_null_stdin_pipe_run_dir" "$collection_name" >/dev/null
    qmd_candidate_limit_capture_dir="$(capture_query_output qmd-candidate-limit candidate-limit "$run_label" "$qmd_run_dir" "$collection_name" \
      run_qmd_isolated "$qmd_run_dir" qmd query "$QUERY" --collection "$collection_name" --json -C 2
    )"
    qmd_no_rerank_capture_dir="$(capture_query_output qmd-no-rerank no-rerank "$run_label" "$qmd_run_dir" "$collection_name" \
      run_qmd_isolated "$qmd_run_dir" qmd query "$QUERY" --collection "$collection_name" --json --no-rerank
    )"

    capture_query_output qmd-same-workspace-rerun default "$run_label" "$qmd_run_dir" "$collection_name" \
      run_qmd_isolated "$qmd_run_dir" qmd query "$QUERY" --collection "$collection_name" --json >/dev/null
    capture_query_output qmd-same-workspace-rerun candidate-limit "$run_label" "$qmd_run_dir" "$collection_name" \
      run_qmd_isolated "$qmd_run_dir" qmd query "$QUERY" --collection "$collection_name" --json -C 2 >/dev/null
    capture_query_output qmd-same-workspace-rerun no-rerank "$run_label" "$qmd_run_dir" "$collection_name" \
      run_qmd_isolated "$qmd_run_dir" qmd query "$QUERY" --collection "$collection_name" --json --no-rerank >/dev/null

    clear_qmd_llm_cache "$qmd_run_dir"
    capture_qmd_state_snapshot after-llm-cache-reset-before-query "$run_label" "$qmd_run_dir" "$collection_name" >/dev/null
    capture_query_output qmd-llm-cache-reset-rerun default "$run_label" "$qmd_run_dir" "$collection_name" \
      run_qmd_isolated "$qmd_run_dir" qmd query "$QUERY" --collection "$collection_name" --json >/dev/null
    capture_qmd_state_snapshot after-llm-cache-reset-default-query "$run_label" "$qmd_run_dir" "$collection_name" >/dev/null

    if replay_query_metadata="$(build_replay_query_from_qmd_capture_and_state "$qmd_default_capture_dir" "$qmd_after_default_state_summary_path")"; then
      IFS=$'\t' read -r replay_query_path replay_query_source <<<"$replay_query_metadata"
      replay_query="$(cat "$replay_query_path")"
    else
      replay_query_path=""
      replay_query=""
      replay_query_source=""
    fi

    for mode in default candidate-limit no-rerank; do
      local replay_args=()
      if [ "$mode" = "candidate-limit" ]; then
        replay_args=(-C 2)
      elif [ "$mode" = "no-rerank" ]; then
        replay_args=(--no-rerank)
      fi

      if [ -n "$replay_query_path" ]; then
        (
          cd "$smart_query_run_dir"
          CAPTURE_QUERY_PATH="$replay_query_path" CAPTURE_QUERY_SOURCE="$replay_query_source" capture_query_output smart-query-revealed-replay "$mode" "$run_label" "$smart_query_run_dir" "$collection_name" \
            "$SMART_QUERY_BIN" query "$replay_query" --collection "$collection_name" --json "${replay_args[@]}"
        ) >/dev/null
        (
          cd "$qmd_run_dir"
          CAPTURE_QUERY_PATH="$replay_query_path" CAPTURE_QUERY_SOURCE="$replay_query_source" capture_query_output qmd-revealed-replay "$mode" "$run_label" "$qmd_run_dir" "$collection_name" \
            run_qmd_isolated "$qmd_run_dir" qmd query "$replay_query" --collection "$collection_name" --json "${replay_args[@]}"
        ) >/dev/null
      fi
    done
  )
}

mkdir -p "$REPORT_DIR"

mkdir -p "$REPORT_PARENT"
ln -sfn "$REPORT_DIR" "$LATEST_LINK"

cargo build -q --manifest-path "$ROOT/Cargo.toml" -p smart-query-cli

for run in $(seq 1 "$RUNS"); do
  run_fresh_split_probe "$run"
done

python3 - "$REPORT_JSONL" "$RUNS" <<'PY'
import json
import sys
from collections import Counter, defaultdict
from itertools import combinations

report_path, runs = sys.argv[1], int(sys.argv[2])
records = [json.loads(line) for line in open(report_path, encoding="utf-8")]

smart_query_groups = defaultdict(list)
revealed_replay_groups = defaultdict(list)
qmd_revealed_replay_groups = defaultdict(list)
qmd_same_workspace_rerun_groups = defaultdict(list)
qmd_llm_cache_reset_rerun_groups = defaultdict(list)
qmd_null_stdin_groups = defaultdict(list)
qmd_null_stdin_pipe_groups = defaultdict(list)
qmd_state_groups = defaultdict(list)
qmd_groups = defaultdict(list)
for record in records:
    if record["tool"] == "smart-query":
        smart_query_groups[record["mode"]].append(record)
    elif record["tool"] == "smart-query-revealed-replay":
        revealed_replay_groups[record["mode"]].append(record)
    elif record["tool"] == "qmd-revealed-replay":
        qmd_revealed_replay_groups[record["mode"]].append(record)
    elif record["tool"] == "qmd-same-workspace-rerun":
        qmd_same_workspace_rerun_groups[record["mode"]].append(record)
    elif record["tool"] == "qmd-llm-cache-reset-rerun":
        qmd_llm_cache_reset_rerun_groups[record["mode"]].append(record)
    elif record["tool"] == "qmd-null-stdin":
        qmd_null_stdin_groups[record["mode"]].append(record)
    elif record["tool"] == "qmd-null-stdin-pipe":
        qmd_null_stdin_pipe_groups[record["mode"]].append(record)
    elif record["tool"] == "qmd-state":
        qmd_state_groups[record["phase"]].append(record)
    elif record["tool"] in ("qmd-default", "qmd-candidate-limit", "qmd-no-rerank"):
        qmd_groups[record["tool"]].append(record)

def classify_overlap(reference_files, observed_files):
    if not observed_files:
        return "unavailable"
    if tuple(reference_files) == tuple(observed_files):
        return "full-order-match"
    if tuple(reference_files[:4]) == tuple(observed_files[:4]):
        return "top4-match"
    if tuple(reference_files[:2]) == tuple(observed_files[:2]):
        return "top2-match"
    if reference_files[:1] == observed_files[:1]:
        return "leader-match"
    return "no-prefix-match"

def render_signature(signature):
    return " | ".join(signature) if signature else "<none>"

def render_query_document_text(text):
    if not text:
        return "<none>"
    return " | ".join(line.strip() for line in text.splitlines() if line.strip())

def render_query_document_source(source):
    return source or "<none>"

def first_divergence(reference_files, observed_files):
    for index, (reference, observed) in enumerate(zip(reference_files, observed_files), start=1):
        if reference != observed:
            return f"#{index}: {reference} != {observed}"
    if len(reference_files) != len(observed_files):
        return f"length: qmd={len(reference_files)} replay={len(observed_files)}"
    return "none"

def ordered_only(left, right):
    right_set = set(right)
    return [item for item in left if item not in right_set]

def render_ordered_only(left, right):
    values = ordered_only(left, right)
    return ", ".join(values) if values else "<none>"

def models_entry_key(entry):
    if isinstance(entry, dict):
        return json.dumps(entry, sort_keys=True, ensure_ascii=False)
    return str(entry)

def render_models_entry(entry):
    if isinstance(entry, str):
        return entry
    if not isinstance(entry, dict):
        return json.dumps(entry, ensure_ascii=False, sort_keys=True)
    path = entry.get("path") or "<root>"
    kind = entry.get("kind") or "<unknown>"
    if kind == "file":
        digest = entry.get("sha256") or "<none>"
        size = entry.get("size")
        size_label = f" size={size}" if size is not None else ""
        return f"{path} sha256={digest}{size_label}"
    if kind == "symlink":
        return f"{path} -> {entry.get('target') or '<none>'}"
    return f"{path} ({kind})"

def render_row_counts(row_counts):
    if not row_counts:
        return "<none>"
    return ", ".join(
        f"{key}={value}"
        for key, value in sorted(row_counts.items())
    )

def render_llm_query_plan(plan):
    return " | ".join(plan) if plan else "<none>"

def render_llm_row(row):
    summary = row.get("result_summary") or {}
    kind = summary.get("kind") or "<unknown>"
    hash_prefix = row.get("hash_prefix") or "<hash>"
    if kind == "typed-query-plan":
        return (
            f"{hash_prefix} {kind}: "
            f"{render_llm_query_plan(summary.get('query_plan') or [])}"
        )
    if kind == "numeric-text":
        return f"{hash_prefix} {kind}: {summary.get('numeric_value')}"
    return f"{hash_prefix} {kind}: {summary.get('preview') or '<none>'}"

def render_store_row(row):
    if not row:
        return "<none>"
    return ", ".join(
        f"{key}={json.dumps(value, ensure_ascii=False, sort_keys=True)}"
        for key, value in sorted(row.items())
    )

def render_store_signatures(record):
    signatures = record.get("store_table_signatures") or {}
    if not signatures:
        return "<none>"
    return ", ".join(
        f"{table}={signature}"
        for table, signature in sorted(signatures.items())
    )

print(
    f"Broader standalone expand-order probe on fixtures/corpus-vsearch-query-shaped ({runs} paired fresh smart-query/qmd reruns plus same-workspace qmd reruns)"
)
print(f"raw capture report: {report_path}")
for phase in (
    "after-embed-before-query",
    "after-default-query",
    "after-null-stdin-default-query",
    "after-null-stdin-pipe-default-query",
    "after-llm-cache-reset-before-query",
    "after-llm-cache-reset-default-query",
):
    group = qmd_state_groups.get(phase, [])
    if not group:
        continue
    signature_counts = Counter(record["snapshot_signature"] for record in group)
    print(
        f"qmd state {phase}: observed {len(signature_counts)} distinct snapshot signature(s) across {len(group)} run(s)"
    )
    for signature, count in signature_counts.most_common():
        sample = next(record for record in group if record["snapshot_signature"] == signature)
        print(
            "  - "
            f"{count}x: config={sample.get('config_digest') or '<none>'} "
            f"raw-config={sample.get('raw_config_digest') or '<none>'} "
            f"parsed-config={sample.get('parsed_config_digest') or '<none>'} "
            f"normalized-parsed-config={sample.get('normalized_parsed_config_digest') or '<none>'} "
            f"store-config-hash={sample.get('store_config_hash') or '<none>'} "
            f"store-config-match={sample.get('store_config_hash_match') or '<none>'} "
            f"models={sample.get('models_mode')}[{', '.join(render_models_entry(entry) for entry in (sample.get('models_entries') or [])) or '<none>'}] "
            f"sqlite-size={sample.get('sqlite_size')} row-counts={render_row_counts(sample.get('sqlite_row_counts') or {})} "
            f"store={render_store_signatures(sample)} "
            f"llm-cache={sample.get('llm_cache_signature') or '<none>'} "
            f"llm-result={sample.get('llm_cache_result_signature') or '<none>'}"
        )
        for table_name, rows in sorted((sample.get("store_table_rows") or {}).items()):
            print(f"      {table_name} rows:")
            for row in rows:
                print(f"        - {render_store_row(row)}")
        query_plans = sample.get("llm_cache_query_plans") or []
        for query_plan in query_plans:
            print(f"      llm typed plan: {render_llm_query_plan(query_plan)}")
    first = group[0]
    print(f"  sample snapshot: {first['snapshot_path']}")
    if first.get('raw_config_snapshot_path'):
        print(f"  sample raw config: {first['raw_config_snapshot_path']}")
    if first.get('normalized_config_snapshot_path'):
        print(f"  sample normalized config: {first['normalized_config_snapshot_path']}")
    if first.get('parsed_config_snapshot_path'):
        print(f"  sample parsed config: {first['parsed_config_snapshot_path']}")
    if first.get('normalized_parsed_config_snapshot_path'):
        print(f"  sample normalized parsed config: {first['normalized_parsed_config_snapshot_path']}")

before_by_run = {
    record["run_label"]: record
    for record in qmd_state_groups.get("after-embed-before-query", [])
}
after_by_run = {
    record["run_label"]: record
    for record in qmd_state_groups.get("after-default-query", [])
}
after_reset_before_by_run = {
    record["run_label"]: record
    for record in qmd_state_groups.get("after-llm-cache-reset-before-query", [])
}
after_reset_query_by_run = {
    record["run_label"]: record
    for record in qmd_state_groups.get("after-llm-cache-reset-default-query", [])
}
for run_label in sorted(set(before_by_run) & set(after_by_run)):
    before = before_by_run[run_label]
    after = after_by_run[run_label]
    before_models_entry_keys = {
        models_entry_key(entry)
        for entry in before.get("models_entries", [])
    }
    added_models = [
        entry for entry in after.get("models_entries", [])
        if models_entry_key(entry) not in before_models_entry_keys
    ]
    changed_counts = []
    for key in sorted(set(before.get("sqlite_row_counts", {})) | set(after.get("sqlite_row_counts", {}))):
        left = before.get("sqlite_row_counts", {}).get(key)
        right = after.get("sqlite_row_counts", {}).get(key)
        if left != right:
            changed_counts.append(f"{key}:{left}->{right}")
    signature_change = "changed" if before["snapshot_signature"] != after["snapshot_signature"] else "unchanged"
    before_result_digests = set(before.get("llm_cache_result_digests") or [])
    after_result_digests = set(after.get("llm_cache_result_digests") or [])
    added_llm_rows = [
        row
        for row in after.get("llm_cache_rows") or []
        if row.get("result_digest") not in before_result_digests
    ]
    retained_llm_rows = [
        row
        for row in after.get("llm_cache_rows") or []
        if row.get("result_digest") in before_result_digests
    ]
    store_table_changes = []
    for table_name in sorted(set(before.get("store_table_signatures", {})) | set(after.get("store_table_signatures", {}))):
        left = (before.get("store_table_signatures") or {}).get(table_name)
        right = (after.get("store_table_signatures") or {}).get(table_name)
        if left != right:
            store_table_changes.append(f"{table_name}:{left}->{right}")
    print(
        f"qmd state delta {run_label}: manifest {signature_change}; added-models {', '.join(render_models_entry(entry) for entry in added_models) or '<none>'}; sqlite-delta {', '.join(changed_counts) or '<none>'}; store-delta {', '.join(store_table_changes) or '<none>'}; config-hash-match={after.get('store_config_hash_match') or '<none>'}; llm-result-delta added={len(added_llm_rows)} retained={len(retained_llm_rows)}"
    )
    for row in added_llm_rows:
        print(f"    + {render_llm_row(row)}")
    print(f"  before snapshot: {before['snapshot_path']}")
    print(f"  after snapshot: {after['snapshot_path']}")

for run_label in sorted(set(after_by_run) & set(after_reset_before_by_run) & set(after_reset_query_by_run)):
    after = after_by_run[run_label]
    after_reset_before = after_reset_before_by_run[run_label]
    after_reset_query = after_reset_query_by_run[run_label]
    removed_result_digests = sorted(
        set(after.get("llm_cache_result_digests") or [])
        - set(after_reset_before.get("llm_cache_result_digests") or [])
    )
    regenerated_result_digests = sorted(
        set(after_reset_query.get("llm_cache_result_digests") or [])
        - set(after_reset_before.get("llm_cache_result_digests") or [])
    )
    print(
        f"qmd llm-cache reset delta {run_label}: before-query llm-results={len(after_reset_before.get('llm_cache_rows') or [])}; regenerated-after-query={len(regenerated_result_digests)}; removed-after-reset={len(removed_result_digests)}"
    )
    print(f"  after default snapshot: {after['snapshot_path']}")
    print(f"  after reset before query snapshot: {after_reset_before['snapshot_path']}")
    print(f"  after reset query snapshot: {after_reset_query['snapshot_path']}")

after_default_group = qmd_state_groups.get("after-default-query", [])
for left, right in combinations(sorted(after_default_group, key=lambda item: item["run_label"]), 2):
    left_rows = {row["result_digest"]: row for row in left.get("llm_cache_rows") or []}
    right_rows = {row["result_digest"]: row for row in right.get("llm_cache_rows") or []}
    shared = sorted(set(left_rows) & set(right_rows))
    left_only = [left_rows[digest] for digest in sorted(set(left_rows) - set(right_rows))]
    right_only = [right_rows[digest] for digest in sorted(set(right_rows) - set(left_rows))]
    left_rows_by_hash = {
        row.get("hash"): row
        for row in left.get("llm_cache_rows") or []
        if row.get("hash")
    }
    right_rows_by_hash = {
        row.get("hash"): row
        for row in right.get("llm_cache_rows") or []
        if row.get("hash")
    }
    same_hash_different_result = []
    for row_hash in sorted(set(left_rows_by_hash) & set(right_rows_by_hash)):
        left_row = left_rows_by_hash[row_hash]
        right_row = right_rows_by_hash[row_hash]
        if left_row.get("result_digest") != right_row.get("result_digest"):
            same_hash_different_result.append((row_hash, left_row, right_row))
    store_deltas = []
    left_store_signatures = left.get("store_table_signatures") or {}
    right_store_signatures = right.get("store_table_signatures") or {}
    for table_name in sorted(set(left_store_signatures) | set(right_store_signatures)):
        if left_store_signatures.get(table_name) != right_store_signatures.get(table_name):
            store_deltas.append(
                f"{table_name}:{left_store_signatures.get(table_name)}!={right_store_signatures.get(table_name)}"
            )
    raw_config_relation = "same" if left.get("raw_config_digest") == right.get("raw_config_digest") else "different"
    normalized_config_relation = "same" if left.get("config_digest") == right.get("config_digest") else "different"
    parsed_config_relation = "same" if left.get("parsed_config_digest") == right.get("parsed_config_digest") else "different"
    normalized_parsed_config_relation = (
        "same"
        if left.get("normalized_parsed_config_digest") == right.get("normalized_parsed_config_digest")
        else "different"
    )
    print(
        f"qmd llm-cache cross-run {left['run_label']} vs {right['run_label']}: shared={len(shared)} left-only={len(left_only)} right-only={len(right_only)} same-hash-different-result={len(same_hash_different_result)} store-delta={', '.join(store_deltas) or '<none>'} raw-config={raw_config_relation} normalized-config={normalized_config_relation} parsed-config={parsed_config_relation} normalized-parsed-config={normalized_parsed_config_relation} config-hash-match={left.get('store_config_hash_match') or '<none>'}/{right.get('store_config_hash_match') or '<none>'}"
    )
    for row in left_only:
        print(f"    {left['run_label']} only: {render_llm_row(row)}")
    for row in right_only:
        print(f"    {right['run_label']} only: {render_llm_row(row)}")
    for row_hash, left_row, right_row in same_hash_different_result:
        print(
            f"    same hash {row_hash[:12]}: {left['run_label']} -> {render_llm_row(left_row)}"
        )
        print(
            f"                       {right['run_label']} -> {render_llm_row(right_row)}"
        )

for mode in ("default", "candidate-limit", "no-rerank"):
    group = smart_query_groups[mode]
    order_counts = Counter(tuple(record["normalized_files"]) for record in group)
    hit_counts = Counter(record["hit_count"] for record in group)
    query_counts = Counter(record["query_count"] for record in group)
    signature_counts = Counter(tuple(record.get("expansion_signature") or []) for record in group)
    print(f"smart-query {mode}: observed {len(order_counts)} distinct order(s) across {len(group)} run(s)")
    for order, count in order_counts.most_common():
        print(f"  - {count}x: {', '.join(order)}")
    rendered_hit_counts = ", ".join(
        f"{count}x {value} hit{'s' if value != 1 else ''}"
        for value, count in sorted(hit_counts.items())
    )
    print(f"  hit-counts: {rendered_hit_counts}")
    rendered_query_counts = ", ".join(
        f"{count}x {value if value is not None else '?'} queries"
        for value, count in sorted(query_counts.items(), key=lambda item: (item[0] is None, item[0]))
    )
    print(f"  query-counts: {rendered_query_counts}")
    rendered_signatures = ", ".join(
        f"{count}x {render_signature(signature)}"
        for signature, count in signature_counts.most_common()
    )
    print(f"  expansion-signatures: {rendered_signatures}")
    first = group[0]
    print(f"  sample workdir: {first['workdir']}")
    print(f"  sample collection: {first['collection_name']}")
    print(f"  sample raw stdout: {first['stdout_path']}")
    print(f"  sample raw stderr: {first['stderr_path']}")

for mode in ("default", "candidate-limit", "no-rerank"):
    group = revealed_replay_groups[mode]
    if not group:
        continue
    order_counts = Counter(tuple(record["normalized_files"]) for record in group)
    query_doc_counts = Counter(record.get("query_document_path") is not None for record in group)
    query_doc_source_counts = Counter(record.get("query_document_source") or "<none>" for record in group)
    query_doc_signature_counts = Counter(
        tuple(record.get("query_document_signature") or [])
        for record in group
        if record.get("query_document_path")
    )
    print(
        f"smart-query typed replay {mode}: observed {len(order_counts)} distinct order(s) across {len(group)} run(s)"
    )
    for order, count in order_counts.most_common():
        print(f"  - {count}x: {', '.join(order)}")
    rendered_query_docs = ", ".join(
        f"{count}x {'with' if value else 'without'} replay query"
        for value, count in sorted(query_doc_counts.items())
    )
    print(f"  replay-query docs: {rendered_query_docs}")
    rendered_query_sources = ", ".join(
        f"{count}x {value}"
        for value, count in query_doc_source_counts.most_common()
    )
    print(f"  replay-query sources: {rendered_query_sources or '<none>'}")
    rendered_query_signatures = ", ".join(
        f"{count}x {render_signature(signature)}"
        for signature, count in query_doc_signature_counts.most_common()
    )
    print(f"  replay-query signatures: {rendered_query_signatures or '<none>'}")
    first = group[0]
    if first.get("query_document_path"):
        print(f"  sample replay query: {first['query_document_path']}")
        print(f"  sample replay query text: {render_query_document_text(first.get('query_document_text'))}")
    print(f"  sample raw stdout: {first['stdout_path']}")
    print(f"  sample raw stderr: {first['stderr_path']}")

for mode in ("default", "candidate-limit", "no-rerank"):
    group = qmd_revealed_replay_groups[mode]
    if not group:
        continue
    smart_replay_group = revealed_replay_groups.get(mode, [])
    smart_replay_by_run = {record["run_label"]: record for record in smart_replay_group}
    order_counts = Counter(tuple(record["normalized_files"]) for record in group)
    query_doc_counts = Counter(record.get("query_document_path") is not None for record in group)
    query_doc_source_counts = Counter(record.get("query_document_source") or "<none>" for record in group)
    query_doc_signature_counts = Counter(
        tuple(record.get("query_document_signature") or [])
        for record in group
        if record.get("query_document_path")
    )
    smart_replay_overlap = Counter()
    for record in group:
        smart_replay_record = smart_replay_by_run.get(record["run_label"])
        smart_replay_files = (
            smart_replay_record["normalized_files"] if smart_replay_record is not None else []
        )
        smart_replay_overlap[classify_overlap(record["normalized_files"], smart_replay_files)] += 1
    print(
        f"qmd typed replay {mode}: observed {len(order_counts)} distinct order(s) across {len(group)} run(s)"
    )
    for order, count in order_counts.most_common():
        print(f"  - {count}x: {', '.join(order)}")
    rendered_query_docs = ", ".join(
        f"{count}x {'with' if value else 'without'} replay query"
        for value, count in sorted(query_doc_counts.items())
    )
    print(f"  replay-query docs: {rendered_query_docs}")
    rendered_query_sources = ", ".join(
        f"{count}x {value}"
        for value, count in query_doc_source_counts.most_common()
    )
    print(f"  replay-query sources: {rendered_query_sources or '<none>'}")
    rendered_query_signatures = ", ".join(
        f"{count}x {render_signature(signature)}"
        for signature, count in query_doc_signature_counts.most_common()
    )
    print(f"  replay-query signatures: {rendered_query_signatures or '<none>'}")
    rendered_smart_replay_overlap = ", ".join(
        f"{count}x {value}"
        for value, count in smart_replay_overlap.most_common()
    )
    print(
        "  overlap versus smart-query typed replay: "
        f"{rendered_smart_replay_overlap or '<none>'}"
    )
    first = group[0]
    if first.get("query_document_path"):
        print(f"  sample replay query: {first['query_document_path']}")
        print(f"  sample replay query text: {render_query_document_text(first.get('query_document_text'))}")
    print(f"  sample raw stdout: {first['stdout_path']}")
    print(f"  sample raw stderr: {first['stderr_path']}")

for mode in ("default", "candidate-limit", "no-rerank"):
    group = qmd_same_workspace_rerun_groups[mode]
    if not group:
        continue
    order_counts = Counter(tuple(record["normalized_files"]) for record in group)
    hit_counts = Counter(record["hit_count"] for record in group)
    query_counts = Counter(record["query_count"] for record in group)
    signature_counts = Counter(tuple(record.get("expansion_signature") or []) for record in group)
    print(
        f"qmd same-workspace rerun {mode}: observed {len(order_counts)} distinct order(s) across {len(group)} run(s)"
    )
    for order, count in order_counts.most_common():
        print(f"  - {count}x: {', '.join(order)}")
    rendered_hit_counts = ", ".join(
        f"{count}x {value} hit{'s' if value != 1 else ''}"
        for value, count in sorted(hit_counts.items())
    )
    print(f"  hit-counts: {rendered_hit_counts}")
    rendered_query_counts = ", ".join(
        f"{count}x {value if value is not None else '?'} queries"
        for value, count in sorted(query_counts.items(), key=lambda item: (item[0] is None, item[0]))
    )
    print(f"  query-counts: {rendered_query_counts}")
    rendered_signatures = ", ".join(
        f"{count}x {render_signature(signature)}"
        for signature, count in signature_counts.most_common()
    )
    print(f"  expansion-signatures: {rendered_signatures}")
    first = group[0]
    print(f"  sample workdir: {first['workdir']}")
    print(f"  sample collection: {first['collection_name']}")
    print(f"  sample raw stdout: {first['stdout_path']}")
    print(f"  sample raw stderr: {first['stderr_path']}")

for mode in ("default",):
    group = qmd_llm_cache_reset_rerun_groups[mode]
    if not group:
        continue
    order_counts = Counter(tuple(record["normalized_files"]) for record in group)
    hit_counts = Counter(record["hit_count"] for record in group)
    query_counts = Counter(record["query_count"] for record in group)
    signature_counts = Counter(tuple(record.get("expansion_signature") or []) for record in group)
    print(
        f"qmd llm-cache-reset rerun {mode}: observed {len(order_counts)} distinct order(s) across {len(group)} run(s)"
    )
    for order, count in order_counts.most_common():
        print(f"  - {count}x: {', '.join(order)}")
    rendered_hit_counts = ", ".join(
        f"{count}x {value} hit{'s' if value != 1 else ''}"
        for value, count in sorted(hit_counts.items())
    )
    print(f"  hit-counts: {rendered_hit_counts}")
    rendered_query_counts = ", ".join(
        f"{count}x {value if value is not None else '?'} queries"
        for value, count in sorted(query_counts.items(), key=lambda item: (item[0] is None, item[0]))
    )
    print(f"  query-counts: {rendered_query_counts}")
    rendered_signatures = ", ".join(
        f"{count}x {render_signature(signature)}"
        for signature, count in signature_counts.most_common()
    )
    print(f"  expansion-signatures: {rendered_signatures}")
    first = group[0]
    print(f"  sample workdir: {first['workdir']}")
    print(f"  sample collection: {first['collection_name']}")
    print(f"  sample raw stdout: {first['stdout_path']}")
    print(f"  sample raw stderr: {first['stderr_path']}")

for mode in ("default",):
    group = qmd_null_stdin_groups[mode]
    if not group:
        continue
    inherited_group = qmd_groups.get("qmd-default", [])
    inherited_by_run = {record["run_label"]: record for record in inherited_group}
    order_counts = Counter(tuple(record["normalized_files"]) for record in group)
    hit_counts = Counter(record["hit_count"] for record in group)
    query_counts = Counter(record["query_count"] for record in group)
    signature_counts = Counter(tuple(record.get("expansion_signature") or []) for record in group)
    inherited_overlap = Counter()
    inherited_divergence = Counter()
    for record in group:
        inherited_record = inherited_by_run.get(record["run_label"])
        inherited_files = (
            inherited_record["normalized_files"] if inherited_record is not None else []
        )
        inherited_overlap[
            classify_overlap(inherited_files, record["normalized_files"])
        ] += 1
        inherited_divergence[
            first_divergence(inherited_files, record["normalized_files"])
        ] += 1
    print(
        f"qmd null-stdin {mode}: observed {len(order_counts)} distinct order(s) across {len(group)} run(s)"
    )
    for order, count in order_counts.most_common():
        print(f"  - {count}x: {', '.join(order)}")
    rendered_hit_counts = ", ".join(
        f"{count}x {value} hit{'s' if value != 1 else ''}"
        for value, count in sorted(hit_counts.items())
    )
    print(f"  hit-counts: {rendered_hit_counts}")
    rendered_query_counts = ", ".join(
        f"{count}x {value if value is not None else '?'} queries"
        for value, count in sorted(query_counts.items(), key=lambda item: (item[0] is None, item[0]))
    )
    print(f"  query-counts: {rendered_query_counts}")
    rendered_signatures = ", ".join(
        f"{count}x {render_signature(signature)}"
        for signature, count in signature_counts.most_common()
    )
    print(f"  expansion-signatures: {rendered_signatures}")
    rendered_overlap = ", ".join(
        f"{count}x {value}"
        for value, count in inherited_overlap.most_common()
    )
    print(
        "  overlap versus inherited-stdin qmd default: "
        f"{rendered_overlap or '<none>'}"
    )
    rendered_divergence = ", ".join(
        f"{count}x {value}"
        for value, count in inherited_divergence.most_common()
    )
    print(
        "  inherited-vs-null-stdin first divergence: "
        f"{rendered_divergence or '<none>'}"
    )
    print("  per-run details:")
    for record in sorted(group, key=lambda value: value["run_label"]):
        inherited_record = inherited_by_run.get(record["run_label"])
        inherited_files = (
            inherited_record["normalized_files"] if inherited_record is not None else []
        )
        inherited_gap = classify_overlap(inherited_files, record["normalized_files"])
        inherited_divergence_detail = first_divergence(
            inherited_files, record["normalized_files"]
        )
        print(
            f"    - {record['run_label']}: {', '.join(record['normalized_files'])}"
        )
        if inherited_record is not None:
            print(
                f"      inherited stdin default: {', '.join(inherited_files)}"
            )
            print(
                f"      inherited vs null stdin: {inherited_gap}; first difference {inherited_divergence_detail}; "
                f"inherited-only {render_ordered_only(inherited_files, record['normalized_files'])}; "
                f"null-stdin-only {render_ordered_only(record['normalized_files'], inherited_files)}"
            )
        print(f"      workdir: {record['workdir']}")
        print(f"      collection: {record['collection_name']}")
        print(f"      raw stdout: {record['stdout_path']}")
        print(f"      raw stderr: {record['stderr_path']}")
    first = group[0]
    print(f"  sample workdir: {first['workdir']}")
    print(f"  sample collection: {first['collection_name']}")
    print(f"  sample raw stdout: {first['stdout_path']}")
    print(f"  sample raw stderr: {first['stderr_path']}")

for mode in ("default",):
    group = qmd_null_stdin_pipe_groups[mode]
    if not group:
        continue
    inherited_group = qmd_groups.get("qmd-default", [])
    inherited_by_run = {record["run_label"]: record for record in inherited_group}
    null_file_group = qmd_null_stdin_groups.get(mode, [])
    null_file_by_run = {record["run_label"]: record for record in null_file_group}
    order_counts = Counter(tuple(record["normalized_files"]) for record in group)
    hit_counts = Counter(record["hit_count"] for record in group)
    query_counts = Counter(record["query_count"] for record in group)
    signature_counts = Counter(tuple(record.get("expansion_signature") or []) for record in group)
    inherited_overlap = Counter()
    inherited_divergence = Counter()
    null_file_overlap = Counter()
    null_file_divergence = Counter()
    for record in group:
        inherited_record = inherited_by_run.get(record["run_label"])
        inherited_files = (
            inherited_record["normalized_files"] if inherited_record is not None else []
        )
        inherited_overlap[
            classify_overlap(inherited_files, record["normalized_files"])
        ] += 1
        inherited_divergence[
            first_divergence(inherited_files, record["normalized_files"])
        ] += 1
        null_file_record = null_file_by_run.get(record["run_label"])
        null_file_files = (
            null_file_record["normalized_files"] if null_file_record is not None else []
        )
        null_file_overlap[
            classify_overlap(null_file_files, record["normalized_files"])
        ] += 1
        null_file_divergence[
            first_divergence(null_file_files, record["normalized_files"])
        ] += 1
    print(
        f"qmd null-stdin pipe-output {mode}: observed {len(order_counts)} distinct order(s) across {len(group)} run(s)"
    )
    for order, count in order_counts.most_common():
        print(f"  - {count}x: {', '.join(order)}")
    rendered_hit_counts = ", ".join(
        f"{count}x {value} hit{'s' if value != 1 else ''}"
        for value, count in sorted(hit_counts.items())
    )
    print(f"  hit-counts: {rendered_hit_counts}")
    rendered_query_counts = ", ".join(
        f"{count}x {value if value is not None else '?'} queries"
        for value, count in sorted(query_counts.items(), key=lambda item: (item[0] is None, item[0]))
    )
    print(f"  query-counts: {rendered_query_counts}")
    rendered_signatures = ", ".join(
        f"{count}x {render_signature(signature)}"
        for signature, count in signature_counts.most_common()
    )
    print(f"  expansion-signatures: {rendered_signatures}")
    rendered_inherited_overlap = ", ".join(
        f"{count}x {value}"
        for value, count in inherited_overlap.most_common()
    )
    print(
        "  overlap versus inherited-stdin qmd default: "
        f"{rendered_inherited_overlap or '<none>'}"
    )
    rendered_inherited_divergence = ", ".join(
        f"{count}x {value}"
        for value, count in inherited_divergence.most_common()
    )
    print(
        "  inherited-vs-null-stdin-pipe first divergence: "
        f"{rendered_inherited_divergence or '<none>'}"
    )
    rendered_null_file_overlap = ", ".join(
        f"{count}x {value}"
        for value, count in null_file_overlap.most_common()
    )
    print(
        "  overlap versus null-stdin file-output qmd default: "
        f"{rendered_null_file_overlap or '<none>'}"
    )
    rendered_null_file_divergence = ", ".join(
        f"{count}x {value}"
        for value, count in null_file_divergence.most_common()
    )
    print(
        "  null-file-vs-null-pipe first divergence: "
        f"{rendered_null_file_divergence or '<none>'}"
    )
    print("  per-run details:")
    for record in sorted(group, key=lambda value: value["run_label"]):
        inherited_record = inherited_by_run.get(record["run_label"])
        inherited_files = (
            inherited_record["normalized_files"] if inherited_record is not None else []
        )
        null_file_record = null_file_by_run.get(record["run_label"])
        null_file_files = (
            null_file_record["normalized_files"] if null_file_record is not None else []
        )
        print(
            f"    - {record['run_label']}: {', '.join(record['normalized_files'])}"
        )
        if inherited_record is not None:
            print(
                f"      inherited stdin default: {', '.join(inherited_files)}"
            )
            print(
                f"      inherited vs null stdin pipe: {classify_overlap(inherited_files, record['normalized_files'])}; first difference {first_divergence(inherited_files, record['normalized_files'])}; "
                f"inherited-only {render_ordered_only(inherited_files, record['normalized_files'])}; "
                f"null-stdin-pipe-only {render_ordered_only(record['normalized_files'], inherited_files)}"
            )
        if null_file_record is not None:
            print(
                f"      null stdin file output: {', '.join(null_file_files)}"
            )
            print(
                f"      null file vs null pipe: {classify_overlap(null_file_files, record['normalized_files'])}; first difference {first_divergence(null_file_files, record['normalized_files'])}; "
                f"null-file-only {render_ordered_only(null_file_files, record['normalized_files'])}; "
                f"null-pipe-only {render_ordered_only(record['normalized_files'], null_file_files)}"
            )
        print(f"      workdir: {record['workdir']}")
        print(f"      collection: {record['collection_name']}")
        print(f"      raw stdout: {record['stdout_path']}")
        print(f"      raw stderr: {record['stderr_path']}")
    first = group[0]
    print(f"  sample workdir: {first['workdir']}")
    print(f"  sample collection: {first['collection_name']}")
    print(f"  sample raw stdout: {first['stdout_path']}")
    print(f"  sample raw stderr: {first['stderr_path']}")

for label in ("qmd-default", "qmd-candidate-limit", "qmd-no-rerank"):
    group = qmd_groups[label]
    mode = label.removeprefix("qmd-")
    smart_group = smart_query_groups[mode]
    replay_group = revealed_replay_groups.get(mode, [])
    qmd_replay_group = qmd_revealed_replay_groups.get(mode, [])
    qmd_same_workspace_group = qmd_same_workspace_rerun_groups.get(mode, [])
    qmd_llm_cache_reset_group = qmd_llm_cache_reset_rerun_groups.get(mode, [])
    smart_by_run = {record["run_label"]: record for record in smart_group}
    replay_by_run = {record["run_label"]: record for record in replay_group}
    qmd_replay_by_run = {record["run_label"]: record for record in qmd_replay_group}
    qmd_same_workspace_by_run = {record["run_label"]: record for record in qmd_same_workspace_group}
    qmd_llm_cache_reset_by_run = {record["run_label"]: record for record in qmd_llm_cache_reset_group}
    smart_modal_order, _ = Counter(
        tuple(record["normalized_files"])
        for record in smart_group
    ).most_common(1)[0]

    order_counts = Counter(tuple(record["normalized_files"]) for record in group)
    hit_counts = Counter(record["hit_count"] for record in group)
    leader_counts = Counter(
        record["normalized_files"][0] if record["normalized_files"] else "<none>"
        for record in group
    )
    query_counts = Counter(record["query_count"] for record in group)
    prelude_counts = Counter(tuple(record.get("expansion_prelude") or []) for record in group)
    signature_counts = Counter(tuple(record.get("expansion_signature") or []) for record in group)
    top_two_counts = Counter(tuple(record["normalized_files"][:2]) for record in group)
    top_four_counts = Counter(tuple(record["normalized_files"][:4]) for record in group)
    smart_overlap = Counter()
    replay_overlap = Counter()
    replay_divergence = Counter()
    qmd_replay_overlap = Counter()
    qmd_replay_divergence = Counter()
    qmd_same_workspace_overlap = Counter()
    qmd_same_workspace_divergence = Counter()
    qmd_llm_cache_reset_overlap = Counter()
    qmd_llm_cache_reset_divergence = Counter()
    replay_query_signature_counts = Counter()
    for record in group:
        smart_record = smart_by_run.get(record["run_label"])
        paired_smart_files = (
            smart_record["normalized_files"] if smart_record is not None else list(smart_modal_order)
        )
        smart_overlap[classify_overlap(record["normalized_files"], paired_smart_files)] += 1

        replay_record = replay_by_run.get(record["run_label"])
        replay_files = replay_record["normalized_files"] if replay_record is not None else []
        replay_overlap[classify_overlap(record["normalized_files"], replay_files)] += 1
        replay_divergence[first_divergence(record["normalized_files"], replay_files)] += 1
        if replay_record is not None:
            replay_query_signature_counts[
                tuple(replay_record.get("query_document_signature") or [])
            ] += 1

        qmd_replay_record = qmd_replay_by_run.get(record["run_label"])
        qmd_replay_files = (
            qmd_replay_record["normalized_files"] if qmd_replay_record is not None else []
        )
        qmd_replay_overlap[classify_overlap(record["normalized_files"], qmd_replay_files)] += 1
        qmd_replay_divergence[
            first_divergence(record["normalized_files"], qmd_replay_files)
        ] += 1

        qmd_same_workspace_record = qmd_same_workspace_by_run.get(record["run_label"])
        qmd_same_workspace_files = (
            qmd_same_workspace_record["normalized_files"]
            if qmd_same_workspace_record is not None
            else []
        )
        qmd_same_workspace_overlap[
            classify_overlap(record["normalized_files"], qmd_same_workspace_files)
        ] += 1
        qmd_same_workspace_divergence[
            first_divergence(record["normalized_files"], qmd_same_workspace_files)
        ] += 1

        qmd_llm_cache_reset_record = qmd_llm_cache_reset_by_run.get(record["run_label"])
        qmd_llm_cache_reset_files = (
            qmd_llm_cache_reset_record["normalized_files"]
            if qmd_llm_cache_reset_record is not None
            else []
        )
        qmd_llm_cache_reset_overlap[
            classify_overlap(record["normalized_files"], qmd_llm_cache_reset_files)
        ] += 1
        qmd_llm_cache_reset_divergence[
            first_divergence(record["normalized_files"], qmd_llm_cache_reset_files)
        ] += 1

    modal_order, _ = order_counts.most_common(1)[0]
    modal_query_count, _ = query_counts.most_common(1)[0]
    modal_signature, _ = signature_counts.most_common(1)[0]
    print(f"{label}: observed {len(order_counts)} distinct order(s) across {len(group)} run(s)")
    for order, count in order_counts.most_common():
        print(f"  - {count}x: {', '.join(order)}")
    rendered_hit_counts = ", ".join(
        f"{count}x {value} hit{'s' if value != 1 else ''}"
        for value, count in sorted(hit_counts.items())
    )
    print(f"  hit-counts: {rendered_hit_counts}")
    rendered_leaders = ", ".join(
        f"{count}x {value}"
        for value, count in leader_counts.most_common()
    )
    print(f"  leaders: {rendered_leaders}")
    rendered_top_twos = ", ".join(
        f"{count}x {', '.join(value) if value else '<none>'}"
        for value, count in top_two_counts.most_common()
    )
    print(f"  top-2 pairs: {rendered_top_twos}")
    rendered_top_fours = ", ".join(
        f"{count}x {', '.join(value) if value else '<none>'}"
        for value, count in top_four_counts.most_common()
    )
    print(f"  top-4 prefixes: {rendered_top_fours}")
    rendered_query_counts = ", ".join(
        f"{count}x {value if value is not None else '?'} queries"
        for value, count in sorted(query_counts.items(), key=lambda item: (item[0] is None, item[0]))
    )
    print(f"  query-counts: {rendered_query_counts}")
    rendered_overlap = ", ".join(
        f"{count}x {value}"
        for value, count in smart_overlap.most_common()
    )
    print(f"  paired overlap versus smart-query {mode}: {rendered_overlap}")
    rendered_replay_overlap = ", ".join(
        f"{count}x {value}"
        for value, count in replay_overlap.most_common()
    )
    print(f"  overlap versus typed smart-query replay: {rendered_replay_overlap}")
    rendered_replay_divergence = ", ".join(
        f"{count}x {value}"
        for value, count in replay_divergence.most_common()
    )
    print(f"  qmd vs revealed replay first divergence: {rendered_replay_divergence}")
    rendered_qmd_replay_overlap = ", ".join(
        f"{count}x {value}"
        for value, count in qmd_replay_overlap.most_common()
    )
    print(f"  overlap versus qmd typed replay: {rendered_qmd_replay_overlap}")
    rendered_qmd_replay_divergence = ", ".join(
        f"{count}x {value}"
        for value, count in qmd_replay_divergence.most_common()
    )
    print(f"  qmd vs qmd revealed replay first divergence: {rendered_qmd_replay_divergence}")
    rendered_qmd_same_workspace_overlap = ", ".join(
        f"{count}x {value}"
        for value, count in qmd_same_workspace_overlap.most_common()
    )
    print(
        "  overlap versus same-workspace qmd rerun: "
        f"{rendered_qmd_same_workspace_overlap or '<none>'}"
    )
    rendered_qmd_same_workspace_divergence = ", ".join(
        f"{count}x {value}"
        for value, count in qmd_same_workspace_divergence.most_common()
    )
    print(
        "  qmd vs same-workspace rerun first divergence: "
        f"{rendered_qmd_same_workspace_divergence or '<none>'}"
    )
    if mode == "default":
        rendered_qmd_llm_cache_reset_overlap = ", ".join(
            f"{count}x {value}"
            for value, count in qmd_llm_cache_reset_overlap.most_common()
        )
        print(
            "  overlap versus llm-cache-reset qmd rerun: "
            f"{rendered_qmd_llm_cache_reset_overlap or '<none>'}"
        )
        rendered_qmd_llm_cache_reset_divergence = ", ".join(
            f"{count}x {value}"
            for value, count in qmd_llm_cache_reset_divergence.most_common()
        )
        print(
            "  qmd vs llm-cache-reset rerun first divergence: "
            f"{rendered_qmd_llm_cache_reset_divergence or '<none>'}"
        )
    rendered_replay_query_signatures = ", ".join(
        f"{count}x {render_signature(signature)}"
        for signature, count in replay_query_signature_counts.most_common()
    )
    print(f"  typed replay query signatures: {rendered_replay_query_signatures or '<none>'}")
    print(f"  expansion signatures: {len(signature_counts)} distinct")
    for signature, count in signature_counts.most_common():
        related_orders = Counter(
            tuple(record["normalized_files"])
            for record in group
            if tuple(record.get("expansion_signature") or []) == signature
        )
        rendered_orders = "; ".join(
            f"{order_count}x {', '.join(order)}"
            for order, order_count in related_orders.most_common()
        )
        print(f"    - {count}x: {render_signature(signature)} -> {rendered_orders}")
    print(f"  raw expansion preludes: {len(prelude_counts)} distinct")
    for prelude, count in prelude_counts.most_common():
        rendered = " | ".join(prelude) if prelude else "<none>"
        print(f"    - {count}x: {rendered}")
    print("  per-run details:")
    for record in sorted(group, key=lambda value: value["run_label"]):
        files = ", ".join(record["normalized_files"])
        query_count = record["query_count"] if record["query_count"] is not None else "?"
        signature = tuple(record.get("expansion_signature") or [])
        replay_record = replay_by_run.get(record["run_label"])
        replay_files = replay_record["normalized_files"] if replay_record is not None else []
        replay_gap = classify_overlap(record["normalized_files"], replay_files)
        replay_divergence_detail = first_divergence(record["normalized_files"], replay_files)
        qmd_replay_record = qmd_replay_by_run.get(record["run_label"])
        qmd_replay_files = (
            qmd_replay_record["normalized_files"] if qmd_replay_record is not None else []
        )
        qmd_replay_gap = classify_overlap(record["normalized_files"], qmd_replay_files)
        qmd_replay_divergence_detail = first_divergence(
            record["normalized_files"], qmd_replay_files
        )
        qmd_same_workspace_record = qmd_same_workspace_by_run.get(record["run_label"])
        qmd_same_workspace_files = (
            qmd_same_workspace_record["normalized_files"]
            if qmd_same_workspace_record is not None
            else []
        )
        qmd_same_workspace_gap = classify_overlap(
            record["normalized_files"], qmd_same_workspace_files
        )
        qmd_same_workspace_divergence_detail = first_divergence(
            record["normalized_files"], qmd_same_workspace_files
        )
        qmd_llm_cache_reset_record = qmd_llm_cache_reset_by_run.get(record["run_label"])
        qmd_llm_cache_reset_files = (
            qmd_llm_cache_reset_record["normalized_files"]
            if qmd_llm_cache_reset_record is not None
            else []
        )
        qmd_llm_cache_reset_gap = classify_overlap(
            record["normalized_files"], qmd_llm_cache_reset_files
        )
        qmd_llm_cache_reset_divergence_detail = first_divergence(
            record["normalized_files"], qmd_llm_cache_reset_files
        )
        marker_parts = []
        if tuple(record["normalized_files"]) != modal_order:
            marker_parts.append("order-outlier")
        if record["query_count"] != modal_query_count:
            marker_parts.append("query-count-outlier")
        if signature != modal_signature:
            marker_parts.append("signature-outlier")
        if replay_record is None:
            marker_parts.append("replay-missing")
        elif replay_gap != "full-order-match":
            marker_parts.append("replay-gap")
        if qmd_replay_record is None:
            marker_parts.append("qmd-replay-missing")
        elif qmd_replay_gap != "full-order-match":
            marker_parts.append("qmd-replay-gap")
        if qmd_same_workspace_record is None:
            marker_parts.append("same-workspace-rerun-missing")
        elif qmd_same_workspace_gap != "full-order-match":
            marker_parts.append("same-workspace-rerun-gap")
        if mode == "default":
            if qmd_llm_cache_reset_record is None:
                marker_parts.append("llm-cache-reset-rerun-missing")
            elif qmd_llm_cache_reset_gap != "full-order-match":
                marker_parts.append("llm-cache-reset-rerun-gap")
        marker = f" [{', '.join(marker_parts)}]" if marker_parts else ""
        print(
            f"    - {record['run_label']}: {query_count} queries, {record['hit_count']} hits, {files}{marker}"
        )
        print(f"      signature: {render_signature(signature)}")
        if replay_record is not None:
            print(f"      typed replay: {', '.join(replay_files)}")
            print(
                f"      replay source: {render_query_document_source(replay_record.get('query_document_source'))}"
            )
            print(
                f"      replay query: {render_query_document_text(replay_record.get('query_document_text'))}"
            )
            print(
                f"      qmd vs replay: {replay_gap}; first difference {replay_divergence_detail}; "
                f"qmd-only {render_ordered_only(record['normalized_files'], replay_files)}; "
                f"replay-only {render_ordered_only(replay_files, record['normalized_files'])}"
            )
        if qmd_replay_record is not None:
            print(f"      qmd typed replay: {', '.join(qmd_replay_files)}")
            print(
                f"      qmd replay source: {render_query_document_source(qmd_replay_record.get('query_document_source'))}"
            )
            print(
                f"      qmd vs qmd replay: {qmd_replay_gap}; first difference {qmd_replay_divergence_detail}; "
                f"qmd-only {render_ordered_only(record['normalized_files'], qmd_replay_files)}; "
                f"qmd-replay-only {render_ordered_only(qmd_replay_files, record['normalized_files'])}"
            )
        if qmd_same_workspace_record is not None:
            print(f"      qmd same-workspace rerun: {', '.join(qmd_same_workspace_files)}")
            print(
                f"      qmd vs same-workspace rerun: {qmd_same_workspace_gap}; first difference {qmd_same_workspace_divergence_detail}; "
                f"first-run-only {render_ordered_only(record['normalized_files'], qmd_same_workspace_files)}; "
                f"rerun-only {render_ordered_only(qmd_same_workspace_files, record['normalized_files'])}"
            )
        if qmd_llm_cache_reset_record is not None:
            print(f"      qmd llm-cache-reset rerun: {', '.join(qmd_llm_cache_reset_files)}")
            print(
                f"      qmd vs llm-cache-reset rerun: {qmd_llm_cache_reset_gap}; first difference {qmd_llm_cache_reset_divergence_detail}; "
                f"first-run-only {render_ordered_only(record['normalized_files'], qmd_llm_cache_reset_files)}; "
                f"reset-rerun-only {render_ordered_only(qmd_llm_cache_reset_files, record['normalized_files'])}"
            )
        if marker_parts:
            print(f"      workdir: {record['workdir']}")
            print(f"      collection: {record['collection_name']}")
            print(f"      raw stdout: {record['stdout_path']}")
            print(f"      raw stderr: {record['stderr_path']}")
            if replay_record is not None:
                print(f"      replay stdout: {replay_record['stdout_path']}")
                print(f"      replay stderr: {replay_record['stderr_path']}")
                if replay_record.get('query_document_path'):
                    print(f"      replay query doc: {replay_record['query_document_path']}")
            if qmd_replay_record is not None:
                print(f"      qmd replay stdout: {qmd_replay_record['stdout_path']}")
                print(f"      qmd replay stderr: {qmd_replay_record['stderr_path']}")
                if qmd_replay_record.get('query_document_path'):
                    print(f"      qmd replay query doc: {qmd_replay_record['query_document_path']}")
            if qmd_same_workspace_record is not None:
                print(f"      same-workspace rerun stdout: {qmd_same_workspace_record['stdout_path']}")
                print(f"      same-workspace rerun stderr: {qmd_same_workspace_record['stderr_path']}")
            if qmd_llm_cache_reset_record is not None:
                print(f"      llm-cache-reset rerun stdout: {qmd_llm_cache_reset_record['stdout_path']}")
                print(f"      llm-cache-reset rerun stderr: {qmd_llm_cache_reset_record['stderr_path']}")
    first = group[0]
    workdirs = Counter(record["workdir"] for record in group)
    print(f"  fresh workdirs: {len(workdirs)} distinct")
    print(f"  sample workdir: {first['workdir']}")
    print(f"  sample collection: {first['collection_name']}")
    print(f"  sample raw stdout: {first['stdout_path']}")
    print(f"  sample raw stderr: {first['stderr_path']}")
PY
